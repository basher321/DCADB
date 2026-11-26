"""BE-02 account tests (specs/api/02_auth.md), against staging, rolled back after each test."""
import re

from sqlalchemy import text

PASSWORD = "correct horse battery staple"


def emailed_token(db, email: str, template: str) -> str:
    body = db.execute(text("""SELECT body FROM dcab.outbound_messages WHERE lower(to_address) = lower(:e) AND template = :t
                              ORDER BY created_at DESC LIMIT 1"""), {"e": email, "t": template}).scalar_one()
    return re.search(r"token=([A-Za-z0-9_-]+)", body).group(1)


def register_and_verify(client, db, email="new.person@example.com", phone=None):
    r = client.post("/v1/auth/register", json={"full_name": "New Person", "email": email, "password": PASSWORD,
                                               "phone": phone})
    assert r.status_code == 201
    assert client.post("/v1/auth/verify-email", json={"token": emailed_token(db, email, "auth.verify_email")}).status_code == 200


def login(client, email="new.person@example.com", password=PASSWORD):
    return client.post("/v1/auth/login", json={"email": email, "password": password})


def test_register_creates_pending_user_and_queues_email(client, db):
    r = client.post("/v1/auth/register", json={"full_name": "Pending Person", "email": "Pending@Example.com",
                                               "phone": "01712345670", "password": PASSWORD})
    assert r.status_code == 201
    u = db.execute(text("SELECT status, phone, password_hash, role FROM dcab.users WHERE lower(email) = 'pending@example.com'")).one()
    assert u.status == "pending_verification" and u.phone == "+8801712345670" and u.role == "member"
    assert u.password_hash.startswith("$argon2id$") and PASSWORD not in u.password_hash
    msg = db.execute(text("SELECT subject, status FROM dcab.outbound_messages WHERE lower(to_address) = 'pending@example.com'")).one()
    assert msg.status == "queued" and "Confirm" in msg.subject
    # the raw token is only in the email; the database keeps its sha256
    token = emailed_token(db, "Pending@Example.com", "auth.verify_email")
    assert db.execute(text("SELECT count(*) FROM dcab.auth_tokens WHERE token_hash = :t"), {"t": token}).scalar_one() == 0


def test_register_same_reply_for_existing_email(client, db):
    register_and_verify(client, db)
    before = db.execute(text("SELECT count(*) FROM dcab.users")).scalar_one()
    r = client.post("/v1/auth/register", json={"full_name": "Someone Else", "email": "NEW.PERSON@example.com",
                                               "password": PASSWORD})
    assert r.status_code == 201
    assert db.execute(text("SELECT count(*) FROM dcab.users")).scalar_one() == before


def test_register_validation(client):
    assert client.post("/v1/auth/register", json={"full_name": "Short Pass", "email": "s@example.com",
                                                  "password": "short"}).status_code == 422
    assert client.post("/v1/auth/register", json={"full_name": "Bad Phone", "email": "b@example.com",
                                                  "password": PASSWORD, "phone": "123"}).status_code == 422


def test_unverified_user_cannot_sign_in(client):
    client.post("/v1/auth/register", json={"full_name": "Not Yet", "email": "not.yet@example.com", "password": PASSWORD})
    assert login(client, "not.yet@example.com").status_code == 403


def test_verify_link_works_once(client, db):
    client.post("/v1/auth/register", json={"full_name": "Once Only", "email": "once@example.com", "password": PASSWORD})
    token = emailed_token(db, "once@example.com", "auth.verify_email")
    assert client.post("/v1/auth/verify-email", json={"token": token}).status_code == 200
    assert client.post("/v1/auth/verify-email", json={"token": token}).status_code == 400
    assert client.post("/v1/auth/verify-email", json={"token": "x" * 43}).status_code == 400


def test_login_me_logout(client, db):
    register_and_verify(client, db)
    r = login(client)
    assert r.status_code == 200
    cookie = r.cookies.get("dcab_session")
    assert cookie and "httponly" in r.headers["set-cookie"].lower() and "samesite=lax" in r.headers["set-cookie"].lower()
    me = client.get("/v1/auth/me").json()
    assert me["email"] == "new.person@example.com" and me["member"] is None
    stored = db.execute(text("SELECT token_hash FROM dcab.user_sessions s JOIN dcab.users u ON u.id = s.user_id "
                             "WHERE u.email = 'new.person@example.com'")).scalar_one()
    assert stored != cookie and len(stored) == 64
    assert client.post("/v1/auth/logout").status_code == 200
    client.cookies.set("dcab_session", cookie)
    assert client.get("/v1/auth/me").status_code == 401
    actions = {r[0] for r in db.execute(text("SELECT a.action FROM dcab.audit_logs a JOIN dcab.users u ON u.id = a.actor_user_id "
                                             "WHERE u.email = 'new.person@example.com'"))}
    assert {"auth.register", "auth.login", "auth.logout"} <= actions


def test_wrong_password_and_lockout(client, db):
    register_and_verify(client, db)
    for _ in range(4):
        assert login(client, password="wrong password!").status_code == 401
    assert db.execute(text("SELECT failed_login_count FROM dcab.users WHERE email = 'new.person@example.com'")).scalar_one() == 4
    assert login(client, password="wrong password!").status_code == 401  # 5th: locks
    assert login(client).status_code == 423  # even the right password waits
    assert login(client, "nobody.here@example.com").status_code == 401


def test_sample_accounts_cannot_sign_in(client):
    # DB-09 sample users have a password hash nobody can match
    assert login(client, "sample.4321@example.test", "anything at all").status_code in (401, 422)


def test_suspended_user_cannot_sign_in(client, db):
    register_and_verify(client, db)
    db.execute(text("UPDATE dcab.users SET status = 'suspended' WHERE email = 'new.person@example.com'"))
    assert login(client).status_code == 403


def test_forgot_and_reset_password(client, db):
    register_and_verify(client, db)
    old = login(client).cookies.get("dcab_session")
    assert client.post("/v1/auth/password/forgot", json={"email": "new.person@example.com"}).status_code == 202
    assert client.post("/v1/auth/password/forgot", json={"email": "nobody@example.com"}).status_code == 202
    token = emailed_token(db, "new.person@example.com", "auth.reset_password")
    new_pw = "a brand new long password"
    assert client.post("/v1/auth/password/reset", json={"token": token, "password": new_pw}).status_code == 200
    assert client.post("/v1/auth/password/reset", json={"token": token, "password": new_pw}).status_code == 400
    client.cookies.set("dcab_session", old)
    assert client.get("/v1/auth/me").status_code == 401  # all sessions signed out
    client.cookies.clear()
    assert login(client).status_code == 401
    assert login(client, password=new_pw).status_code == 200


def test_change_password(client, db):
    register_and_verify(client, db)
    login(client)
    assert client.post("/v1/auth/password/change", json={"current_password": "not it",
                                                         "new_password": "another long password"}).status_code == 400
    assert client.post("/v1/auth/password/change", json={"current_password": PASSWORD,
                                                         "new_password": "another long password"}).status_code == 200
    assert client.get("/v1/auth/me").status_code == 200  # this session stays signed in
    client.cookies.clear()
    assert login(client, password="another long password").status_code == 200


def test_foreign_origin_rejected(client):
    r = client.post("/v1/auth/login", json={"email": "a@example.com", "password": "x"},
                    headers={"Origin": "https://evil.example.com"})
    assert r.status_code == 403


def test_bearer_token_also_works(client, db):
    register_and_verify(client, db)
    token = login(client).cookies.get("dcab_session")
    client.cookies.clear()
    assert client.get("/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200
