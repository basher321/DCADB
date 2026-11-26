"""BE-02 verify email (specs/backend/02_auth.md)."""
import secrets

from sqlalchemy import text

from conftest import PASSWORD


def _register(client, db):
    email = f"ver{secrets.token_hex(6)}@test.invalid"
    assert client.post("/v1/auth/register", json={"email": email, "full_name": "Test Person",
                                                  "password": PASSWORD}).status_code == 201
    return db.execute(text("SELECT id FROM dcab.users WHERE email = :e"), {"e": email}).scalar_one()


def test_good_token_activates_and_works_once(client, db, link_token):
    uid = _register(client, db)
    token = link_token(uid, "auth.verify_email")
    r = client.post("/v1/auth/verify-email", json={"token": token})
    assert r.status_code == 200 and "message" in r.json()
    u = db.execute(text("SELECT status, email_verified_at FROM dcab.users WHERE id = :u"), {"u": uid}).one()
    assert u.status == "active" and u.email_verified_at is not None
    assert db.execute(text("SELECT used_at FROM dcab.auth_tokens WHERE user_id = :u"), {"u": uid}).scalar_one()

    again = client.post("/v1/auth/verify-email", json={"token": token})
    assert again.status_code == 400 and again.json()["error"]["code"] == "invalid_token"


def test_expired_token_is_invalid(client, db, link_token):
    uid = _register(client, db)
    token = link_token(uid, "auth.verify_email")
    db.execute(text("""UPDATE dcab.auth_tokens SET created_at = now() - interval '2 days',
                       expires_at = now() - interval '1 day' WHERE user_id = :u"""), {"u": uid})
    r = client.post("/v1/auth/verify-email", json={"token": token})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_token"
    status = db.execute(text("SELECT status FROM dcab.users WHERE id = :u"), {"u": uid}).scalar_one()
    assert status == "pending_verification"


def test_unknown_or_malformed_token_is_invalid(client):
    for token in ("x" * 43, "not a token!", ""):
        r = client.post("/v1/auth/verify-email", json={"token": token})
        assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_token"
