"""BE-02 forgot, reset and change password (specs/backend/02_auth.md)."""
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app

NEW = "Brand-New-Pass-77"


def _signed_in(email, password):
    """A second browser for the same person (uses the same rolled-back test transaction)."""
    c = TestClient(app, client=("203.0.113.9", 50001))
    assert c.post("/v1/auth/login", json={"email": email, "password": password}).status_code == 200
    return c


def _live_sessions(db, uid):
    return db.execute(text("SELECT count(*) FROM dcab.user_sessions WHERE user_id = :u AND revoked_at IS NULL"),
                      {"u": uid}).scalar_one()


def test_forgot_same_answer_for_known_and_unknown(client, db, make_user):
    uid, email, _ = make_user()
    known = client.post("/v1/auth/password/forgot", json={"email": email})
    unknown = client.post("/v1/auth/password/forgot", json={"email": "nobody-here@test.invalid"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    m = db.execute(text("SELECT template, is_mandatory, body, payload FROM dcab.outbound_messages WHERE user_id = :u"),
                   {"u": uid}).one()
    assert m.template == "auth.reset_password" and m.is_mandatory and "token=" not in m.body
    assert set(m.payload) == {"link_enc"}
    client.post("/v1/auth/password/forgot", json={"email": email})  # within 10 minutes: nothing new
    assert db.execute(text("SELECT count(*) FROM dcab.auth_tokens WHERE user_id = :u"), {"u": uid}).scalar_one() == 1


def test_reset_changes_password_and_signs_out_everywhere(client, db, make_user, link_token):
    uid, email, old = make_user()
    a, b = _signed_in(email, old), _signed_in(email, old)
    assert _live_sessions(db, uid) == 2
    db.execute(text("UPDATE dcab.users SET failed_login_count = 3 WHERE id = :u"), {"u": uid})
    client.post("/v1/auth/password/forgot", json={"email": email})
    token = link_token(uid, "auth.reset_password")

    weak = client.post("/v1/auth/password/reset", json={"token": token, "new_password": "short"})
    assert weak.status_code == 422 and weak.json()["error"]["code"] == "weak_password"
    r = client.post("/v1/auth/password/reset", json={"token": token, "new_password": NEW})
    assert r.status_code == 200, r.text
    assert _live_sessions(db, uid) == 0
    assert a.get("/v1/auth/me").status_code == 401 and b.get("/v1/auth/me").status_code == 401
    u = db.execute(text("SELECT failed_login_count, locked_until, password_changed_at FROM dcab.users WHERE id = :u"),
                   {"u": uid}).one()
    assert u.failed_login_count == 0 and u.locked_until is None and u.password_changed_at is not None

    assert client.post("/v1/auth/login", json={"email": email, "password": old}).status_code == 401
    assert client.post("/v1/auth/login", json={"email": email, "password": NEW}).status_code == 200
    again = client.post("/v1/auth/password/reset", json={"token": token, "new_password": "Other-Pass-123"})
    assert again.status_code == 400 and again.json()["error"]["code"] == "invalid_token"


def test_reset_with_unknown_token(client):
    r = client.post("/v1/auth/password/reset", json={"token": "y" * 43, "new_password": NEW})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_token"


def test_change_password_wrong_current_then_success(client, db, make_user):
    uid, email, old = make_user()
    other = _signed_in(email, old)
    client.post("/v1/auth/login", json={"email": email, "password": old})
    wrong = client.post("/v1/auth/password/change", json={"current_password": "Not-My-Password", "new_password": NEW})
    assert wrong.status_code == 400 and wrong.json()["error"]["code"] == "wrong_password"
    assert db.execute(text("SELECT failed_login_count FROM dcab.users WHERE id = :u"), {"u": uid}).scalar_one() == 1

    weak = client.post("/v1/auth/password/change", json={"current_password": old, "new_password": "x" * 129})
    assert weak.status_code == 422 and weak.json()["error"]["code"] == "weak_password"

    r = client.post("/v1/auth/password/change", json={"current_password": old, "new_password": NEW})
    assert r.status_code == 200, r.text
    assert client.get("/v1/auth/me").status_code == 200  # this session stays
    assert other.get("/v1/auth/me").status_code == 401   # the other one is signed out
    assert _live_sessions(db, uid) == 1


def test_change_password_needs_sign_in(client):
    r = client.post("/v1/auth/password/change", json={"current_password": "a" * 10, "new_password": NEW})
    assert r.status_code == 401 and r.json()["error"]["code"] == "not_signed_in"
