"""BE-03 admin settings and mail tests (specs/api/03_settings_mail.md), on staging, rolled back."""
import hashlib
import secrets

from sqlalchemy import text

from app.mailer import send_queued


def signed_in(db, role: str) -> dict:
    """Create a user with this role and a session; return the session cookie header (BE-02:
    sessions are cookie-only)."""
    email = f"{role}.{secrets.token_hex(4)}@example.com"
    uid = db.execute(text("""INSERT INTO dcab.users (email, full_name, password_hash, role, status, email_verified_at)
                             VALUES (:e, :n, '$argon2id$v=19$m=65536,t=3,p=4$dGVzdHNhbHQ$dGVzdGhhc2g', :r, 'active', now())
                             RETURNING id"""), {"e": email, "n": f"Test {role}", "r": role}).scalar_one()
    token = secrets.token_urlsafe(32)
    db.execute(text("""INSERT INTO dcab.user_sessions (user_id, token_hash, expires_at)
                       VALUES (:u, :h, now() + interval '1 day')"""),
               {"u": uid, "h": hashlib.sha256(token.encode()).hexdigest()})
    return {"Cookie": f"dcab_session={token}"}


def test_only_super_admin_sees_integration_settings(client, db):
    assert client.get("/v1/admin/settings").status_code == 401
    assert client.get("/v1/admin/settings", headers=signed_in(db, "admin")).status_code == 403
    assert client.get("/v1/admin/settings", headers=signed_in(db, "member")).status_code == 403
    r = client.get("/v1/admin/settings", headers=signed_in(db, "super_admin"))
    assert r.status_code == 200
    keys = {s["key"] for s in r.json()}
    assert {"mail.smtp_host", "mail.smtp_password", "sslcommerz.store_id", "sslcommerz.store_password",
            "payments.bkash_number"} <= keys


def test_secret_is_encrypted_and_never_returned(client, db):
    h = signed_in(db, "super_admin")
    secret = "very-secret-smtp-pass-123"
    r = client.put("/v1/admin/settings/mail.smtp_password", json={"value": secret}, headers=h)
    assert r.status_code == 200 and r.json() == {"key": "mail.smtp_password", "is_set": True, "value": None}
    stored = db.execute(text("SELECT value_encrypted, is_secret FROM dcab.integration_settings "
                             "WHERE key = 'mail.smtp_password'")).one()
    assert stored.is_secret and secret not in stored.value_encrypted and stored.value_encrypted.startswith("gAAAAA")
    listed = {s["key"]: s for s in client.get("/v1/admin/settings", headers=h).json()}
    assert listed["mail.smtp_password"]["is_set"] is True and listed["mail.smtp_password"]["value"] is None
    assert secret not in client.get("/v1/admin/settings", headers=h).text
    audit = db.execute(text("SELECT summary, details::text FROM dcab.audit_logs WHERE action = 'settings.updated' "
                            "ORDER BY occurred_at DESC LIMIT 1")).one()
    assert "mail.smtp_password" in audit.details and secret not in audit.summary + audit.details


def test_plain_settings_validation_and_clear(client, db):
    h = signed_in(db, "super_admin")
    assert client.put("/v1/admin/settings/mail.smtp_host", json={"value": "mail.dcaban.org"}, headers=h).json()["value"] == "mail.dcaban.org"
    assert client.put("/v1/admin/settings/mail.smtp_port", json={"value": "70000"}, headers=h).status_code == 422
    assert client.put("/v1/admin/settings/mail.smtp_port", json={"value": "abc"}, headers=h).status_code == 422
    assert client.put("/v1/admin/settings/sslcommerz.mode", json={"value": "production"}, headers=h).status_code == 422
    assert client.put("/v1/admin/settings/mail.from_address", json={"value": "not-an-email"}, headers=h).status_code == 422
    assert client.put("/v1/admin/settings/no.such.key", json={"value": "x"}, headers=h).status_code == 404
    r = client.put("/v1/admin/settings/payments.bkash_number", json={"value": "01712-345678"}, headers=h)
    assert r.json()["value"] == "+8801712345678"
    r = client.put("/v1/admin/settings/mail.smtp_host", json={"value": None}, headers=h)
    assert r.json() == {"key": "mail.smtp_host", "is_set": False, "value": None}


def test_admin_cannot_change_integration_settings(client, db):
    r = client.put("/v1/admin/settings/sslcommerz.store_id", json={"value": "abc"}, headers=signed_in(db, "admin"))
    assert r.status_code == 403


def test_mail_not_configured(client, db):
    h = signed_in(db, "super_admin")
    # staging has no mail account; clear the host inside this test's transaction to be sure
    client.put("/v1/admin/settings/mail.smtp_host", json={"value": None}, headers=h)
    r = client.post("/v1/admin/settings/mail/test", headers=h)
    assert r.status_code == 409 and "Settings page" in r.json()["error"]["message"]
    assert send_queued(db)["skipped"] == "mail not configured"


def test_website_settings_editable_by_admin(client, db):
    """BE-09: site settings are admin-only (content editors no longer)."""
    assert client.put("/v1/admin/site-settings/contact", json={"value": {"address": "X"}},
                      headers=signed_in(db, "member")).status_code == 403
    assert client.put("/v1/admin/site-settings/contact", json={"value": {"address": "X"}},
                      headers=signed_in(db, "content_editor")).status_code == 403
    h = signed_in(db, "admin")
    new = {"address": "Dhaka, Bangladesh", "email": "info@dcaban.org", "phone": "+8801712345678"}
    assert client.put("/v1/admin/site-settings/contact", json={"value": new}, headers=h).status_code == 200
    assert client.get("/v1/public/settings").json()["contact"] == new
    listed = client.get("/v1/admin/site-settings", headers=h).json()
    assert any(s["key"] == "home.portals" for s in listed)


# --- BE-09 site settings (specs/backend/09_notifications_messages.md contract 6) ---------------------------------

def test_public_settings_show_public_keys(client, db):
    r = client.get("/v1/settings/public")
    assert r.status_code == 200 and r.headers["cache-control"] == "public, max-age=60"
    public = set(db.execute(text("SELECT key FROM dcab.site_settings WHERE is_public")).scalars())
    private = set(db.execute(text("SELECT key FROM dcab.site_settings WHERE NOT is_public")).scalars())
    assert set(r.json()) == public and not (set(r.json()) & private)


def test_site_setting_shapes(client, db):
    h = signed_in(db, "admin")
    r = client.put("/v1/admin/site-settings/contact.phone", json={"value": "12345"}, headers=h)
    assert r.status_code == 422
    assert client.put("/v1/admin/site-settings/no.such.key", json={"value": "x"}, headers=h).status_code == 404
    r = client.put("/v1/admin/site-settings/contact.address", json={"value": "Room 4, door password 1234"}, headers=h)
    assert r.status_code == 422 and r.json()["error"]["code"] == "secret_not_allowed"
    assert client.put("/v1/admin/site-settings/social.linkedin_url", json={"value": "http://x.example"},
                      headers=h).status_code == 422
    r = client.put("/v1/admin/site-settings/contact.phone", json={"value": "01712-345678"}, headers=h)
    assert r.status_code == 200 and r.json()["value"] == "+8801712345678"


def test_site_setting_change_writes_revision_and_audit(client, db):
    h = signed_in(db, "admin")
    assert client.put("/v1/admin/site-settings/site.tagline", json={"value": "First tagline"}, headers=h).status_code == 200
    assert client.put("/v1/admin/site-settings/site.tagline", json={"value": "Second tagline"}, headers=h).status_code == 200
    revs = client.get("/v1/admin/site-settings/site.tagline/revisions", headers=h).json()
    assert "First tagline" in [r["value"] for r in revs]  # the value before the second change
    audits = db.execute(text("""SELECT count(*) FROM dcab.audit_logs WHERE action = 'settings.changed'
                                AND details->>'key' = 'site.tagline' AND occurred_at = now()""")).scalar_one()
    assert audits == 2
    assert client.get("/v1/admin/site-settings/site.tagline/revisions",
                      headers=signed_in(db, "content_editor")).status_code == 403


# --- BE-20 home page pictures and sample ID card (specs/backend/20_website_settings.md) ----------------------------

def test_home_pictures_and_sample_card(client, db):
    card = {"show": False, "name": "Your name", "member_no": "DCAB-2026-00001", "category": "", "status": ""}
    assert client.put("/v1/admin/site-settings/home.sample_id_card", json={"value": card},
                      headers=signed_in(db, "member")).status_code == 403
    h = signed_in(db, "admin")
    media = "/v1/media/00000000-0000-4000-8000-000000000001"
    assert client.put("/v1/admin/site-settings/home.member_benefits_image", json={"value": media},
                      headers=h).json()["value"] == media
    assert client.put("/v1/admin/site-settings/home.portal_image", json={"value": ""}, headers=h).status_code == 200
    assert client.put("/v1/admin/site-settings/home.portal_image", json={"value": "/etc/passwd"},
                      headers=h).status_code == 422
    assert client.put("/v1/admin/site-settings/home.sample_id_card", json={"value": card}, headers=h).status_code == 200
    assert client.put("/v1/admin/site-settings/home.sample_id_card", json={"value": {**card, "qr": "x"}},
                      headers=h).status_code == 422
    public = client.get("/v1/settings/public").json()
    assert public["home.member_benefits_image"] == media and public["home.portal_image"] == ""
    assert public["home.sample_id_card"] == card


def test_member_numbers_pictures(client, db):
    keys = ("home.stats_total_image", "home.stats_student_image", "home.stats_professional_image",
            "home.stats_total_image_2", "home.stats_student_image_2", "home.stats_professional_image_2")
    assert client.put(f"/v1/admin/site-settings/{keys[0]}", json={"value": ""},
                      headers=signed_in(db, "member")).status_code == 403
    h = signed_in(db, "admin")
    media = "/v1/media/00000000-0000-4000-8000-000000000002"
    for k in keys:
        assert client.put(f"/v1/admin/site-settings/{k}", json={"value": media}, headers=h).json()["value"] == media
        assert client.put(f"/v1/admin/site-settings/{k}", json={"value": "/etc/passwd"}, headers=h).status_code == 422
    assert client.put(f"/v1/admin/site-settings/{keys[2]}", json={"value": ""}, headers=h).status_code == 200
    public = client.get("/v1/settings/public").json()
    assert public[keys[0]] == media and public[keys[1]] == media and public[keys[2]] == ""
    assert public[keys[3]] == media and public[keys[4]] == media and public[keys[5]] == media
