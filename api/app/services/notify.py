"""notify (specs/backend/04_applications.md): a portal notification and a queued email in one call.
The caller commits, so both are part of the change that caused them."""
from sqlalchemy import text
from sqlalchemy.orm import Session

from .outbox import queue_email


def notify(db: Session, *, user_id, kind: str, title: str, body: str, template: str,
           link_url: str | None = "/member", extra_payload: dict | None = None,
           mandatory: bool = False) -> None:
    nid = db.execute(text("""INSERT INTO dcab.notifications (user_id, kind, title, body, link_url)
                             VALUES (:u, :k, :t, :b, :l) RETURNING id"""),
                     {"u": user_id, "k": kind, "t": title[:200], "b": body[:2000], "l": link_url}).scalar_one()
    user = db.execute(text("SELECT email, full_name FROM dcab.users WHERE id = :u"), {"u": user_id}).mappings().one()
    queue_email(db, user_id=user_id, to=user["email"], template=template, subject=title[:200],
                body=f"Hello {user['full_name']},\n\n{body}\n\nDCAB - Data Center Association of Bangladesh",
                notification_id=nid, extra_payload=extra_payload, mandatory=mandatory)
