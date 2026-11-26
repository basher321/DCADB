"""BE-02 origin check, rate limit, audit rows, the CLI guard and log hygiene
(specs/backend/02_auth.md)."""
import io
import logging
import os
import pathlib
import secrets
import subprocess
import sys

from sqlalchemy import text

from app.core.logging import JsonFormatter
from conftest import PASSWORD

API_DIR = pathlib.Path(__file__).resolve().parent.parent


def test_foreign_origin_refused(client):
    r = client.post("/v1/auth/login", json={"email": "a@test.invalid", "password": "x" * 12},
                    headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "bad_origin"
    ok = client.post("/v1/auth/login", json={"email": "a@test.invalid", "password": "x" * 12},
                     headers={"Origin": "https://dcaban.org"})
    assert ok.status_code == 401


def test_eleventh_login_from_one_ip_in_a_minute_is_429(client):
    for i in range(10):  # unknown emails: nothing is written
        assert client.post("/v1/auth/login", json={"email": f"n{i}@test.invalid", "password": "x" * 12}).status_code \
            == 401
    r = client.post("/v1/auth/login", json={"email": "n10@test.invalid", "password": "x" * 12})
    assert r.status_code == 429 and r.json()["error"]["code"] == "too_many_requests"
    assert int(r.headers["retry-after"]) >= 1


def _audit(db, uid, action):
    return db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE entity_id = :u AND action = :a"),
                      {"u": uid, "a": action}).scalar_one()


def test_each_account_event_writes_one_audit_row(client, db, link_token):
    from app.core import ratelimit

    email = f"aud{secrets.token_hex(6)}@test.invalid"
    client.post("/v1/auth/register", json={"email": email, "full_name": "Audit Person", "password": PASSWORD})
    uid = db.execute(text("SELECT id FROM dcab.users WHERE email = :e"), {"e": email}).scalar_one()
    assert _audit(db, uid, "user.registered") == 1

    client.post("/v1/auth/verify-email", json={"token": link_token(uid, "auth.verify_email")})
    assert _audit(db, uid, "user.email_verified") == 1

    client.post("/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert _audit(db, uid, "user.login") == 1

    new = "Changed-Pass-55"
    client.post("/v1/auth/password/change", json={"current_password": PASSWORD, "new_password": new})
    assert _audit(db, uid, "user.password_changed") == 1

    ratelimit.reset()  # the per-email limit (5 a minute) would answer 429 before the 5th
    for i in range(5):
        client.post("/v1/auth/login", json={"email": email, "password": f"Wrong-Password-{i}"})
    assert _audit(db, uid, "user.locked") == 1

    ratelimit.reset()
    client.post("/v1/auth/password/forgot", json={"email": email})
    assert _audit(db, uid, "user.password_reset_requested") == 1
    client.post("/v1/auth/password/reset", json={"token": link_token(uid, "auth.reset_password"),
                                                 "new_password": "Reset-Pass-66"})
    assert _audit(db, uid, "user.password_reset") == 1
    row = db.execute(text("""SELECT actor_user_id, ip FROM dcab.audit_logs
                             WHERE entity_id = :u AND action = 'user.password_reset'"""), {"u": uid}).one()
    assert row.actor_user_id == uid and str(row.ip) == "203.0.113.9"


def test_cli_refuses_without_a_terminal(db):
    email = f"cli{secrets.token_hex(6)}@test.invalid"
    env = {**os.environ, "PG_DB": "dcab_cli_test_no_such_db"}  # even a broken guard could not write a row
    p = subprocess.run([sys.executable, "-m", "app.cli", "create-super-admin", "--email", email, "--name", "Cli Test"],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, cwd=API_DIR, env=env, timeout=120)
    assert p.returncode != 0
    assert "terminal" in p.stderr and "Super admin created" not in p.stdout
    assert db.execute(text("SELECT count(*) FROM dcab.users WHERE lower(email) = lower(:e)"),
                      {"e": email}).scalar_one() == 0


def test_login_logs_contain_no_password_or_cookie(client, make_user):
    _, email, password = make_user()
    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    try:
        r = client.post("/v1/auth/login", json={"email": email, "password": password})
        client.post("/v1/auth/login", json={"email": email, "password": "Wrong-Password-9"})
    finally:
        root.removeHandler(handler)
        root.setLevel(old_level)
    out = buf.getvalue()
    assert r.status_code == 200 and "/v1/auth/login" in out  # the request lines were captured
    token = client.cookies["dcab_session"]
    for secret in (password, "Wrong-Password-9", token, "$argon2id$"):
        assert secret not in out


def test_promote_first_super_admin(db, make_user):
    """Host adaptation of step 8: an account registered on the website becomes the first super
    admin; refused while any super admin exists. Existing super admins in staging are demoted
    only inside this rolled-back transaction."""
    import pytest

    from app.cli import Refused, promote_first_super_admin

    uid, email, _ = make_user(status="pending_verification", verified=False)
    db.execute(text("UPDATE dcab.users SET role = 'admin' WHERE role = 'super_admin'"))
    promote_first_super_admin(db, email.upper())
    u = db.execute(text("SELECT role, status, email_verified_at FROM dcab.users WHERE id = :u"), {"u": uid}).one()
    assert u.role == "super_admin" and u.status == "active" and u.email_verified_at is not None
    row = db.execute(text("""SELECT actor_user_id, details FROM dcab.audit_logs
                             WHERE entity_id = :u AND action = 'user.super_admin_created'"""), {"u": uid}).one()
    assert row.actor_user_id is None and row.details["from_status"] == "pending_verification"

    _, other, _ = make_user()
    with pytest.raises(Refused, match="already exists"):
        promote_first_super_admin(db, other)
