"""Admin announcements (specs/backend/09_notifications_messages.md contract 4). The admin sends to
exactly the number they previewed (confirm_count), at most once per 10 minutes."""
import json
import re

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.errors import AppError

DIVISIONS = ("dhaka", "chattogram", "rajshahi", "khulna", "barishal", "sylhet", "rangpur", "mymensingh")


def audience_where(audience: str) -> tuple[str, dict]:
    if audience == "all_members":
        return "m.status <> 'terminated'", {}
    if audience == "active_members":
        return "m.status = 'active'", {}
    m = re.fullmatch(r"category:([a-z][a-z_]{1,39})", audience)
    if m:
        return "m.status = 'active' AND c.code = :code", {"code": m.group(1)}
    m = re.fullmatch(r"division:([a-z]+)", audience)
    if m and m.group(1) in DIVISIONS:
        return "m.status = 'active' AND m.division = :division", {"division": m.group(1)}
    raise AppError("validation_error", "Choose a valid audience.", 422,
                   {"fields": [{"field": "audience", "message": "all_members, active_members, category:<code> "
                                                                "or division:<name>"}]})


AUDIENCE_FROM = """FROM dcab.members m JOIN dcab.membership_categories c ON c.id = m.category_id
                   JOIN dcab.users u ON u.id = m.user_id"""


def count(db: Session, audience: str) -> int:
    where, p = audience_where(audience)
    return db.execute(text(f"SELECT count(DISTINCT m.user_id) {AUDIENCE_FROM} WHERE {where}"), p).scalar_one()


def send(db: Session, *, actor, audience: str, title: str, body: str | None, link_url: str | None,
         also_email: bool, confirm_count: int, ip) -> dict:
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext('dcab.broadcast'))"))
    recent = db.execute(text("""SELECT 1 FROM dcab.audit_logs WHERE action = 'notification.broadcast'
                                AND occurred_at > now() - interval '10 minutes' LIMIT 1""")).first()
    if recent:
        raise AppError("too_soon", "Only one announcement can be sent every 10 minutes.", 409)
    n = count(db, audience)
    if n != confirm_count:
        raise AppError("count_changed", f"The audience now has {n} people, not {confirm_count}. Preview again.", 409,
                       {"count": n})
    audit_id = db.execute(text("""INSERT INTO dcab.audit_logs (actor_user_id, actor_role, action, entity_type, summary,
                                                               details, ip)
                                  VALUES (:u, :r, 'notification.broadcast', 'notification', :s, CAST(:d AS jsonb),
                                          CAST(:ip AS inet)) RETURNING id"""),
                          {"u": actor.id, "r": actor.role, "s": f"Announcement to {n}: {title}"[:500],
                           "d": json.dumps({"audience": audience, "title": title, "count": n,
                                            "also_email": also_email}), "ip": ip}).scalar_one()
    where, p = audience_where(audience)
    params = {**p, "t": title[:200], "b": (body or None) and body[:2000], "l": link_url}
    if also_email:
        db.execute(text(f"""
            WITH people AS (SELECT DISTINCT m.user_id, u.email, u.full_name {AUDIENCE_FROM} WHERE {where}),
                 n AS (INSERT INTO dcab.notifications (user_id, kind, title, body, link_url)
                       SELECT user_id, 'general', :t, :b, :l FROM people RETURNING id, user_id)
            INSERT INTO dcab.outbound_messages (channel, to_address, user_id, notification_id, template, subject, body,
                                                payload, is_mandatory)
            SELECT 'email', p.email, n.user_id, n.id, 'broadcast.general', :t,
                   'Hello ' || p.full_name || ',' || chr(10) || chr(10) || COALESCE(:b, :t),
                   jsonb_build_object('dedupe_key', 'broadcast:' || CAST(:aid AS text) || ':' || n.user_id::text),
                   false
            FROM n JOIN people p ON p.user_id = n.user_id"""), {**params, "aid": str(audit_id)})
    else:
        db.execute(text(f"""INSERT INTO dcab.notifications (user_id, kind, title, body, link_url)
                            SELECT DISTINCT m.user_id, 'general', :t, :b, :l {AUDIENCE_FROM} WHERE {where}"""), params)
    db.commit()
    return {"count": n, "broadcast_id": audit_id}
