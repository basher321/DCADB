"""BE-02 /me, logout, suspended sessions and the whole flow (specs/backend/02_auth.md)."""
import secrets

from sqlalchemy import text

from app.core.security import token_hash
from conftest import PASSWORD


def test_me_with_and_without_cookie(client, make_user):
    uid, email, password = make_user(role="finance")
    r = client.get("/v1/auth/me")
    assert r.status_code == 401 and r.json()["error"]["code"] == "not_signed_in"
    client.post("/v1/auth/login", json={"email": email, "password": password})
    r = client.get("/v1/auth/me")
    assert r.status_code == 200
    assert r.json()["user"]["id"] == uid and r.json()["user"]["role"] == "finance"
    assert "password_hash" not in r.text and "session_id" not in r.text


def test_logout_revokes_the_session(client, db, make_user):
    _, email, password = make_user()
    client.post("/v1/auth/login", json={"email": email, "password": password})
    token = client.cookies["dcab_session"]
    r = client.post("/v1/auth/logout")
    assert r.status_code == 200 and "dcab_session=" in r.headers["set-cookie"]
    assert db.execute(text("SELECT revoked_at FROM dcab.user_sessions WHERE token_hash = :h"),
                      {"h": token_hash(token)}).scalar_one() is not None
    client.cookies.set("dcab_session", token)  # replaying the old cookie does not work either
    assert client.get("/v1/auth/me").status_code == 401
    client.cookies.clear()
    assert client.post("/v1/auth/logout").status_code == 200  # not signed in: 200 anyway


def test_suspended_after_sign_in_is_signed_out(client, db, make_user):
    uid, email, password = make_user()
    client.post("/v1/auth/login", json={"email": email, "password": password})
    db.execute(text("UPDATE dcab.users SET status = 'suspended' WHERE id = :u"), {"u": uid})
    assert client.get("/v1/auth/me").status_code == 401


def test_full_flow_register_verify_login_me_logout(client, db, link_token):
    """Stands in for the spec's manual dev-server check (there is no dev server on this host)."""
    email = f"flow{secrets.token_hex(6)}@test.invalid"
    assert client.post("/v1/auth/register", json={"email": email, "full_name": "Flow Person",
                                                  "password": PASSWORD}).status_code == 201
    uid = db.execute(text("SELECT id FROM dcab.users WHERE email = :e"), {"e": email}).scalar_one()
    queued = db.execute(text("SELECT count(*) FROM dcab.outbound_messages WHERE user_id = :u AND status = 'queued'"),
                        {"u": uid}).scalar_one()
    assert queued == 1
    assert client.post("/v1/auth/verify-email", json={"token": link_token(uid, "auth.verify_email")}).status_code == 200
    assert client.post("/v1/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200
    assert client.get("/v1/auth/me").json()["user"]["email"] == email
    assert client.post("/v1/auth/logout").status_code == 200
    assert client.get("/v1/auth/me").status_code == 401


# QA audit: /v1/auth/session answers 200 for signed-out visitors (the website header) and returns the
# signed-in user otherwise; /v1/auth/me still answers 401 when signed out.

def test_session_signed_out_is_200_null(client):
    r = client.get("/v1/auth/session")
    assert r.status_code == 200 and r.json() == {"user": None}
    assert client.get("/v1/auth/me").status_code == 401


def test_session_signed_in(client, signed_in):
    uid, email, h = signed_in("admin")
    r = client.get("/v1/auth/session", headers=h)
    assert r.status_code == 200 and r.json()["user"]["id"] == uid and r.json()["user"]["email"] == email
    assert client.get("/v1/auth/session", headers={"Cookie": "dcab_session=forged"}).json() == {"user": None}
