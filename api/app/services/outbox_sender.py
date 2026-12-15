"""Outbox sender (specs/backend/09_notifications_messages.md contract 1): claim, render, send, retry.

Each outbound message is sent at most once: a claimed row is 'sending' with a 10-minute lease
(next_attempt_at); only queued rows are claimed; a row past its lease is put back to queued (crash
recovery - a mail may then arrive twice, which the spec accepts). One-time links are decrypted only in
memory and removed from the payload once sent. Staging can never reach a real person: MAIL_MODE is off
by default, live is refused outside production, redirect sends only to MAIL_REDIRECT_TO, and the
sample/test domains are cancelled in every mode.
"""
import json
import logging
from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core import config
from ..core.security import decrypt_link
from ..integrations import mailer, sms
from .templates import TemplateMissing, render_email, render_sms

log = logging.getLogger("dcab.outbox")
SAMPLE_DOMAINS = ("@example.test", "@test.invalid", "@guest.invalid")  # BE-25: chat guests have no real email
BACKOFF_MINUTES = (1, 5, 15, 60, 240)
MAX_ATTEMPTS = 10
LEASE_MINUTES = 10
# Owner decision (2026-12-02): no automatic emails to members. Email goes out only when a person asks for it
# (verify email, reset password) or when staff send it (bulk email by admin/super admin, staff invite by a
# super admin, a contact reply). Every other queued email is cancelled; the portal notification still shows.
EMAIL_TEMPLATES_ALLOWED = ("broadcast.general", "auth.verify_email", "auth.reset_password", "auth.staff_invite",
                           "contact.reply")
AUTO_EMAIL_OFF = "automatic email turned off"


def mask_email(address: str) -> str:
    local, _, domain = (address or "").partition("@")
    name, _, tld = domain.rpartition(".")
    return f"{local[:1]}***@{name[:1]}***.{tld}" if domain else "***"


def backoff(attempts: int) -> timedelta:
    return timedelta(minutes=BACKOFF_MINUTES[attempts - 1]) if attempts <= len(BACKOFF_MINUTES) else timedelta(hours=12)


def recover(db: Session) -> int:
    n = db.execute(text("""UPDATE dcab.outbound_messages SET status = 'queued', next_attempt_at = now()
                           WHERE status = 'sending' AND next_attempt_at < now() RETURNING id""")).rowcount
    db.commit()
    if n:
        log.warning(f"re-queued {n} messages stuck in sending (a crash during sending; they may arrive twice)")
    return n


def claim(db: Session, limit: int = 50, channel: str | None = None, only_ids: list | None = None) -> list[dict]:
    """only_ids: tests limit a round to the rows they made (staging holds many sample rows)."""
    rows = db.execute(text("""SELECT id FROM dcab.outbound_messages
                              WHERE status = 'queued' AND next_attempt_at <= now()
                                AND (CAST(:ch AS text) IS NULL OR channel = :ch)
                                AND (CAST(:only AS uuid[]) IS NULL OR id = ANY(CAST(:only AS uuid[])))
                              ORDER BY next_attempt_at, id LIMIT :n FOR UPDATE SKIP LOCKED"""),
                      {"n": limit, "ch": channel,
                       "only": [str(i) for i in only_ids] if only_ids is not None else None}).scalars().all()
    claimed = []
    if rows:
        claimed = db.execute(text(f"""UPDATE dcab.outbound_messages
                                      SET status = 'sending', next_attempt_at = now() + interval '{LEASE_MINUTES} minutes'
                                      WHERE id = ANY(CAST(:ids AS uuid[]))
                                      RETURNING id, channel, to_address, user_id, template, subject, body, payload,
                                                is_mandatory, attempts"""),
                             {"ids": [str(i) for i in rows]}).mappings().all()
    db.commit()
    return [dict(r) for r in claimed]


def _set(db: Session, row_id, sql: str, params: dict | None = None) -> None:
    db.execute(text(f"UPDATE dcab.outbound_messages SET {sql} WHERE id = :id"), {**(params or {}), "id": row_id})
    db.commit()


def _cancel(db, row, reason):
    _set(db, row["id"], "status = 'cancelled', last_error = :e", {"e": reason})


def _requeue(db, row):
    _set(db, row["id"], "status = 'queued', next_attempt_at = now()")


def _sent(db, row, provider_id: str):
    payload = {k: v for k, v in (row["payload"] or {}).items() if k != "link_enc"}
    _set(db, row["id"], """status = 'sent', sent_at = now(), attempts = attempts + 1, provider_message_id = :p,
                           last_error = NULL, payload = CAST(:pl AS jsonb)""",
         {"p": (provider_id or "")[:120] or None, "pl": json.dumps(payload)})


def _failed(db, row, error: str, final: bool = False):
    attempts = row["attempts"] + 1
    if final or attempts >= MAX_ATTEMPTS:
        _set(db, row["id"], "status = 'failed', attempts = :a, last_error = :e",
             {"a": min(attempts, 20), "e": error[:1000]})
    else:
        _set(db, row["id"], "status = 'queued', attempts = :a, last_error = :e, next_attempt_at = now() + :w",
             {"a": attempts, "e": error[:1000], "w": backoff(attempts)})


def _opted_out(db: Session, row) -> bool:
    if row["is_mandatory"] or not row["user_id"]:
        return False
    col = "email_optional_enabled" if row["channel"] == "email" else "sms_optional_enabled"
    pref = db.execute(text(f"SELECT {col} FROM dcab.notification_preferences WHERE user_id = :u"),
                      {"u": row["user_id"]}).scalar_one_or_none()
    return pref is False


def _variables(row) -> dict:
    v = {"subject": row["subject"] or "", "body": row["body"]}
    payload = row["payload"] or {}
    for k, val in payload.items():
        if k not in ("link_enc", "dedupe_key"):
            v.setdefault(k, val)
    if payload.get("link_enc"):
        v["link"] = decrypt_link(payload["link_enc"])  # in memory only
    return v


def run_once(db: Session, limit: int = 50, only_ids: list | None = None) -> dict:
    """One claim-and-send round. Returns counts {sent, failed, cancelled, left_queued, stopped}."""
    counts = {"sent": 0, "failed": 0, "cancelled": 0, "left_queued": 0, "stopped": None}
    recover(db)
    rows = claim(db, limit, only_ids=only_ids)
    mode = config.mail_mode()
    smtp = None
    acct = None
    try:
        for i, row in enumerate(rows):
            if counts["stopped"]:
                _requeue(db, row)
                counts["left_queued"] += 1
                continue
            addr = row["to_address"]
            if row["channel"] == "email" and addr.lower().endswith(SAMPLE_DOMAINS):
                _cancel(db, row, "sample address")
                counts["cancelled"] += 1
                continue
            if _opted_out(db, row):
                _cancel(db, row, "opted out")
                counts["cancelled"] += 1
                continue
            if row["channel"] == "email" and (row["template"] or "broadcast.general") not in EMAIL_TEMPLATES_ALLOWED:
                _cancel(db, row, AUTO_EMAIL_OFF)
                counts["cancelled"] += 1
                continue
            try:
                variables = _variables(row)
                if row["channel"] == "email":
                    subject, body_text, body_html = render_email(row["template"] or "broadcast.general", variables)
                else:
                    body_text = render_sms(row["template"], variables)
            except (TemplateMissing, Exception) as e:
                _failed(db, row, str(e) if isinstance(e, TemplateMissing) else mailer.safe_error(e), final=True)
                counts["failed"] += 1
                continue
            if row["channel"] == "sms":
                sender = sms.sender(config.sms_mode())
                if sender is None:
                    _requeue(db, row)
                    counts["left_queued"] += 1
                    continue
                try:
                    pid = sender.send(to=addr, text=body_text, template_key=row["template"])
                    _sent(db, row, pid)
                    counts["sent"] += 1
                except Exception as e:
                    _failed(db, row, mailer.safe_error(e))
                    counts["failed"] += 1
                continue
            if mode == "off":
                log.info("mail is off")
                counts["stopped"] = "mail is off"
                _requeue(db, row)
                counts["left_queued"] += 1
                continue
            try:
                if smtp is None:
                    acct = mailer.account(db)
                    smtp = mailer.SmtpBatch(acct).__enter__()
                if mode == "redirect":
                    to = config.mail_redirect_to()
                    subject = f"[STAGING to {mask_email(addr)}] {subject}"[:250]
                else:
                    to = addr
                pid = smtp.send(to=to, subject=subject, text=body_text, html=body_html)
                _sent(db, row, pid)
                counts["sent"] += 1
                log.info(f"email {row['template']} to {mask_email(addr)} sent")
            except mailer.MailNotConfigured:
                log.info("mail not configured")
                counts["stopped"] = "mail not configured"
                _requeue(db, row)
                counts["left_queued"] += 1
            except Exception as e:
                _failed(db, row, mailer.safe_error(e))
                counts["failed"] += 1
                log.warning(f"email to {mask_email(addr)} failed: {type(e).__name__}")
                if smtp is not None:
                    smtp.__exit__(None, None, None)
                    smtp = None
    finally:
        if smtp is not None:
            smtp.__exit__(None, None, None)
    return counts
