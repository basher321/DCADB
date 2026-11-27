"""Email entry points kept from BE-03 (specs/api/03_settings_mail.md), now built on the BE-09 sender.

- send_now: the Settings page "send test email" to the signing-in admin's own address (direct).
- send_queued / send_queued_background: run the BE-09 outbox sender (app/services/outbox_sender.py),
  so every queued email obeys MAIL_MODE (off by default; redirect on staging; live only in
  production). Called after requests that queue mail and by the cron job jobs/send_mail.py.
"""
from sqlalchemy.orm import Session

from .integrations.mailer import MailNotConfigured, SmtpBatch, account

__all__ = ["MailNotConfigured", "send_now", "send_queued", "send_queued_background"]


def send_now(db: Session, to: str, subject: str, body: str) -> str:
    with SmtpBatch(account(db)) as smtp:
        return smtp.send(to=to, subject=subject, text=body, html=None)


def send_queued(db: Session, limit: int = 50) -> dict:
    """Send due queued messages through the BE-09 sender. Returns its counts."""
    from .services import outbox_sender
    try:
        account(db)
    except MailNotConfigured:
        return {"sent": 0, "failed": 0, "skipped": "mail not configured"}
    return outbox_sender.run_once(db, limit)


def send_queued_background() -> None:
    """Run after a response (FastAPI BackgroundTasks) with its own database session."""
    from .db import SessionLocal
    with SessionLocal() as db:
        try:
            send_queued(db, limit=10)
        except Exception:
            db.rollback()  # the cron job retries
