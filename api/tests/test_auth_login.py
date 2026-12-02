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
    assert set(r.json()["user"]) == {"id", "email", "full_name", "phone", "role", "status", "email_verified_at", "permissions"}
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


def test_first_sign_in_becomes_super_admin_only_while_there_is_none(client, db, make_user):
    db.execute(text("UPDATE dcab.users SET role = 'admin' WHERE role = 'super_admin'"))  # rolled back after the test
    uid, email, password = make_user(status="pending_verification", verified=False)
    _, email2, password2 = make_user()
    assert _login(client, email, "Wrong-Password-1").status_code == 401  # a wrong password changes nothing
    assert db.execute(text("SELECT role FROM dcab.users WHERE id = :u"), {"u": uid}).scalar_one() == "member"
    r = _login(client, email, password)
    assert r.status_code == 200, r.text
    user = r.json()["user"]
    assert user["role"] == "super_admin" and user["status"] == "active" and user["email_verified_at"]
    assert db.execute(text("""SELECT count(*) FROM dcab.audit_logs
                              WHERE action = 'user.super_admin_created' AND entity_id = :u"""),
                      {"u": uid}).scalar_one() == 1
    r2 = _login(client, email2, password2)  # a super admin exists now: the next sign-in stays a member
    assert r2.status_code == 200 and r2.json()["user"]["role"] == "member"


def test_staff_page_setup_creates_the_first_super_admin_once(client, db, make_user):
    ratelimit.reset()
    db.execute(text("UPDATE dcab.users SET role = 'admin' WHERE role = 'super_admin'"))  # rolled back after the test
    assert client.get("/v1/auth/setup").json() == {"needed": True}
    r = client.post("/v1/auth/setup", json={"email": "Owner.Setup@Test.invalid", "password": "Owner-Password-12"})
    assert r.status_code == 201, r.text
    user = r.json()["user"]
    assert user["role"] == "super_admin" and user["status"] == "active" and user["email_verified_at"]
    assert client.cookies.get("dcab_session") and "Owner-Password-12" not in r.text
    assert db.execute(text("""SELECT count(*) FROM dcab.audit_logs a JOIN dcab.users u ON u.id = a.entity_id
                              WHERE a.action = 'user.super_admin_created' AND lower(u.email) = 'owner.setup@test.invalid'"""
                           )).scalar_one() == 1
    assert client.get("/v1/auth/setup").json() == {"needed": False}
    again = client.post("/v1/auth/setup", json={"email": "someone.else@test.invalid", "password": "Other-Password-12"})
    assert again.status_code == 409 and again.json()["error"]["code"] == "setup_done"


def test_staff_page_setup_with_an_existing_account_needs_its_password(client, db, make_user):
    ratelimit.reset()
    db.execute(text("UPDATE dcab.users SET role = 'admin' WHERE role = 'super_admin'"))
    uid, email, password = make_user(status="pending_verification", verified=False)
    bad = client.post("/v1/auth/setup", json={"email": email, "password": "Wrong-Password-12"})
    assert bad.status_code == 401
    assert db.execute(text("SELECT role FROM dcab.users WHERE id = :u"), {"u": uid}).scalar_one() == "member"
    ok = client.post("/v1/auth/setup", json={"email": email, "password": password})
    assert ok.status_code == 201 and ok.json()["user"]["role"] == "super_admin"
