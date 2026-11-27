"""Member notifications and preferences (specs/backend/09_notifications_messages.md contract 3).
Every query uses the caller's own user id; another person's notification is 404."""
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..core.pagination import decode_cursor, encode_cursor
from .audit import write_audit

COLUMNS = "id, kind, title, body, link_url, read_at, created_at"


def list_mine(db: Session, *, user_id, unread_only: bool, cursor: str | None, limit: int):
    params = {"u": user_id, "l": limit + 1}
    where = "user_id = :u"
    if unread_only:
        where += " AND read_at IS NULL"
    if cursor:
        t, cid = decode_cursor(cursor)
        where += " AND (created_at < :ct OR (created_at = :ct AND id < :cid))"
        params.update(ct=t, cid=str(cid))
    rows = db.execute(text(f"SELECT {COLUMNS} FROM dcab.notifications WHERE {where} "
                           "ORDER BY created_at DESC, id DESC LIMIT :l"), params).mappings().all()
    items = [dict(r) for r in rows[:limit]]
    nxt = encode_cursor(rows[limit - 1]["created_at"], rows[limit - 1]["id"]) if len(rows) > limit else None
    return items, nxt


def unread_count(db: Session, user_id) -> int:
    return db.execute(text("SELECT count(*) FROM dcab.notifications WHERE user_id = :u AND read_at IS NULL"),
                      {"u": user_id}).scalar_one()


def mark_read(db: Session, *, user_id, notification_id) -> None:
    hit = db.execute(text("""UPDATE dcab.notifications SET read_at = COALESCE(read_at, now())
                             WHERE id = :i AND user_id = :u RETURNING id"""),
                     {"i": str(notification_id), "u": user_id}).first()
    if hit is None:
        raise AppError("not_found", "No such notification.", 404)
    db.commit()


def mark_all_read(db: Session, *, user_id) -> int:
    n = db.execute(text("UPDATE dcab.notifications SET read_at = now() WHERE user_id = :u AND read_at IS NULL"),
                   {"u": user_id}).rowcount
    db.commit()
    return n


def preferences(db: Session, user_id) -> dict:
    row = db.execute(text("""SELECT email_optional_enabled, sms_optional_enabled FROM dcab.notification_preferences
                             WHERE user_id = :u"""), {"u": user_id}).mappings().first()
    return dict(row) if row else {"email_optional_enabled": True, "sms_optional_enabled": True}


def set_preferences(db: Session, *, user, email_enabled: bool, sms_enabled: bool, ip) -> dict:
    before = preferences(db, user.id)
    db.execute(text("""INSERT INTO dcab.notification_preferences (user_id, email_optional_enabled, sms_optional_enabled)
                       VALUES (:u, :e, :s)
                       ON CONFLICT (user_id) DO UPDATE SET email_optional_enabled = EXCLUDED.email_optional_enabled,
                                                           sms_optional_enabled = EXCLUDED.sms_optional_enabled"""),
               {"u": user.id, "e": email_enabled, "s": sms_enabled})
    after = {"email_optional_enabled": email_enabled, "sms_optional_enabled": sms_enabled}
    write_audit(db, "member.preferences_changed", "Notification preferences changed", user.id, user.role, ip,
                details={"before": before, "after": after})
    db.commit()
    return after
