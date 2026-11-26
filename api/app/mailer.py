"""Email sending (specs/api/03_settings_mail.md).

Uses the mail account the admin saved on the Settings page. Queued messages in
dcab.outbound_messages are sent by send_queued(), called right after a request queues one
(background task) and every few minutes by jobs/send_mail.py (cron), which also retries.
"""
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from sqlalchemy import text
from sqlalchemy.orm import Session

from .settings_admin import get_settings

MAX_ATTEMPTS = 5


class MailNotConfigured(Exception):
    pass


def _config(db: Session) -> dict:
    s = get_settings(db, "mail.")
    missing = [k for k in ("mail.smtp_host", "mail.smtp_port", "mail.from_address") if not s.get(k)]
    if missing:
        raise MailNotConfigured("mail is not set up yet: fill in " + ", ".join(missing) + " on the Settings page")
    return s


def _send(s: dict, to: str, subject: str, body: str) -> str:
    msg = EmailMessage()
    msg["From"] = formataddr((s.get("mail.from_name") or "DCAB", s["mail.from_address"]))
    msg["To"] = to
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid(domain=s["mail.from_address"].split("@")[1])
    msg.set_content(body)
    host, port = s["mail.smtp_host"], int(s["mail.smtp_port"])
    security = s.get("mail.smtp_security") or ("ssl" if port == 465 else "starttls")
    ctx = ssl.create_default_context()
    if security == "ssl":
        server = smtplib.SMTP_SSL(host, port, context=ctx, timeout=20)
    else:
        server = smtplib.SMTP(host, port, timeout=20)
        if security == "starttls":
            server.starttls(context=ctx)
    try:
        if s.get("mail.smtp_username"):
            server.login(s["mail.smtp_username"], s.get("mail.smtp_password") or "")
        server.send_message(msg)
    finally:
        try:
            server.quit()
        except Exception:
            pass
    return msg["Message-ID"]


def send_now(db: Session, to: str, subject: str, body: str) -> str:
    return _send(_config(db), to, subject, body)


def send_queued(db: Session, limit: int = 50) -> dict:
    """Send due queued emails. Returns counts. Safe to run in parallel (rows are locked)."""
    try:
        s = _config(db)
    except MailNotConfigured:
        return {"sent": 0, "failed": 0, "skipped": "mail not configured"}
    rows = db.execute(text("""SELECT id, to_address, subject, body, attempts FROM dcab.outbound_messages
                              WHERE channel = 'email' AND status = 'queued' AND next_attempt_at <= now()
                              ORDER BY next_attempt_at LIMIT :n FOR UPDATE SKIP LOCKED"""), {"n": limit}).mappings().all()
    sent = failed = 0
    for r in rows:
        try:
            mid = _send(s, r["to_address"], r["subject"], r["body"])
            db.execute(text("""UPDATE dcab.outbound_messages SET status = 'sent', sent_at = now(),
                               attempts = attempts + 1, provider_message_id = :mid, last_error = NULL WHERE id = :id"""),
                       {"mid": mid[:120], "id": r["id"]})
            sent += 1
        except Exception as e:
            attempts = r["attempts"] + 1
            give_up = attempts >= MAX_ATTEMPTS
            db.execute(text("""UPDATE dcab.outbound_messages SET attempts = :a, last_error = :err,
                               status = :st, next_attempt_at = :next WHERE id = :id"""),
                       {"a": attempts, "err": str(e)[:1000] or "send failed", "st": "failed" if give_up else "queued",
                        "next": datetime.now(timezone.utc) + timedelta(minutes=5 * 2 ** attempts), "id": r["id"]})
            failed += 1
    db.commit()
    return {"sent": sent, "failed": failed}


def send_queued_background() -> None:
    """Run after a response (FastAPI BackgroundTasks) with its own database session."""
    from .db import SessionLocal
    with SessionLocal() as db:
        try:
            send_queued(db, limit=10)
        except Exception:
            db.rollback()  # the cron job retries
