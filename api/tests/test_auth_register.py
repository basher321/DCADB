"""BE-02 register (specs/backend/02_auth.md). Each test runs in a rolled-back transaction."""
import random
import re
import secrets

from sqlalchemy import text

from conftest import PASSWORD


def _email():
    return f"reg{secrets.token_hex(6)}@test.invalid"


def _counts(db, email):
    return tuple(db.execute(text("""
        SELECT (SELECT count(*) FROM dcab.users WHERE lower(email) = lower(:e)),
               (SELECT count(*) FROM dcab.auth_tokens t JOIN dcab.users u ON u.id = t.user_id
                 WHERE lower(u.email) = lower(:e)),
               (SELECT count(*) FROM dcab.outbound_messages WHERE lower(to_address) = lower(:e)),
               (SELECT count(*) FROM dcab.audit_logs a JOIN dcab.users u ON u.id = a.entity_id
                 WHERE lower(u.email) = lower(:e))"""), {"e": email}).one())


def test_register_creates_pending_user_hashed_token_and_encrypted_link(client, db, link_token):
    email = _email()
    phone = "017" + "".join(random.choices("0123456789", k=8))
    r = client.post("/v1/auth/register", json={"email": f"  {email} ", "full_name": "Test  Person",
                                               "password": PASSWORD, "phone": phone})
    assert r.status_code == 201, r.text
    assert r.json() == {"message": "Check your email to confirm your account."}

    u = db.execute(text("SELECT * FROM dcab.users WHERE lower(email) = lower(:e)"), {"e": email}).mappings().one()
    assert u["status"] == "pending_verification" and u["role"] == "member" and u["email_verified_at"] is None
    assert u["email"] == email and u["full_name"] == "Test Person" and u["phone"] == "+88" + phone
    assert u["password_hash"].startswith("$argon2id$") and PASSWORD not in u["password_hash"]

    t = db.execute(text("SELECT * FROM dcab.auth_tokens WHERE user_id = :u"), {"u": u["id"]}).mappings().one()
    assert t["purpose"] == "verify_email" and re.fullmatch(r"[0-9a-f]{64}", t["token_hash"])
    assert t["token_hash"] not in r.text and t["used_at"] is None

    m = db.execute(text("SELECT * FROM dcab.outbound_messages WHERE user_id = :u"), {"u": u["id"]}).mappings().one()
    assert m["template"] == "auth.verify_email" and m["is_mandatory"] is True and m["status"] == "queued"
    assert "{link}" in m["body"] and "token=" not in m["body"] and set(m["payload"]) == {"link_enc"}

    token = link_token(u["id"], "auth.verify_email")  # decrypts link_enc and checks the stored hash
    assert token not in r.text and token not in m["body"] and token not in str(m["payload"])

    actions = db.execute(text("SELECT action FROM dcab.audit_logs WHERE entity_id = :u"),
                         {"u": u["id"]}).scalars().all()
    assert actions == ["user.registered"]


def test_duplicate_email_same_answer_and_nothing_created(client, db):
    email = _email()
    first = client.post("/v1/auth/register", json={"email": email, "full_name": "Test Person", "password": PASSWORD})
    before = _counts(db, email)
    again = client.post("/v1/auth/register", json={"email": email.upper(), "full_name": "Someone Else",
                                                   "password": "Another-Pass-99"})
    assert again.status_code == first.status_code == 201
    assert again.json() == first.json()
    assert _counts(db, email) == before  # a verify email was queued moments ago, so none is added


def test_duplicate_of_active_account_creates_nothing(client, db, make_user):
    _, email, _ = make_user()
    before = _counts(db, email)
    r = client.post("/v1/auth/register", json={"email": email, "full_name": "Test Person", "password": PASSWORD})
    assert r.status_code == 201 and r.json() == {"message": "Check your email to confirm your account."}
    assert _counts(db, email) == before


def test_register_validation_and_weak_passwords(client):
    ok = {"email": _email(), "full_name": "Test Person", "password": PASSWORD}
    assert client.post("/v1/auth/register", json={**ok, "role": "admin"}).json()["error"]["code"] == "validation_error"
    assert client.post("/v1/auth/register", json={**ok, "email": "no-at-sign"}).status_code == 422
    assert client.post("/v1/auth/register", json={**ok, "phone": "01212345678"}).status_code == 422
    for bad in ("short", "a" * 12, "x" * 129, ok["email"]):
        r = client.post("/v1/auth/register", json={**ok, "password": bad})
        assert r.status_code == 422 and r.json()["error"]["code"] == "weak_password", bad
