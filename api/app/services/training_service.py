"""Training courses, enrolment, completion and CPD (specs/backend/07_events_training.md contracts 1, 4, 6).
Seats and members-only rules are decided by the DB-06 triggers ('course is full', 'members only
course'); courses have no registration-window trigger, so the published / not-started state is
checked here (a state, not a seat count)."""
import hashlib

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..core.money import format_taka
from ..core.numbers import dhaka_today
from ..core.pagination import like_contains, offset
from .audit import write_audit
from .certificate_service import issue_one
from .event_service import _write, db_message, db_state, slugify
from .fulfilment import FulfilmentError, register as register_fulfilment
from .notify import notify

COURSE_FIELDS = ("slug", "title", "summary", "description", "cpd_points", "duration_text", "mode", "starts_on",
                 "ends_on", "capacity", "fee_member_poisha", "fee_public_poisha")


def course_cover_url(c, base: str):
    key = c["cover_storage_key"]
    if not key:
        return None
    return f"{base.rstrip('/')}/v1/files/course-covers/{c['id']}?v={hashlib.sha256(key.encode()).hexdigest()[:16]}"


def course_out(c, base: str, detail: bool = False) -> dict:
    fee = "Free" if c["fee_member_poisha"] == 0 and c["fee_public_poisha"] in (None, 0) else (
        f"Members {format_taka(c['fee_member_poisha'])}" + (
            f" / Others {format_taka(c['fee_public_poisha'])}" if c["fee_public_poisha"] is not None else ""))
    out = {k: c[k] for k in ("id", "slug", "title", "summary", "cpd_points", "duration_text", "mode", "starts_on",
                             "ends_on", "fee_member_poisha", "fee_public_poisha", "seats_left", "status")}
    out.update(fee_display=fee, cover_url=course_cover_url(c, base), members_only=c["fee_public_poisha"] is None)
    if detail:
        out.update(description=c["description"], capacity=c["capacity"])
    return out


def public_list(db: Session, *, when: str, page: int, limit: int):
    cond = "(v.ends_on IS NULL OR v.ends_on >= :today)" if when == "upcoming" else "v.ends_on < :today"
    order = "v.starts_on NULLS LAST, v.title" if when == "upcoming" else "v.starts_on DESC NULLS LAST, v.title"
    p = {"today": dhaka_today()}
    total = db.execute(text(f"SELECT count(*) FROM dcab.course_public_v v WHERE {cond}"), p).scalar_one()
    rows = db.execute(text(f"SELECT v.* FROM dcab.course_public_v v WHERE {cond} ORDER BY {order} LIMIT :l OFFSET :o"),
                      {**p, "l": limit, "o": offset(page, limit)}).mappings().all()
    return rows, total


def public_by_slug(db: Session, slug: str):
    row = db.execute(text("SELECT v.* FROM dcab.course_public_v v WHERE v.slug = :s"), {"s": slug}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such course.", 404)
    return row


# --- enrolment ------------------------------------------------------------------------------------------------------

def enrol(db: Session, *, user, slug: str, ip) -> dict:
    c = db.execute(text("SELECT * FROM dcab.training_courses WHERE slug = :s"), {"s": slug}).mappings().first()
    if c is None or c["status"] not in ("published", "completed"):
        raise AppError("not_found", "No such course.", 404)
    if c["status"] != "published" or (c["starts_on"] is not None and c["starts_on"] < dhaka_today()):
        raise AppError("registration_closed", "Enrolment for this course is closed.", 409)
    member_id = db.execute(text("SELECT id FROM dcab.members WHERE user_id = :u AND status = 'active'"),
                           {"u": user.id}).scalar_one_or_none()
    if member_id:
        fee = c["fee_member_poisha"]
    elif c["fee_public_poisha"] is None:
        raise AppError("members_only", "This course is for DCAB members only.", 403)
    else:
        fee = c["fee_public_poisha"]
    status = "enrolled" if fee == 0 else "pending_payment"
    try:
        with db.begin_nested():
            eid = db.execute(text("""INSERT INTO dcab.training_enrolments (course_id, user_id, member_id, status,
                                         fee_poisha, enrolled_at)
                                     VALUES (:c, :u, :m, :s, :f, CASE WHEN :s = 'enrolled' THEN now() END) RETURNING id"""),
                             {"c": c["id"], "u": user.id, "m": member_id, "s": status, "f": fee}).scalar_one()
    except DBAPIError as e:
        msg = db_message(e)
        if db_state(e) == "23505":
            raise AppError("already_enrolled", "You are already enrolled in this course.", 409) from None
        if msg == "course is full":
            raise AppError("course_full", "This course is full.", 409) from None
        if msg == "members only course":
            raise AppError("members_only", "This course is for DCAB members only.", 403) from None
        raise
    invoice_id = None
    if status == "pending_payment":
        invoice_id = db.execute(text("""INSERT INTO dcab.invoices (user_id, member_id, purpose, training_enrolment_id,
                                            description, total_poisha, due_on, created_by)
                                        VALUES (:u, :m, 'training_fee', :e, :d, :t, (now() + interval '24 hours')::date,
                                                :u) RETURNING id"""),
                                {"u": user.id, "m": member_id, "e": eid, "t": fee,
                                 "d": f"Training: {c['title']}"[:300]}).scalar_one()
        notify(db, user_id=user.id, kind="training", template="training.payment_needed",
               title=f"Pay to confirm: {c['title']}",
               body="Your place is held for 24 hours. Pay the fee from your member portal to confirm it.")
    else:
        notify(db, user_id=user.id, kind="training", template="training.enrolled", title=f"Enrolled: {c['title']}",
               body=f"You are enrolled in {c['title']}.")
    write_audit(db, "training.enrolled", f"Enrolment in {c['title']} ({status})", user.id, user.role, ip,
                details={"status": status, "fee_poisha": fee}, entity_type="training_enrolment", entity_id=eid)
    db.commit()
    return {"enrolment_id": eid, "status": status, "fee_poisha": fee, "invoice_id": invoice_id}


def mine(db: Session, *, user, base: str):
    rows = db.execute(text("""SELECT t.id AS enr_id, t.status AS enr_status, t.fee_poisha AS enr_fee, t.enrolled_at,
                                     t.completed_at, t.cpd_points_awarded, c.*, NULL::integer AS seats_left,
                                     i.id AS inv_id, i.invoice_no, i.total_poisha AS inv_total, i.status AS inv_status
                              FROM dcab.training_enrolments t JOIN dcab.training_courses c ON c.id = t.course_id
                              LEFT JOIN dcab.invoices i ON i.training_enrolment_id = t.id AND i.status = 'open'
                              WHERE t.user_id = :u ORDER BY t.created_at DESC LIMIT 200"""),
                      {"u": user.id}).mappings().all()
    return [{"id": r["enr_id"], "status": r["enr_status"], "fee_poisha": r["enr_fee"], "enrolled_at": r["enrolled_at"],
             "completed_at": r["completed_at"], "cpd_points_awarded": r["cpd_points_awarded"],
             "invoice": ({"id": r["inv_id"], "invoice_no": r["invoice_no"], "total_poisha": r["inv_total"],
                          "status": r["inv_status"]} if r["inv_id"] else None),
             "course": course_out(r, base)} for r in rows]


def withdraw(db: Session, *, user, enrolment_id, ip) -> None:
    from .payment_service import notify_finance
    t = db.execute(text("""SELECT t.*, c.title, c.starts_on FROM dcab.training_enrolments t
                           JOIN dcab.training_courses c ON c.id = t.course_id
                           WHERE t.id = :t AND t.user_id = :u FOR UPDATE OF t"""),
                   {"t": str(enrolment_id), "u": user.id}).mappings().first()
    if t is None:
        raise AppError("not_found", "No such enrolment.", 404)
    if t["status"] not in ("pending_payment", "enrolled") or (t["starts_on"] and t["starts_on"] <= dhaka_today()):
        raise AppError("not_withdrawable", "This enrolment cannot be withdrawn now.", 409, {"status": t["status"]})
    db.execute(text("UPDATE dcab.training_enrolments SET status = 'withdrawn' WHERE id = :t"), {"t": t["id"]})
    db.execute(text("""UPDATE dcab.invoices SET status = 'cancelled', cancelled_at = now(), cancel_reason = 'withdrawn'
                       WHERE training_enrolment_id = :t AND status = 'open'"""), {"t": t["id"]})
    paid = t["status"] == "enrolled" and t["fee_poisha"] > 0
    if paid:
        notify_finance(db, f"Refund requested: training {t['title']}",
                       "A paid enrolment was withdrawn by the member. Please refund it.")
    write_audit(db, "training.withdrawn", f"Enrolment in {t['title']} withdrawn", user.id, user.role, ip,
                details={"from_status": t["status"], "paid": paid}, entity_type="training_enrolment", entity_id=t["id"])
    db.commit()


def cpd(db: Session, user_id) -> dict:
    rows = db.execute(text("SELECT year, courses_completed, cpd_points FROM dcab.cpd_summary_v WHERE user_id = :u "
                           "ORDER BY year DESC"), {"u": user_id}).mappings().all()
    years = [{"year": r["year"], "courses_completed": r["courses_completed"], "cpd_points": int(r["cpd_points"] or 0)}
             for r in rows]
    return {"years": years, "total_points": sum(y["cpd_points"] for y in years)}


def _training_fee(db: Session, invoice) -> None:
    t = db.execute(text("SELECT id, status, user_id, course_id FROM dcab.training_enrolments WHERE id = :t FOR UPDATE"),
                   {"t": invoice["training_enrolment_id"]}).mappings().one()
    if t["status"] in ("enrolled", "completed"):
        return
    if t["status"] != "pending_payment":
        raise FulfilmentError(f"the enrolment is {t['status']}")
    db.execute(text("UPDATE dcab.training_enrolments SET status = 'enrolled', enrolled_at = now() WHERE id = :t"),
               {"t": t["id"]})
    title = db.execute(text("SELECT title FROM dcab.training_courses WHERE id = :c"), {"c": t["course_id"]}).scalar_one()
    notify(db, user_id=t["user_id"], kind="training", template="training.enrolled", title=f"Enrolled: {title}",
           body=f"Thank you for your payment. You are enrolled in {title}.")


register_fulfilment("training_fee", _training_fee)


# --- admin ----------------------------------------------------------------------------------------------------------

ADMIN_SELECT = """SELECT c.*, (SELECT count(*) FROM dcab.training_enrolments t WHERE t.course_id = c.id
                                AND t.status IN ('pending_payment', 'enrolled', 'completed')) AS enrolments,
                         CASE WHEN c.capacity IS NULL THEN NULL ELSE greatest(0, c.capacity -
                              (SELECT count(*) FROM dcab.training_enrolments t WHERE t.course_id = c.id
                               AND t.status IN ('pending_payment', 'enrolled', 'completed')))::integer END AS seats_left
                  FROM dcab.training_courses c"""


def get_admin(db: Session, course_id):
    row = db.execute(text(f"{ADMIN_SELECT} WHERE c.id = :i"), {"i": str(course_id)}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such course.", 404)
    return row


def admin_out(c, base: str) -> dict:
    return {**course_out(c, base, detail=True), "enrolments": c["enrolments"]}


def create(db: Session, *, actor, fields: dict, ip):
    fields = {k: v for k, v in fields.items() if v is not None}
    fields["slug"] = fields.get("slug") or slugify(db, fields["title"], "training_courses")
    cols = list(fields)
    cid = _write(db, f"""INSERT INTO dcab.training_courses ({', '.join(cols)}, created_by)
                         VALUES ({', '.join(':' + c for c in cols)}, :me) RETURNING id""",
                 {**fields, "me": actor.id}).scalar_one()
    write_audit(db, "training.created", f"Course {fields['title']} created", actor.id, actor.role, ip,
                entity_type="training_course", entity_id=cid)
    db.commit()
    return cid


def update(db: Session, *, actor, course_id, fields: dict, ip):
    c = get_admin(db, course_id)
    changed = {k: v for k, v in fields.items() if k in COURSE_FIELDS and str(c[k]) != str(v)}
    if not changed:
        return
    _write(db, f"UPDATE dcab.training_courses SET {', '.join(f'{k} = :{k}' for k in changed)} WHERE id = :id",
           {**changed, "id": c["id"]})
    write_audit(db, "training.updated", f"Course {c['title']} updated", actor.id, actor.role, ip,
                details={"fields": sorted(changed)}, entity_type="training_course", entity_id=c["id"])
    db.commit()


def set_status(db: Session, *, actor, course_id, action: str, ip):
    c = get_admin(db, course_id)
    if action == "publish" and c["status"] == "draft":
        db.execute(text("UPDATE dcab.training_courses SET status = 'published', published_at = now() WHERE id = :i"),
                   {"i": c["id"]})
    elif action == "complete" and c["status"] == "published":
        db.execute(text("UPDATE dcab.training_courses SET status = 'completed' WHERE id = :i"), {"i": c["id"]})
    else:
        raise AppError("invalid_status", f"This course is {c['status']}.", 409, {"status": c["status"]})
    done = {"publish": "published", "complete": "completed"}[action]
    write_audit(db, f"training.{done}", f"Course {c['title']} {done}", actor.id, actor.role, ip,
                entity_type="training_course", entity_id=c["id"])
    db.commit()


def admin_list(db: Session, *, status, q, page, limit):
    params = {"status": status, "like": like_contains(q) if q else None}
    where = """WHERE (CAST(:status AS text) IS NULL OR c.status = :status)
                 AND (CAST(:like AS text) IS NULL OR c.title ILIKE :like ESCAPE '\\')"""
    total = db.execute(text(f"SELECT count(*) FROM dcab.training_courses c {where}"), params).scalar_one()
    rows = db.execute(text(f"{ADMIN_SELECT} {where} ORDER BY c.starts_on DESC NULLS FIRST, c.id LIMIT :l OFFSET :o"),
                      {**params, "l": limit, "o": offset(page, limit)}).mappings().all()
    return rows, total


def enrolments(db: Session, course_id):
    get_admin(db, course_id)
    return db.execute(text("""SELECT t.id, u.full_name AS name, u.email, t.status, t.fee_poisha, t.enrolled_at,
                                     t.completed_at, t.cpd_points_awarded
                              FROM dcab.training_enrolments t JOIN dcab.users u ON u.id = t.user_id
                              WHERE t.course_id = :c ORDER BY t.created_at, t.id"""),
                      {"c": str(course_id)}).mappings().all()


def complete(db: Session, *, actor, enrolment_id, points: int | None, ip):
    t = db.execute(text("""SELECT t.*, c.title, c.cpd_points, COALESCE(m.display_name, u.full_name) AS name
                           FROM dcab.training_enrolments t JOIN dcab.training_courses c ON c.id = t.course_id
                           JOIN dcab.users u ON u.id = t.user_id LEFT JOIN dcab.members m ON m.id = t.member_id
                           WHERE t.id = :t FOR UPDATE OF t"""), {"t": str(enrolment_id)}).mappings().first()
    if t is None:
        raise AppError("not_found", "No such enrolment.", 404)
    if t["status"] != "enrolled":
        raise AppError("invalid_status", f"This enrolment is {t['status']}.", 409, {"status": t["status"]})
    pts = t["cpd_points"] if points is None else points
    db.execute(text("""UPDATE dcab.training_enrolments SET status = 'completed', completed_at = now(),
                       cpd_points_awarded = :p WHERE id = :t"""), {"p": pts, "t": t["id"]})
    cert, _ = issue_one(db, kind="training", user_id=t["user_id"], member_id=t["member_id"], source_id=t["id"],
                        title=f"Training certificate: {t['title']}", recipient_name=t["name"])
    notify(db, user_id=t["user_id"], kind="training", template="training.completed", title=f"Completed: {t['title']}",
           body=f"Well done. You earned {pts} CPD points; your certificate {cert['certificate_no']} is in your portal.")
    write_audit(db, "training.completed_enrolment", f"{t['name']} completed {t['title']}", actor.id, actor.role, ip,
                details={"cpd_points": pts, "certificate_no": cert["certificate_no"]},
                entity_type="training_enrolment", entity_id=t["id"])
    db.commit()
    return cert


def fail(db: Session, *, actor, enrolment_id, note: str, ip):
    t = db.execute(text("""SELECT t.id, t.status, t.user_id, c.title FROM dcab.training_enrolments t
                           JOIN dcab.training_courses c ON c.id = t.course_id WHERE t.id = :t FOR UPDATE OF t"""),
                   {"t": str(enrolment_id)}).mappings().first()
    if t is None:
        raise AppError("not_found", "No such enrolment.", 404)
    if t["status"] != "enrolled":
        raise AppError("invalid_status", f"This enrolment is {t['status']}.", 409, {"status": t["status"]})
    db.execute(text("UPDATE dcab.training_enrolments SET status = 'failed' WHERE id = :t"), {"t": t["id"]})
    notify(db, user_id=t["user_id"], kind="training", template="training.failed", title=f"Result: {t['title']}",
           body=note)
    write_audit(db, "training.failed", f"Enrolment in {t['title']} marked failed", actor.id, actor.role, ip,
                details={"note": note}, entity_type="training_enrolment", entity_id=t["id"])
    db.commit()
