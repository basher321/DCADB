"""BE-09 outbox sender (specs/backend/09_notifications_messages.md contract 1), on staging, rolled back.
smtplib.SMTP is replaced by a fake that records messages; nothing reaches the network. Each round is
limited to the rows the test made (only_ids), because staging holds many sample rows."""
import logging
import secrets

import pytest
from sqlalchemy import text

from app.core import config
from app.integrations import mailer
from app.services import outbox_sender
from app.services.outbox import queue_email

SMTP_PASSWORD = "Smtp-Pass-Never-Logged-77"
ACCOUNT = {"mail.smtp_host": "smtp.fake.local", "mail.smtp_port": "587", "mail.smtp_security": "starttls",
           "mail.smtp_username": "sender@dcaban.org", "mail.smtp_password": SMTP_PASSWORD,
           "mail.from_address": "noreply@dcaban.org", "mail.from_name": "DCAB"}


class FakeSMTP:
    sent: list = []
    fail_with: Exception | None = None
    connections = 0

    def __init__(self, host, port, timeout=None):
        assert host == "smtp.fake.local" and timeout == mailer.TIMEOUT
        FakeSMTP.connections += 1

    def starttls(self, context=None):
        pass

    def login(self, user, password):
        pass

    def send_message(self, msg):
        if FakeSMTP.fail_with is not None:
            raise FakeSMTP.fail_with
        FakeSMTP.sent.append(msg)

    def quit(self):
        pass


@pytest.fixture()
def smtp(monkeypatch):
    FakeSMTP.sent = []
    FakeSMTP.fail_with = None
    FakeSMTP.connections = 0
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setattr(mailer, "account", lambda db: dict(ACCOUNT))
    return FakeSMTP


@pytest.fixture()
def redirect(monkeypatch):
    monkeypatch.setenv("MAIL_MODE", "redirect")
    monkeypatch.setenv("MAIL_REDIRECT_TO", "inbox@redirect.example.org")


def _queue(db, to=None, *, template="broadcast.general", subject="Hello", body="Hello there", user_id=None,
           mandatory=True, link=None, channel="email", payload=None):
    to = to or f"person{secrets.token_hex(4)}@realmail.example.org"
    if channel == "email" and payload is None:
        queue_email(db, user_id=user_id, to=to, template=template, subject=subject, body=body, link=link,
                    mandatory=mandatory)
        # one row per (address, mandatory) in these tests; created_at is the same for every row of a transaction
        return db.execute(text("SELECT id FROM dcab.outbound_messages WHERE to_address = :t AND is_mandatory = :m"),
                          {"t": to, "m": mandatory}).scalar_one(), to
    import json
    mid = db.execute(text("""INSERT INTO dcab.outbound_messages (channel, to_address, user_id, template, subject, body,
                                                                 payload, is_mandatory)
                             VALUES (:c, :t, :u, :tpl, :s, :b, CAST(:p AS jsonb), :m) RETURNING id"""),
                     {"c": channel, "t": to, "u": user_id, "tpl": template, "s": subject if channel == "email" else None,
                      "b": body, "p": json.dumps(payload or {}), "m": mandatory}).scalar_one()
    return mid, to


def _row(db, mid):
    return db.execute(text("SELECT * FROM dcab.outbound_messages WHERE id = :i"), {"i": mid}).mappings().one()


def test_redirect_sends_to_redirect_inbox_with_masked_prefix(db, smtp, redirect):
    mid, to = _queue(db, "tahmid@domain.com", subject="Your receipt")
    counts = outbox_sender.run_once(db, only_ids=[mid])
    assert counts["sent"] == 1
    msg = smtp.sent[0]
    assert msg["To"] == "inbox@redirect.example.org"
    assert msg["Subject"].startswith("[STAGING to t***@d***.com] ")
    assert msg["Auto-Submitted"] == "auto-generated" and msg["Message-ID"]
    row = _row(db, mid)
    assert row["status"] == "sent" and row["sent_at"] is not None and row["provider_message_id"] == msg["Message-ID"]


def test_live_mode_refused_outside_production(monkeypatch):
    monkeypatch.setenv("DCAB_ENV", "staging")
    monkeypatch.setenv("MAIL_MODE", "live")
    with pytest.raises(RuntimeError, match="MAIL_MODE=live"):
        config.check_messaging()
    monkeypatch.setenv("MAIL_MODE", "redirect")
    monkeypatch.delenv("MAIL_REDIRECT_TO", raising=False)
    with pytest.raises(RuntimeError, match="MAIL_REDIRECT_TO"):
        config.check_messaging()
    monkeypatch.setenv("MAIL_MODE", "off")
    monkeypatch.setenv("SMS_MODE", "live")
    with pytest.raises(RuntimeError, match="SMS_MODE=live"):
        config.check_messaging()


def test_off_mode_leaves_rows_queued(db, smtp, monkeypatch):
    monkeypatch.setenv("MAIL_MODE", "off")
    a, _ = _queue(db)
    b, _ = _queue(db)
    counts = outbox_sender.run_once(db, only_ids=[a, b])
    assert counts["sent"] == 0 and counts["left_queued"] == 2 and counts["stopped"] == "mail is off"
    assert {_row(db, a)["status"], _row(db, b)["status"]} == {"queued"}
    assert smtp.sent == []


def test_link_decrypted_into_email_and_removed_after_sending(db, smtp, redirect):
    link = f"https://dcaban.org/verify?token={secrets.token_urlsafe(24)}"
    mid, _ = _queue(db, template="auth.verify_email", subject="Confirm your email",
                    body="Hello,\n\nConfirm here: {link}", link=link)
    assert "link_enc" in _row(db, mid)["payload"] and link not in _row(db, mid)["body"]
    outbox_sender.run_once(db, only_ids=[mid])
    msg = smtp.sent[0]
    assert link in msg.get_body(("plain",)).get_content()
    assert link in msg.get_body(("html",)).get_content()
    row = _row(db, mid)
    assert row["status"] == "sent" and "link_enc" not in row["payload"]


def test_failure_sets_attempts_and_wait_then_failed_at_ten(db, smtp, redirect):
    smtp.fail_with = ConnectionRefusedError("server down")
    mid, _ = _queue(db)
    counts = outbox_sender.run_once(db, only_ids=[mid])
    assert counts["failed"] == 1
    row = _row(db, mid)
    assert row["status"] == "queued" and row["attempts"] == 1 and row["last_error"].startswith("ConnectionRefusedError")
    wait = db.execute(text("SELECT next_attempt_at - now() FROM dcab.outbound_messages WHERE id = :i"),
                      {"i": mid}).scalar_one()
    assert 50 <= wait.total_seconds() <= 70  # 1 minute after the first failure
    assert [outbox_sender.backoff(n).total_seconds() / 60 for n in range(1, 7)] == [1, 5, 15, 60, 240, 720]
    # ninth failure already recorded -> the tenth makes it failed
    db.execute(text("UPDATE dcab.outbound_messages SET attempts = 9, next_attempt_at = now() WHERE id = :i"), {"i": mid})
    outbox_sender.run_once(db, only_ids=[mid])
    row = _row(db, mid)
    assert row["status"] == "failed" and row["attempts"] == 10


def test_opted_out_optional_cancelled_mandatory_sent(db, smtp, redirect, make_user):
    uid, email, _ = make_user()
    email = email.replace("@test.invalid", "@realmail.example.org")
    db.execute(text("INSERT INTO dcab.notification_preferences (user_id, email_optional_enabled) VALUES (:u, false)"),
               {"u": uid})
    optional, _ = _queue(db, email, user_id=uid, mandatory=False)
    mandatory, _ = _queue(db, email, user_id=uid, mandatory=True)
    counts = outbox_sender.run_once(db, only_ids=[optional, mandatory])
    assert counts["cancelled"] == 1 and counts["sent"] == 1
    assert (_row(db, optional)["status"], _row(db, optional)["last_error"]) == ("cancelled", "opted out")
    assert _row(db, mandatory)["status"] == "sent" and len(smtp.sent) == 1


def test_two_claims_get_different_rows(db):
    a, _ = _queue(db)
    b, _ = _queue(db)
    first = outbox_sender.claim(db, limit=1, only_ids=[a, b])
    second = outbox_sender.claim(db, limit=1, only_ids=[a, b])
    assert len(first) == len(second) == 1 and first[0]["id"] != second[0]["id"]
    assert outbox_sender.claim(db, limit=5, only_ids=[a, b]) == []
    assert {_row(db, a)["status"], _row(db, b)["status"]} == {"sending"}
    import inspect
    assert "FOR UPDATE SKIP LOCKED" in inspect.getsource(outbox_sender.claim)  # a second process skips locked rows


def test_stuck_sending_row_is_requeued(db):
    mid, _ = _queue(db)
    db.execute(text("""UPDATE dcab.outbound_messages SET status = 'sending', next_attempt_at = now() - interval '1 minute'
                       WHERE id = :i"""), {"i": mid})
    assert outbox_sender.recover(db) >= 1
    assert _row(db, mid)["status"] == "queued"


def test_logs_have_no_password_and_no_full_link(db, smtp, redirect, caplog):
    import smtplib
    link = f"https://dcaban.org/reset?token={secrets.token_urlsafe(24)}"
    mid, to = _queue(db, template="auth.reset_password", subject="Reset", body="Reset here: {link}", link=link)
    smtp.fail_with = smtplib.SMTPAuthenticationError(535, f"bad login {SMTP_PASSWORD}".encode())
    with caplog.at_level(logging.DEBUG):
        outbox_sender.run_once(db, only_ids=[mid])
    row = _row(db, mid)
    assert SMTP_PASSWORD not in row["last_error"] and link not in row["last_error"]
    assert SMTP_PASSWORD not in caplog.text and link not in caplog.text and to not in caplog.text
    smtp.fail_with = None
    db.execute(text("UPDATE dcab.outbound_messages SET next_attempt_at = now() WHERE id = :i"), {"i": mid})
    with caplog.at_level(logging.DEBUG):
        outbox_sender.run_once(db, only_ids=[mid])
    assert _row(db, mid)["status"] == "sent"
    assert SMTP_PASSWORD not in caplog.text and link not in caplog.text and to not in caplog.text


def test_sample_addresses_cancelled_and_nothing_sent(db, smtp, redirect):
    a, _ = _queue(db, f"sample{secrets.token_hex(3)}@example.test")
    b, _ = _queue(db, f"sample{secrets.token_hex(3)}@test.invalid")
    counts = outbox_sender.run_once(db, only_ids=[a, b])
    assert counts["cancelled"] == 2 and smtp.sent == [] and smtp.connections == 0
    assert {(_row(db, i)["status"], _row(db, i)["last_error"]) for i in (a, b)} == {("cancelled", "sample address")}


def test_sms_log_mode_marks_sent_and_logs_masked_number(db, monkeypatch, caplog):
    monkeypatch.setenv("SMS_MODE", "log")
    mid, _ = _queue(db, "+8801712345678", channel="sms", template="payment.receipt",
                    body="DCAB: payment received", payload={"receipt_no": "RCPT-TEST-SECRETTEXT"})
    with caplog.at_level(logging.INFO):
        counts = outbox_sender.run_once(db, only_ids=[mid])
    assert counts["sent"] == 1 and _row(db, mid)["status"] == "sent"
    assert "+8801*****678" in caplog.text and "payment.receipt" in caplog.text
    assert "+8801712345678" not in caplog.text and "RCPT-TEST-SECRETTEXT" not in caplog.text


def test_missing_template_fails_at_once(db, smtp, redirect, monkeypatch):
    monkeypatch.setattr(outbox_sender, "EMAIL_TEMPLATES_ALLOWED", outbox_sender.EMAIL_TEMPLATES_ALLOWED + ("no.such_template",))
    mid, _ = _queue(db, template="no.such_template")
    outbox_sender.run_once(db, only_ids=[mid])
    row = _row(db, mid)
    assert row["status"] == "failed" and row["last_error"] == "template missing: no.such_template"


def test_automatic_member_emails_cancelled_staff_and_requested_emails_sent(db, smtp, redirect):
    auto = [_queue(db, template=t)[0] for t in ("payment.receipt", "application.approved", "event.updated")]
    kept = [_queue(db, template=t)[0] for t in ("broadcast.general", "contact.reply")]
    counts = outbox_sender.run_once(db, only_ids=auto + kept)
    assert counts["cancelled"] == 3 and counts["sent"] == 2 and len(smtp.sent) == 2
    assert {(_row(db, i)["status"], _row(db, i)["last_error"]) for i in auto} == {("cancelled", outbox_sender.AUTO_EMAIL_OFF)}
    assert {_row(db, i)["status"] for i in kept} == {"sent"}
