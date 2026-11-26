"""Event registration (specs/backend/07_events_training.md contracts 2, 3, 6 promote, 8).
Seats, registration windows and members-only rules are decided by the DB-06 triggers; their errors
are turned into answers here. Seats are never counted in Python."""
import io
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..core.numbers import random_code
from .audit import write_audit
from .event_service import db_message, db_state
from .fulfilment import FulfilmentError, register as register_fulfilment
from .notify import notify
from .outbox import queue_email

PAID_CANCEL_HOURS = 48
HOLD_HOURS = 24
TICKET_PREFIX = "DCAB-TICKET:"

TRIGGER_ANSWERS = {
    "registration is closed": ("registration_closed", "Registration for this event is closed.", 409),
    "members only event": ("members_only", "This event is for DCAB members only.", 403),
    "event is full": ("event_full", "This event is full.", 409),
}


def _active_member(db: Session, user_id):
    return db.execute(text("SELECT id FROM dcab.members WHERE user_id = :u AND status = 'active'"),
                      {"u": user_id}).scalar_one_or_none()


def _insert(db: Session, params: dict, status: str):
    """INSERT in a savepoint; returns (id, error_message or None)."""
    try:
        with db.begin_nested():
            rid = db.execute(text("""INSERT INTO dcab.event_registrations (event_id, user_id, member_id, guest_name,
                                         guest_email, guest_phone, ticket_code, status, fee_poisha, confirmed_at)
                                     VALUES (:e, :u, :m, :gn, :ge, :gp, :t, :s, :f,
                                             CASE WHEN :s = 'confirmed' THEN now() END) RETURNING id"""),
                             {**params, "s": status, "t": random_code(10)}).scalar_one()
        return rid, None
    except DBAPIError as e:
        if db_state(e) == "23505":
            return None, "duplicate"
        msg = db_message(e)
        if msg in TRIGGER_ANSWERS:
            return None, msg
        raise


def _confirmed_message(db: Session, reg_id, e, *, user_id=None, guest=None) -> None:
    ticket = db.execute(text("SELECT ticket_code FROM dcab.event_registrations WHERE id = :r"),
                        {"r": reg_id}).scalar_one()
    online = " The online meeting link is in your member portal." if e["mode"] in ("online", "hybrid") else ""
    body = (f"You are registered for {e['title']} on {e['starts_at']:%d %B %Y, %H:%M} UTC. "
            f"Your ticket code is {ticket}; show the QR code from your portal at the door.{online}")
    if user_id:
        notify(db, user_id=user_id, kind="event", template="event.registration_confirmed",
               title=f"Registered: {e['title']}", body=body, mandatory=True)
    else:
        queue_email(db, user_id=None, to=guest["email"], template="event.registration_confirmed",
                    subject=f"Registered: {e['title']}",
                    body=f"Hello {guest['name']},\n\n{body.replace(' from your portal', ' in this email')}",
                    mandatory=True)


def register(db: Session, *, slug: str, user, body, ip) -> dict:
    e = db.execute(text("SELECT * FROM dcab.events WHERE slug = :s AND status IN ('published', 'completed')"),
                   {"s": slug}).mappings().first()
    if e is None:
        raise AppError("not_found", "No such event.", 404)
    guest = None
    if user is None:
        if e["audience"] != "public" or e["fee_public_poisha"] != 0:  # guests: free public events only
            raise AppError("sign_in_required", "Please sign in to register for this event.", 401)
        if not body.guest_name or not body.guest_email:
            raise AppError("validation_error", "Enter your name and email to register as a guest.", 422)
        guest = {"name": body.guest_name, "email": str(body.guest_email).strip()}
        member_id, fee = None, 0
    else:
        member_id = _active_member(db, user.id)
        if member_id:
            fee = e["fee_member_poisha"]
        elif e["audience"] == "members_only":
            raise AppError("members_only", "This event is for DCAB members only.", 403)
        else:
            fee = e["fee_public_poisha"] or 0
    params = {"e": e["id"], "u": user.id if user else None, "m": member_id, "gn": guest and guest["name"],
              "ge": guest and guest["email"], "gp": body.guest_phone if guest else None, "f": fee}
    status = "confirmed" if fee == 0 else "pending_payment"
    rid, err = _insert(db, params, status)
    if err == "event is full" and body.join_waitlist:
        rid, err = _insert(db, params, "waitlisted")
        status = "waitlisted"
    if err == "duplicate":
        raise AppError("already_registered", "You are already registered for this event.", 409)
    if err:
        raise AppError(*TRIGGER_ANSWERS[err])
    invoice_id = None
    if status == "pending_payment":
        invoice_id = db.execute(text("""INSERT INTO dcab.invoices (user_id, member_id, purpose, event_registration_id,
                                            description, total_poisha, due_on, created_by)
                                        VALUES (:u, :m, 'event_fee', :r, :d, :t,
                                                (now() + interval '24 hours')::date, :u) RETURNING id"""),
                                {"u": user.id, "m": member_id, "r": rid, "t": fee,
                                 "d": f"Event: {e['title']}"[:300]}).scalar_one()
        notify(db, user_id=user.id, kind="event", template="event.payment_needed", title=f"Pay to confirm: {e['title']}",
               body=f"Your place at {e['title']} is held for {HOLD_HOURS} hours. Pay the fee from your member portal "
                    "to confirm it.")
    elif status == "confirmed":
        _confirmed_message(db, rid, e, user_id=user.id if user else None, guest=guest)
    else:
        if user:
            notify(db, user_id=user.id, kind="event", template="event.waitlisted", title=f"Waitlist: {e['title']}",
                   body="The event is full; you are on the waitlist. We will tell you if a place becomes free.")
        else:
            queue_email(db, user_id=None, to=guest["email"], template="event.waitlisted",
                        subject=f"Waitlist: {e['title']}",
                        body=f"Hello {guest['name']},\n\nThe event is full; you are on the waitlist.")
    write_audit(db, "event.registered", f"Registration for {e['title']} ({status})", user.id if user else None,
                user.role if user else None, ip, details={"status": status, "guest": user is None, "fee_poisha": fee},
                entity_type="event_registration", entity_id=rid)
    db.commit()
    ticket = db.execute(text("SELECT ticket_code FROM dcab.event_registrations WHERE id = :r"), {"r": rid}).scalar_one()
    return {"registration_id": rid, "status": status, "ticket_code": ticket, "fee_poisha": fee,
            "invoice_id": invoice_id}


# --- member view and cancel ---------------------------------------------------------------------------------------------

def ticket_svg(code: str) -> str:
    import segno
    out = io.BytesIO()
    segno.make(TICKET_PREFIX + code, error="m").save(out, kind="svg", xmldecl=False, svgns=False, scale=4, nl=False)
    return out.getvalue().decode()


def my_events(db: Session, *, user, when: str, base: str):
    from .event_service import event_out
    cond = "e.ends_at >= now()" if when == "upcoming" else "e.ends_at < now()"
    order = "e.starts_at, r.id" if when == "upcoming" else "e.starts_at DESC, r.id"
    rows = db.execute(text(f"""SELECT r.id AS reg_id, r.status AS reg_status, r.ticket_code, r.fee_poisha AS reg_fee,
                                      a.checked_in_at, e.*, NULL::integer AS seats_left,
                                      i.id AS inv_id, i.invoice_no, i.total_poisha AS inv_total, i.status AS inv_status
                               FROM dcab.event_registrations r JOIN dcab.events e ON e.id = r.event_id
                               LEFT JOIN dcab.event_attendance a ON a.registration_id = r.id
                               LEFT JOIN dcab.invoices i ON i.event_registration_id = r.id AND i.status = 'open'
                               WHERE r.user_id = :u AND {cond} ORDER BY {order} LIMIT 200"""),
                      {"u": user.id}).mappings().all()
    now = datetime.now(timezone.utc)
    out = []
    for r in rows:
        link = r["online_url"] if r["reg_status"] == "confirmed" and r["ends_at"] > now else None
        out.append({"id": r["reg_id"], "status": r["reg_status"], "ticket_code": r["ticket_code"],
                    "ticket_qr_svg": ticket_svg(r["ticket_code"]) if r["reg_status"] == "confirmed" else None,
                    "fee_poisha": r["reg_fee"], "checked_in_at": r["checked_in_at"], "online_url": link,
                    "invoice": ({"id": r["inv_id"], "invoice_no": r["invoice_no"], "total_poisha": r["inv_total"],
                                 "status": r["inv_status"]} if r["inv_id"] else None),
                    "event": event_out(r, base)})
    return out


def cancel(db: Session, *, user, registration_id, ip) -> None:
    from .payment_service import notify_finance
    r = db.execute(text("""SELECT r.*, e.title, e.starts_at FROM dcab.event_registrations r
                           JOIN dcab.events e ON e.id = r.event_id
                           WHERE r.id = :r AND r.user_id = :u FOR UPDATE OF r"""),
                   {"r": str(registration_id), "u": user.id}).mappings().first()
    if r is None:
        raise AppError("not_found", "No such registration.", 404)
    now = datetime.now(timezone.utc)
    if r["status"] == "cancelled" or r["starts_at"] <= now:
        raise AppError("not_cancellable", "This registration cannot be cancelled now.", 409, {"status": r["status"]})
    paid = r["status"] == "confirmed" and r["fee_poisha"] > 0
    if paid and r["starts_at"] - now < timedelta(hours=PAID_CANCEL_HOURS):
        raise AppError("too_late_to_cancel", f"Paid places can be cancelled up to {PAID_CANCEL_HOURS} hours before "
                                             "the event starts.", 409)
    db.execute(text("UPDATE dcab.event_registrations SET status = 'cancelled', cancelled_at = now(), confirmed_at = NULL WHERE id = :r"),
               {"r": r["id"]})
    db.execute(text("""UPDATE dcab.invoices SET status = 'cancelled', cancelled_at = now(), cancel_reason = 'registration cancelled'
                       WHERE event_registration_id = :r AND status = 'open'"""), {"r": r["id"]})
    if paid:
        notify_finance(db, f"Refund requested: {r['ticket_code']}",
                       f"A paid registration for {r['title']} was cancelled by the member. Please refund it.")
    write_audit(db, "event.registration_cancelled", f"Registration for {r['title']} cancelled", user.id, user.role,
                ip, details={"from_status": r["status"], "paid": paid}, entity_type="event_registration",
                entity_id=r["id"])
    db.commit()


# --- promote (event staff) ----------------------------------------------------------------------------------------------

def promote(db: Session, *, actor, registration_id, ip) -> dict:
    r = db.execute(text("""SELECT r.*, e.title, e.mode, e.starts_at FROM dcab.event_registrations r
                           JOIN dcab.events e ON e.id = r.event_id WHERE r.id = :r FOR UPDATE OF r"""),
                   {"r": str(registration_id)}).mappings().first()
    if r is None:
        raise AppError("not_found", "No such registration.", 404)
    if r["status"] != "waitlisted":
        raise AppError("invalid_status", f"This registration is {r['status']}.", 409, {"status": r["status"]})
    new = "confirmed" if r["fee_poisha"] == 0 else "pending_payment"
    try:
        with db.begin_nested():
            db.execute(text("""UPDATE dcab.event_registrations SET status = :s,
                               confirmed_at = CASE WHEN :s = 'confirmed' THEN now() END WHERE id = :r"""),
                       {"s": new, "r": r["id"]})
    except DBAPIError as e:
        if db_message(e) == "event is full":
            raise AppError("event_full", "There is no free seat for this person yet.", 409) from None
        raise
    e = db.execute(text("SELECT * FROM dcab.events WHERE id = :e"), {"e": r["event_id"]}).mappings().one()
    if new == "pending_payment":
        db.execute(text("""INSERT INTO dcab.invoices (user_id, member_id, purpose, event_registration_id, description,
                                                      total_poisha, due_on, created_by)
                           VALUES (:u, :m, 'event_fee', :r, :d, :t, (now() + interval '24 hours')::date, :me)"""),
                   {"u": r["user_id"], "m": r["member_id"], "r": r["id"], "t": r["fee_poisha"], "me": actor.id,
                    "d": f"Event: {r['title']}"[:300]})
        notify(db, user_id=r["user_id"], kind="event", template="event.payment_needed",
               title=f"A place is free: {r['title']}",
               body=f"A place at {r['title']} is held for you for {HOLD_HOURS} hours. Pay from your member portal.")
    else:
        _confirmed_message(db, r["id"], e, user_id=r["user_id"],
                           guest={"name": r["guest_name"], "email": r["guest_email"]} if not r["user_id"] else None)
    write_audit(db, "event.registration_promoted", f"Waitlisted registration for {r['title']} promoted", actor.id,
                actor.role, ip, details={"to": new}, entity_type="event_registration", entity_id=r["id"])
    db.commit()
    return {"status": new}


# --- payment hand-off and the 24-hour job ---------------------------------------------------------------------------

def _event_fee(db: Session, invoice) -> None:
    r = db.execute(text("""SELECT r.id, r.status, r.user_id, r.event_id FROM dcab.event_registrations r
                           WHERE r.id = :r FOR UPDATE"""), {"r": invoice["event_registration_id"]}).mappings().one()
    if r["status"] == "confirmed":
        return
    if r["status"] != "pending_payment":
        raise FulfilmentError(f"the registration is {r['status']}")
    db.execute(text("UPDATE dcab.event_registrations SET status = 'confirmed', confirmed_at = now() WHERE id = :r"),
               {"r": r["id"]})
    e = db.execute(text("SELECT * FROM dcab.events WHERE id = :e"), {"e": r["event_id"]}).mappings().one()
    _confirmed_message(db, r["id"], e, user_id=r["user_id"])


register_fulfilment("event_fee", _event_fee)


def cancel_unpaid(db: Session) -> dict:
    """pending_payment registrations and enrolments older than 24 hours with an open invoice."""
    regs = db.execute(text("""SELECT r.id, r.user_id, e.title, i.id AS inv FROM dcab.event_registrations r
                              JOIN dcab.events e ON e.id = r.event_id
                              JOIN dcab.invoices i ON i.event_registration_id = r.id AND i.status = 'open'
                              WHERE r.status = 'pending_payment' AND r.created_at < now() - interval '24 hours'
                              FOR UPDATE OF r""")).mappings().all()
    for r in regs:
        db.execute(text("UPDATE dcab.event_registrations SET status = 'cancelled', cancelled_at = now(), confirmed_at = NULL WHERE id = :r"),
                   {"r": r["id"]})
        db.execute(text("UPDATE dcab.invoices SET status = 'cancelled', cancelled_at = now(), "
                        "cancel_reason = 'not paid within 24 hours' WHERE id = :i"), {"i": r["inv"]})
        notify(db, user_id=r["user_id"], kind="event", template="event.place_released",
               title=f"Place released: {r['title']}",
               body="Your place was released because the fee was not paid within 24 hours.")
    enr = db.execute(text("""SELECT t.id, t.user_id, c.title, i.id AS inv FROM dcab.training_enrolments t
                             JOIN dcab.training_courses c ON c.id = t.course_id
                             JOIN dcab.invoices i ON i.training_enrolment_id = t.id AND i.status = 'open'
                             WHERE t.status = 'pending_payment' AND t.created_at < now() - interval '24 hours'
                             FOR UPDATE OF t""")).mappings().all()
    for t in enr:
        db.execute(text("UPDATE dcab.training_enrolments SET status = 'withdrawn' WHERE id = :t"), {"t": t["id"]})
        db.execute(text("UPDATE dcab.invoices SET status = 'cancelled', cancelled_at = now(), "
                        "cancel_reason = 'not paid within 24 hours' WHERE id = :i"), {"i": t["inv"]})
        notify(db, user_id=t["user_id"], kind="training", template="training.place_released",
               title=f"Place released: {t['title']}",
               body="Your place was released because the fee was not paid within 24 hours.")
    counts = {"registrations": len(regs), "enrolments": len(enr)}
    write_audit(db, "event.unpaid_batch", "Unpaid registrations and enrolments released", None, None, None,
                details=counts, entity_type=None, entity_id=None)
    db.commit()
    return counts
