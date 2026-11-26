"""queue_email (specs/backend/02_auth.md): put an email in dcab.outbound_messages.

A one-time link is never stored readable: the body holds the placeholder {link} and the link
itself is Fernet-encrypted in payload.link_enc. The mailer fills it in, in memory, at sending.
"""
import json

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.security import encrypt_link


def queue_email(db: Session, *, user_id, to: str, template: str, subject: str, body: str,
                link: str | None = None, mandatory: bool = False, notification_id=None,
                extra_payload: dict | None = None) -> None:
    if link is not None and "{link}" not in body:
        raise ValueError("a body with a link must contain the {link} placeholder")
    payload = {"link_enc": encrypt_link(link)} if link is not None else {}
    if extra_payload:  # plain, non-secret values only (for example a dedupe_key)
        payload.update({k: v for k, v in extra_payload.items() if k != "link_enc"})
    db.execute(text("""INSERT INTO dcab.outbound_messages (channel, to_address, user_id, notification_id, template,
                                                            subject, body, payload, is_mandatory)
                       VALUES ('email', :to, :uid, :nid, :tpl, :subject, :body, CAST(:payload AS jsonb),
                               :mandatory)"""),
               {"to": to, "uid": user_id, "nid": notification_id, "tpl": template, "subject": subject, "body": body,
                "payload": json.dumps(payload), "mandatory": mandatory})
