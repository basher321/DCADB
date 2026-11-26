"""API tests run ON THE SERVER against dcenter_staging (sample data from DB-09), started by
tools/test_api.py through api/tests/run_server_tests.py. Every test runs inside one database
transaction that is rolled back afterwards, so tests leave no trace even when an endpoint
commits (commits become savepoints)."""
import secrets
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api import auth as auth_routes
from app.core import ratelimit
from app.core.security import decrypt_link, hash_password, token_hash
from app.db import engine, get_db
from app.main import app


@pytest.fixture(autouse=True)
def _fresh_limits_and_no_mail(monkeypatch):
    """All tests share one client IP, so the in-memory limiter starts empty for each. The
    after-response mail task is switched off: TestClient would run it on its own connection,
    outside the rolled-back test transaction."""
    ratelimit.reset()
    monkeypatch.setattr(auth_routes, "send_queued_background", lambda: None)
    yield
    ratelimit.reset()


@pytest.fixture()
def db():
    conn = engine.connect()
    outer = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        outer.rollback()
        conn.close()


@pytest.fixture()
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    try:
        yield TestClient(app, client=("203.0.113.9", 50000))
    finally:
        app.dependency_overrides.clear()


PASSWORD = "Correct-Horse-42"


@pytest.fixture()
def make_user(db):
    """Insert a user directly (inside the test transaction). Returns (id, email, password)."""
    def make(role="member", status="active", password=PASSWORD, verified=True):
        email = f"u{secrets.token_hex(6)}@test.invalid"
        uid = db.execute(text("""INSERT INTO dcab.users (email, full_name, password_hash, role, status,
                                                         email_verified_at, archived_at)
                                 VALUES (:e, 'Test Person', :h, :r, :s,
                                         CASE WHEN :v THEN now() END,
                                         CASE WHEN :s = 'archived' THEN now() END) RETURNING id"""),
                         {"e": email, "h": hash_password(password), "r": role, "s": status, "v": verified}).scalar_one()
        return str(uid), email, password
    return make


@pytest.fixture()
def link_token(db):
    """The one-time token of the newest queued email for a user: read from the encrypted
    payload.link_enc (test-only key), never from a readable column, and checked against the
    stored sha256. Exists only in this test's memory; the transaction is rolled back."""
    def get(user_id, template):
        enc = db.execute(text("""SELECT payload->>'link_enc' FROM dcab.outbound_messages
                                 WHERE user_id = :u AND template = :t ORDER BY created_at DESC, id LIMIT 1"""),
                         {"u": user_id, "t": template}).scalar_one()
        token = parse_qs(urlparse(decrypt_link(enc)).query)["token"][0]
        assert db.execute(text("SELECT 1 FROM dcab.auth_tokens WHERE token_hash = :h"),
                          {"h": token_hash(token)}).first(), "token hash not stored"
        return token
    return get


@pytest.fixture()
def signed_in(db):
    """Insert a user with this role and a live session directly (no login route, no argon2, no
    rate limit). Returns (id, email, headers with the session cookie)."""
    def make(role="member", status="active"):
        email = f"{role}{secrets.token_hex(6)}@test.invalid"
        uid = db.execute(text("""INSERT INTO dcab.users (email, full_name, password_hash, role, status,
                                                         email_verified_at, archived_at)
                                 VALUES (:e, :n, '$argon2id$v=19$m=65536,t=3,p=4$dGVzdHNhbHQ$dGVzdGhhc2g',
                                         :r, :s, now(), CASE WHEN :s = 'archived' THEN now() END)
                                 RETURNING id"""),
                         {"e": email, "n": f"Test {role}", "r": role, "s": status}).scalar_one()
        token = secrets.token_urlsafe(32)
        db.execute(text("""INSERT INTO dcab.user_sessions (user_id, token_hash, expires_at, last_seen_at)
                           VALUES (:u, :h, now() + interval '1 day', now())"""),
                   {"u": uid, "h": token_hash(token)})
        return str(uid), email, {"Cookie": f"dcab_session={token}"}
    return make
