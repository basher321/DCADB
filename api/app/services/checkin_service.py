"""Check-in at the door (specs/backend/07_events_training.md contract 5). Always answers with a result
for the scanner screen; writes event_attendance only for checked_in."""
import re

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from .audit import write_audit
from .registration_service import TICKET_PREFIX

CODE_RE = re.compile(r"^[A-Z2-7]{10}$")


def check_in(db: Session, *, actor, event_id, ticket_code: str | None, registration_id, method: str, ip) -> dict:
    if ticket_code:
        code = ticket_code.strip().upper()
        if code.startswith(TICKET_PREFIX):
            code = code[len(TICKET_PREFIX):]
        if not CODE_RE.fullmatch(code):
            return {"result": "not_found"}
        where, params = "r.ticket_code = :c", {"c": code}
    elif registration_id:
        where, params = "r.id = :c", {"c": str(registration_id)}
    else:
        return {"result": "not_found"}
    r = db.execute(text(f"""SELECT r.id, r.event_id, r.status, r.ticket_code,
                                   COALESCE(m.display_name, u.full_name, r.guest_name) AS name, e.title
                            FROM dcab.event_registrations r JOIN dcab.events e ON e.id = r.event_id
                            LEFT JOIN dcab.users u ON u.id = r.user_id LEFT JOIN dcab.members m ON m.id = r.member_id
                            WHERE {where} FOR UPDATE OF r"""), params).mappings().first()
    if r is None:
        return {"result": "not_found"}
    if str(r["event_id"]) != str(event_id):
        return {"result": "wrong_event", "event_title": r["title"]}
    seen = db.execute(text("""SELECT a.checked_in_at, u.full_name FROM dcab.event_attendance a
                              LEFT JOIN dcab.users u ON u.id = a.checked_in_by WHERE a.registration_id = :r"""),
                      {"r": r["id"]}).mappings().first()
    if seen:
        return {"result": "already_checked_in", "at": seen["checked_in_at"], "by": seen["full_name"],
                "name": r["name"], "ticket_code": r["ticket_code"]}
    if r["status"] != "confirmed":
        return {"result": "not_confirmed", "status": r["status"], "name": r["name"], "ticket_code": r["ticket_code"]}
    try:
        with db.begin_nested():
            db.execute(text("""INSERT INTO dcab.event_attendance (registration_id, checked_in_by, method)
                               VALUES (:r, :me, :m)"""), {"r": r["id"], "me": actor.id, "m": method})
    except DBAPIError:  # the unique registration_id decides; the savepoint was already rolled back
        return {"result": "already_checked_in", "name": r["name"], "ticket_code": r["ticket_code"]}
    write_audit(db, "event.checked_in", f"{r['name']} checked in to {r['title']}", actor.id, actor.role, ip,
                details={"method": method, "ticket_code": r["ticket_code"]}, entity_type="event_registration",
                entity_id=r["id"])
    db.commit()
    return {"result": "checked_in", "name": r["name"], "ticket_code": r["ticket_code"]}
