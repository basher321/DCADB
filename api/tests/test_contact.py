"""BE-09 contact form and staff inbox (specs/backend/09_notifications_messages.md contract 5), on
staging, rolled back. The test client always comes from 203.0.113.9 (a documentation address)."""
import secrets

from sqlalchemy import text

from app.services.contact_service import LIMIT_PER_HOUR

THANKS = {"message": "Thank you. We will get back to you soon."}


def _form(**extra):
    return {"name": "Test Sender", "email": f"sender{secrets.token_hex(4)}@realmail.example.org",
            "subject": f"Question {secrets.token_hex(4)}", "message": "Hello, I have a question.", **extra}


def _clear_ip(db):
    """Sample rows from the same documentation address would count toward the hourly limit."""
    db.execute(text("""UPDATE dcab.contact_messages SET ip = NULL WHERE ip = CAST('203.0.113.9' AS inet)
                       AND created_at > now() - interval '1 hour'"""))


def test_message_stored_receipt_queued_staff_notified(client, db):
    _clear_ip(db)
    form = _form()
    r = client.post("/v1/contact", json=form)
    assert r.status_code == 201 and r.json() == THANKS
    msg = db.execute(text("SELECT status, ip::text, user_agent FROM dcab.contact_messages WHERE email = :e"),
                     {"e": form["email"]}).one()
    assert msg.status == "new" and msg.ip.startswith("203.0.113.9") and msg.user_agent
    mail = db.execute(text("SELECT template, is_mandatory FROM dcab.outbound_messages WHERE to_address = :e"),
                      {"e": form["email"]}).all()
    assert [tuple(m) for m in mail] == [("contact.received", True)]
    staff = db.execute(text("""SELECT count(*) FROM dcab.users WHERE role IN ('admin', 'content_editor', 'super_admin')
                               AND status = 'active'""")).scalar_one()
    notes = db.execute(text("SELECT count(*) FROM dcab.notifications WHERE title = :t"),
                       {"t": f"New contact message: {form['subject']}"}).scalar_one()
    assert notes == min(staff, 50)


def test_trap_field_stored_as_spam_nothing_queued(client, db):
    _clear_ip(db)
    form = _form(website="http://spam.example")
    r = client.post("/v1/contact", json=form)
    assert r.status_code == 201 and r.json() == THANKS
    assert db.execute(text("SELECT status FROM dcab.contact_messages WHERE email = :e"),
                      {"e": form["email"]}).scalar_one() == "spam"
    assert db.execute(text("SELECT count(*) FROM dcab.outbound_messages WHERE to_address = :e"),
                      {"e": form["email"]}).scalar_one() == 0
    assert db.execute(text("SELECT count(*) FROM dcab.notifications WHERE title = :t"),
                      {"t": f"New contact message: {form['subject']}"}).scalar_one() == 0


def test_sixth_message_in_an_hour_429(client, db):
    _clear_ip(db)
    for _ in range(LIMIT_PER_HOUR):
        assert client.post("/v1/contact", json=_form()).status_code == 201
    r = client.post("/v1/contact", json=_form())
    assert r.status_code == 429 and r.json()["error"]["code"] == "too_many_requests"


def test_reply_queues_email_and_sets_answered(client, db, signed_in):
    _clear_ip(db)
    form = _form()
    client.post("/v1/contact", json=form)
    mid = db.execute(text("SELECT id FROM dcab.contact_messages WHERE email = :e"), {"e": form["email"]}).scalar_one()
    uid, _, h = signed_in("content_editor")
    listed = client.get(f"/v1/admin/contact-messages?status=new&q={form['subject']}", headers=h).json()
    assert listed["total"] == 1 and listed["items"][0]["id"] == str(mid)
    r = client.patch(f"/v1/admin/contact-messages/{mid}", json={"status": "in_progress", "staff_note": "Looking"},
                     headers=h)
    assert r.status_code == 200 and r.json()["status"] == "in_progress" and r.json()["staff_note"] == "Looking"
    r = client.post(f"/v1/admin/contact-messages/{mid}/reply", json={"message": "Here is our answer."}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "replied" and r.json()["replied_at"]
    body = db.execute(text("""SELECT body FROM dcab.outbound_messages WHERE to_address = :e AND template = 'contact.reply'"""),
                      {"e": form["email"]}).scalar_one()
    assert "Here is our answer." in body and "> Hello, I have a question." in body
    actions = db.execute(text("SELECT action FROM dcab.audit_logs WHERE entity_id = :m ORDER BY occurred_at"),
                         {"m": mid}).scalars().all()
    assert set(actions) == {"contact.updated", "contact.replied"}


def test_member_cannot_open_inbox(client, signed_in):
    _, _, h = signed_in("member")
    assert client.get("/v1/admin/contact-messages", headers=h).status_code == 403
    _, _, f = signed_in("finance")
    assert client.get("/v1/admin/contact-messages", headers=f).status_code == 403
