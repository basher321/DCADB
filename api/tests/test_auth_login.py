"""BE-02 login and lockout (specs/backend/02_auth.md)."""
from sqlalchemy import text

from app.core import ratelimit
from app.core.security import token_hash


def _login(client, email, password):
    return client.post("/v1/auth/login", json={"email": email, "password": password})


def test_login_sets_httponly_cookie_and_creates_session(client, db, make_user):
    uid, email, password = make_user()
    r = _login(client, email.upper(), password)  # letter case does not matter
    assert r.status_code == 200, r.text
    cookie = r.headers["set-cookie"]
    assert cookie.startswith("dcab_session=") and "HttpOnly" in cookie and "samesite=lax" in cookie.lower()
    assert "Path=/" in cookie and "Max-Age=604800" in cookie
    token = client.cookies["dcab_session"]
    s = db.execute(text("SELECT user_id, ip, user_agent, revoked_at FROM dcab.user_sessions WHERE token_hash = :h"),
                   {"h": token_hash(token)}).one()
    assert str(s.user_id) == uid and s.revoked_at is None and str(s.ip) == "203.0.113.9"
    assert set(r.json()["user"]) == {"id", "email", "full_name", "phone", "role", "status", "email_verified_at"}
    for hidden in ("password_hash", "failed_login_count", "locked_until", "$argon2id$", token):
        assert hidden not in r.text
    u = db.execute(text("SELECT failed_login_count, last_login_at FROM dcab.users WHERE id = :u"), {"u": uid}).one()
    assert u.failed_login_count == 0 and u.last_login_at is not None


def test_wrong_password_same_answer_as_unknown_email(client, make_user):
    _, email, _ = make_user()
    wrong = _login(client, email, "Wrong-Password-1")
    unknown = _login(client, "nobody-here@test.invalid", "Wrong-Password-1")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["code"] == unknown.json()["error"]["code"] == "invalid_credentials"
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"] == "Email or password is incorrect."


def test_five_wrong_passwords_lock_the_account(client, db, make_user):
    uid, email, password = make_user()
    for i in range(4):
        assert _login(client, email, f"Wrong-Password-{i}").status_code == 401
    assert db.execute(text("SELECT failed_login_count FROM dcab.users WHERE id = :u"), {"u": uid}).scalar_one() == 4
    assert _login(client, email, "Wrong-Password-5").status_code == 401
    u = db.execute(text("SELECT failed_login_count, locked_until > now() AS locked FROM dcab.users WHERE id = :u"),
                   {"u": uid}).one()
    assert u.failed_login_count == 0 and u.locked
    ratelimit.reset()  # 5 per minute per email would otherwise answer 429 first
    r = _login(client, email, password)  # even the right password
    assert r.status_code == 423 and r.json()["error"]["code"] == "account_locked"
    assert r.json()["error"]["details"]["minutes_left"] in (15, 16)


def test_unverified_suspended_archived_refused(client, make_user):
    _, email, password = make_user(status="pending_verification", verified=False)
    r = _login(client, email, password)
    assert r.status_code == 403 and r.json()["error"]["code"] == "email_not_verified"
    for status in ("suspended", "archived"):
        _, email, password = make_user(status=status)
        r = _login(client, email, password)
        assert r.status_code == 403 and r.json()["error"]["code"] == "account_disabled", status
        assert "password_hash" not in r.text


def test_very_long_password_refused_before_hashing(client, make_user):
    _, email, _ = make_user()
    r = _login(client, email, "x" * 129)
    assert r.status_code == 422 and r.json()["error"]["code"] == "weak_password"
