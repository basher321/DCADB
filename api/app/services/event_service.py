"""Events: public lists from event_public_v, admin management (specs/backend/07_events_training.md).
The online meeting link is never read from a public view (event_public_v has no online_url)."""
import hashlib
import re
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from ..core import storage
from ..core.errors import AppError
from ..core.money import format_taka
from ..core.pagination import like_contains, offset
from .audit import write_audit
from .notify import notify

EVENT_FIELDS = ("slug", "title", "summary", "description", "kind", "audience", "mode", "venue_name",
                "venue_address", "city", "division", "online_url", "starts_at", "ends_at", "registration_opens_at",
                "registration_closes_at", "capacity", "fee_member_poisha", "fee_public_poisha", "is_featured")
NOTIFY_ON_CHANGE = ("starts_at", "ends_at", "venue_name", "venue_address", "online_url")


# --- database error helpers (trigger messages -> answers) -----------------------------------------------------------

def db_message(e: DBAPIError) -> str:
    diag = getattr(getattr(e, "orig", None), "diag", None)
    return (getattr(diag, "message_primary", None) or str(getattr(e, "orig", e))).strip()


def db_state(e: DBAPIError) -> str:
    return getattr(getattr(e, "orig", None), "sqlstate", None) or ""


def check_failed(e: DBAPIError) -> AppError:
    """A CHECK constraint of the table refused the values."""
    diag = getattr(getattr(e, "orig", None), "diag", None)
    name = getattr(diag, "constraint_name", None) or "a rule"
    return AppError("validation_error", f"These values break {name}.", 422, {"constraint": name})


# --- shaping ----------------------------------------------------------------------------------------------------------

def cover_url(kind: str, row_id, key: str | None, base: str) -> str | None:
    if not key:
        return None
    v = hashlib.sha256(key.encode()).hexdigest()[:16]
    return f"{base.rstrip('/')}/v1/files/{kind}/{row_id}?v={v}"


def registration_state(e, now: datetime | None = None) -> tuple[bool, str | None]:
    now = now or datetime.now(timezone.utc)
    if e["status"] != "published":
        return False, "Registration is closed."
    if e["ends_at"] <= now:
        return False, "This event has ended."
    if e["registration_opens_at"] and now < e["registration_opens_at"]:
        return False, "Registration has not opened yet."
    if e["registration_closes_at"] and now > e["registration_closes_at"]:
        return False, "Registration has closed."
    if e["seats_left"] == 0:
        return True, "The event is full; you can join the waitlist."
    return True, None


def fee_text(member: int, public: int | None) -> str:
    if member == 0 and (public in (None, 0)):
        return "Free"
    if public is None:
        return f"Members {format_taka(member)}"
    return f"Members {format_taka(member)} / Others {format_taka(public)}"


def event_out(e, base: str, detail: bool = False) -> dict:
    ok, reason = registration_state(e)
    out = {k: e[k] for k in ("id", "slug", "title", "summary", "kind", "audience", "mode", "city", "venue_name",
                             "starts_at", "ends_at", "fee_member_poisha", "fee_public_poisha", "seats_left",
                             "is_featured", "status")}
    out.update(fee_display=fee_text(e["fee_member_poisha"], e["fee_public_poisha"]),
               cover_url=cover_url("event-covers", e["id"], e["cover_storage_key"], base),
               registration_open=ok, registration_reason=reason)
    if detail:
        out.update({k: e[k] for k in ("description", "venue_address", "division", "capacity")})
    return out


# --- public -----------------------------------------------------------------------------------------------------------

def public_list(db: Session, *, when: str, kind: str | None, page: int, limit: int):
    cond = "v.ends_at >= now()" if when == "upcoming" else "v.ends_at < now()"
    order = "v.starts_at, v.id" if when == "upcoming" else "v.starts_at DESC, v.id"
    params = {"kind": kind}
    where = f"WHERE {cond} AND v.status IN ('published', 'completed') AND (CAST(:kind AS text) IS NULL OR v.kind = :kind)"
    total = db.execute(text(f"SELECT count(*) FROM dcab.event_public_v v {where}"), params).scalar_one()
    rows = db.execute(text(f"SELECT v.* FROM dcab.event_public_v v {where} ORDER BY {order} LIMIT :l OFFSET :o"),
                      {**params, "l": limit, "o": offset(page, limit)}).mappings().all()
    return rows, total


def featured(db: Session):
    return db.execute(text("""SELECT v.* FROM dcab.event_public_v v
                              WHERE v.status = 'published' AND v.ends_at >= now()
                              ORDER BY v.is_featured DESC, v.starts_at, v.id LIMIT 3""")).mappings().all()


def public_by_slug(db: Session, slug: str):
    row = db.execute(text("SELECT v.* FROM dcab.event_public_v v WHERE v.slug = :s"), {"s": slug}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such event.", 404)
    return row


def public_cover_key(db: Session, event_id) -> str | None:
    return db.execute(text("SELECT cover_storage_key FROM dcab.event_public_v WHERE id = :i"),
                      {"i": str(event_id)}).scalar_one_or_none()


# --- admin ------------------------------------------------------------------------------------------------------------

ADMIN_SELECT = """SELECT e.*, (SELECT count(*) FROM dcab.event_registrations r WHERE r.event_id = e.id
                                AND r.status IN ('confirmed', 'pending_payment')) AS registrations,
                         CASE WHEN e.capacity IS NULL THEN NULL ELSE greatest(0, e.capacity -
                              (SELECT count(*) FROM dcab.event_registrations r WHERE r.event_id = e.id
                               AND r.status IN ('confirmed', 'pending_payment')))::integer END AS seats_left
                  FROM dcab.events e"""


def admin_out(e, base: str) -> dict:
    out = event_out(e, base, detail=True)
    out.update({k: e[k] for k in ("online_url", "registration_opens_at", "registration_closes_at", "cancel_reason",
                                  "registrations")})
    return out


def get_admin(db: Session, event_id, lock: bool = False):
    row = db.execute(text(f"{ADMIN_SELECT} WHERE e.id = :i"), {"i": str(event_id)}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such event.", 404)
    if lock:
        db.execute(text("SELECT 1 FROM dcab.events WHERE id = :i FOR UPDATE"), {"i": str(event_id)})
    return row


def slugify(db: Session, title: str, table: str = "events") -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:70] or "item"
    base = base if len(base) >= 3 else f"{base}-item"
    slug, n = base, 1
    while db.execute(text(f"SELECT 1 FROM dcab.{table} WHERE slug = :s"), {"s": slug}).first():
        n += 1
        slug = f"{base}-{n}"
    return slug


def _write(db: Session, sql: str, params: dict):
    try:
        with db.begin_nested():
            return db.execute(text(sql), params)
    except DBAPIError as e:
        if db_state(e) == "23514":
            raise check_failed(e) from None
        if db_state(e) == "23505":
            raise AppError("slug_taken", "Another item already uses this address (slug).", 409) from None
        raise


def create(db: Session, *, actor, fields: dict, ip):
    fields = {k: v for k, v in fields.items() if v is not None}
    fields["slug"] = fields.get("slug") or slugify(db, fields["title"])
    cols = list(fields)
    eid = _write(db, f"""INSERT INTO dcab.events ({', '.join(cols)}, created_by, updated_by)
                         VALUES ({', '.join(':' + c for c in cols)}, :me, :me) RETURNING id""",
                 {**fields, "me": actor.id}).scalar_one()
    write_audit(db, "event.created", f"Event {fields['title']} created", actor.id, actor.role, ip,
                entity_type="event", entity_id=eid)
    db.commit()
    return eid


def update(db: Session, *, actor, event_id, fields: dict, ip):
    e = get_admin(db, event_id, lock=True)
    changed = {k: v for k, v in fields.items() if k in EVENT_FIELDS and e[k] != v}
    if not changed:
        return
    sets = ", ".join(f"{k} = :{k}" for k in changed)
    _write(db, f"UPDATE dcab.events SET {sets}, updated_by = :me WHERE id = :id", {**changed, "me": actor.id,
                                                                                   "id": e["id"]})
    write_audit(db, "event.updated", f"Event {e['title']} updated", actor.id, actor.role, ip,
                details={"fields": sorted(changed)}, entity_type="event", entity_id=e["id"])
    if e["status"] == "published" and set(changed) & set(NOTIFY_ON_CHANGE):
        for uid in _confirmed_users(db, e["id"]):
            notify(db, user_id=uid, kind="event", template="event.updated", link_url="/member",
                   title=f"Update: {e['title']}",
                   body="The date, place or online details of an event you registered for have changed. "
                        "Please check the details in your member portal.")
    db.commit()


def _confirmed_users(db: Session, event_id):
    return db.execute(text("""SELECT DISTINCT user_id FROM dcab.event_registrations
                              WHERE event_id = :e AND status = 'confirmed' AND user_id IS NOT NULL"""),
                      {"e": event_id}).scalars().all()


def set_status(db: Session, *, actor, event_id, action: str, ip):
    e = get_admin(db, event_id, lock=True)
    if action == "publish" and e["status"] == "draft":
        db.execute(text("UPDATE dcab.events SET status = 'published', published_at = now(), updated_by = :me "
                        "WHERE id = :id"), {"me": actor.id, "id": e["id"]})
    elif action == "complete" and e["status"] == "published":
        db.execute(text("UPDATE dcab.events SET status = 'completed', updated_by = :me WHERE id = :id"),
                   {"me": actor.id, "id": e["id"]})
    else:
        raise AppError("invalid_status", f"This event is {e['status']}.", 409, {"status": e["status"]})
    done = {"publish": "published", "complete": "completed"}[action]
    write_audit(db, f"event.{done}", f"Event {e['title']} {done}", actor.id, actor.role, ip,
                entity_type="event", entity_id=e["id"])
    db.commit()


def cancel(db: Session, *, actor, event_id, reason: str, ip):
    from .payment_service import notify_finance
    e = get_admin(db, event_id, lock=True)
    if e["status"] not in ("draft", "published"):
        raise AppError("invalid_status", f"This event is {e['status']}.", 409, {"status": e["status"]})
    db.execute(text("""UPDATE dcab.events SET status = 'cancelled', cancelled_at = now(), cancel_reason = :r,
                       published_at = COALESCE(published_at, now()), updated_by = :me WHERE id = :id"""),
               {"r": reason, "me": actor.id, "id": e["id"]})
    db.execute(text("""UPDATE dcab.invoices SET status = 'cancelled', cancelled_at = now(),
                       cancel_reason = 'event cancelled'
                       WHERE status = 'open' AND event_registration_id IN
                             (SELECT id FROM dcab.event_registrations WHERE event_id = :e)"""), {"e": e["id"]})
    regs = db.execute(text("""SELECT r.id, r.user_id, r.guest_email, r.guest_name, r.ticket_code, r.status, r.fee_poisha,
                                     EXISTS (SELECT 1 FROM dcab.invoices i WHERE i.event_registration_id = r.id
                                             AND i.status = 'paid') AS paid
                              FROM dcab.event_registrations r WHERE r.event_id = :e AND r.status <> 'cancelled'"""),
                      {"e": e["id"]}).mappings().all()
    body = f"We are sorry: {e['title']} on {e['starts_at']:%d %B %Y} is cancelled. Reason: {reason}"
    for r in regs:
        if r["user_id"]:
            notify(db, user_id=r["user_id"], kind="event", template="event.cancelled", title=f"Cancelled: {e['title']}",
                   body=body + (" Your payment will be refunded." if r["paid"] else ""))
        else:
            from .outbox import queue_email
            queue_email(db, user_id=None, to=r["guest_email"], template="event.cancelled",
                        subject=f"Cancelled: {e['title']}", body=f"Hello {r['guest_name']},\n\n{body}", mandatory=True)
    paid = [r for r in regs if r["paid"]]
    if paid:
        notify_finance(db, f"Refunds needed: {e['title']} cancelled",
                       "Paid registrations to refund: " + ", ".join(f"{r['ticket_code']} ({format_taka(r['fee_poisha'])})"
                                                                     for r in paid)[:1800])
    write_audit(db, "event.cancelled", f"Event {e['title']} cancelled", actor.id, actor.role, ip,
                details={"reason": reason, "registrations": len(regs), "paid": len(paid)},
                entity_type="event", entity_id=e["id"])
    db.commit()
    return len(regs), len(paid)


def admin_list(db: Session, *, status, when, q, page, limit):
    params = {"status": status, "like": like_contains(q) if q else None}
    cond = {"upcoming": "AND e.ends_at >= now()", "past": "AND e.ends_at < now()"}.get(when or "", "")
    where = f"""WHERE (CAST(:status AS text) IS NULL OR e.status = :status) {cond}
                  AND (CAST(:like AS text) IS NULL OR e.title ILIKE :like ESCAPE '\\' OR e.slug ILIKE :like ESCAPE '\\')"""
    total = db.execute(text(f"SELECT count(*) FROM dcab.events e {where}"), params).scalar_one()
    rows = db.execute(text(f"{ADMIN_SELECT} {where} ORDER BY e.starts_at DESC, e.id LIMIT :l OFFSET :o"),
                      {**params, "l": limit, "o": offset(page, limit)}).mappings().all()
    return rows, total


def set_cover(db: Session, *, actor, event_id, fileobj, ip, table="events", folder="event-covers", entity="event"):
    db.execute(text(f"SELECT 1 FROM dcab.{table} WHERE id = :i FOR UPDATE"), {"i": str(event_id)})
    if not db.execute(text(f"SELECT 1 FROM dcab.{table} WHERE id = :i"), {"i": str(event_id)}).first():
        raise AppError("not_found", "Not found.", 404)
    stored = storage.save_upload(fileobj, f"public/{folder}/{event_id}", images_only=True)
    db.execute(text(f"UPDATE dcab.{table} SET cover_storage_key = :k WHERE id = :i"),
               {"k": stored.key, "i": str(event_id)})
    write_audit(db, f"{entity}.cover_changed", "Cover image changed", actor.id, actor.role, ip,
                details={"sha256": stored.sha256}, entity_type=entity, entity_id=event_id)
    db.commit()
