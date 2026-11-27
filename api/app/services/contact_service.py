"""Contact form and staff inbox (specs/backend/09_notifications_messages.md contract 5). Spam (the
hidden trap field) is stored as spam and never answered."""
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..core.pagination import like_contains, offset
from .audit import write_audit
from .outbox import queue_email

LIMIT_PER_HOUR = 5
COLUMNS = ("c.id, c.name, c.email, c.phone, c.subject, c.message, c.status, c.assigned_to, u.full_name AS assigned_name, "
           "c.staff_note, c.replied_at, c.created_at, c.updated_at")


def submit(db: Session, *, name, email, phone, subject, message, trap: str | None, ip, user_agent) -> None:
    if ip:
        recent = db.execute(text("""SELECT count(*) FROM dcab.contact_messages WHERE ip = CAST(:ip AS inet)
                                    AND created_at > now() - interval '1 hour'"""), {"ip": ip}).scalar_one()
        if recent >= LIMIT_PER_HOUR:
            raise AppError("too_many_requests", "Too many messages from here. Please try again later.", 429,
                           headers={"Retry-After": "3600"})
    spam = bool(trap and trap.strip())
    cid = db.execute(text("""INSERT INTO dcab.contact_messages (name, email, phone, subject, message, status, ip,
                                                                user_agent)
                             VALUES (:n, :e, :p, :s, :m, :st, CAST(:ip AS inet), :ua) RETURNING id"""),
                     {"n": name, "e": email, "p": phone, "s": subject or "Website enquiry", "m": message,
                      "st": "spam" if spam else "new", "ip": ip, "ua": (user_agent or "")[:500] or None}).scalar_one()
    if not spam:
        queue_email(db, user_id=None, to=email, template="contact.received", subject="We received your message",
                    body=f"Hello {name},\n\nThank you for contacting the Data Center Association of Bangladesh. "
                         "We have received your message and will get back to you soon.", mandatory=True)
        staff = db.execute(text("SELECT id FROM dcab.users WHERE role IN ('admin', 'content_editor', 'super_admin') "
                                "AND status = 'active' ORDER BY id LIMIT 50")).scalars().all()
        for uid in staff:  # a portal notification only; staff are not emailed for every message
            db.execute(text("""INSERT INTO dcab.notifications (user_id, kind, title, body, link_url)
                               VALUES (:u, 'system', :t, :b, '/admin')"""),
                       {"u": uid, "t": f"New contact message: {(subject or 'Website enquiry')[:120]}",
                        "b": f"From {name}. Open the contact inbox to answer."})
    db.commit()
    return cid


def get(db: Session, message_id):
    row = db.execute(text(f"""SELECT {COLUMNS} FROM dcab.contact_messages c LEFT JOIN dcab.users u ON u.id = c.assigned_to
                              WHERE c.id = :i"""), {"i": str(message_id)}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such message.", 404)
    return dict(row)


def inbox(db: Session, *, status, q, page, limit):
    p = {"s": status, "like": like_contains(q) if q else None}
    where = """WHERE (CAST(:s AS text) IS NULL OR c.status = :s)
                 AND (CAST(:like AS text) IS NULL OR c.name ILIKE :like ESCAPE '\\' OR c.email ILIKE :like ESCAPE '\\'
                      OR c.subject ILIKE :like ESCAPE '\\')"""
    total = db.execute(text(f"SELECT count(*) FROM dcab.contact_messages c {where}"), p).scalar_one()
    rows = db.execute(text(f"""SELECT {COLUMNS} FROM dcab.contact_messages c LEFT JOIN dcab.users u ON u.id = c.assigned_to
                               {where} ORDER BY c.created_at DESC, c.id LIMIT :l OFFSET :o"""),
                      {**p, "l": limit, "o": offset(page, limit)}).mappings().all()
    return [dict(r) for r in rows], total


def update(db: Session, *, actor, message_id, fields: dict, ip):
    cur = get(db, message_id)
    sets, params = [], {"id": cur["id"]}
    if "status" in fields and fields["status"] != cur["status"]:
        if fields["status"] == "replied" and not cur["replied_at"]:
            raise AppError("validation_error", "Use Reply to answer a message.", 422)
        sets.append("status = :status")
        params["status"] = fields["status"]
    if "assigned_to" in fields:
        if fields["assigned_to"] and not db.execute(text(
                "SELECT 1 FROM dcab.users WHERE id = :u AND role IN ('admin', 'content_editor', 'super_admin')"),
                {"u": str(fields["assigned_to"])}).first():
            raise AppError("validation_error", "Assign the message to a staff member.", 422)
        sets.append("assigned_to = :a")
        params["a"] = str(fields["assigned_to"]) if fields["assigned_to"] else None
    if "staff_note" in fields:
        sets.append("staff_note = :n")
        params["n"] = fields["staff_note"]
    if sets:
        db.execute(text(f"UPDATE dcab.contact_messages SET {', '.join(sets)} WHERE id = :id"), params)
        write_audit(db, "contact.updated", f"Contact message from {cur['name']} updated", actor.id, actor.role, ip,
                    details={"fields": sorted(fields)}, entity_type="contact_message", entity_id=cur["id"])
        db.commit()
    return get(db, message_id)


def reply(db: Session, *, actor, message_id, message: str, ip):
    cur = get(db, message_id)
    if cur["status"] == "spam":
        raise AppError("invalid_status", "Spam messages are not answered.", 409)
    quoted = "\n".join("> " + line for line in cur["message"].splitlines())
    queue_email(db, user_id=None, to=cur["email"], template="contact.reply",
                subject=f"Re: {cur['subject']}"[:200],
                body=f"Hello {cur['name']},\n\n{message}\n\nYour message:\n{quoted}"[:19000], mandatory=True)
    db.execute(text("UPDATE dcab.contact_messages SET status = 'replied', replied_at = now() WHERE id = :id"),
               {"id": cur["id"]})
    write_audit(db, "contact.replied", f"Reply sent to {cur['name']}", actor.id, actor.role, ip,
                entity_type="contact_message", entity_id=cur["id"])
    db.commit()
    return get(db, message_id)
