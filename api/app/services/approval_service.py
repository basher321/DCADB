"""Admin review and approval of membership applications (specs/backend/04_applications.md).

Approval locks the application row and does everything in one commit: application approved,
member (number from dcab.next_member_no, whose counter row lock serialises approvals), ID card,
membership period, notification, queued email and audit rows.
"""
from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..core.numbers import dhaka_today, next_member_no, random_code
from ..core.pagination import like_contains, offset
from .application_service import APP_SELECT, live_invoice
from .audit import write_audit
from .notify import notify
from .validity import period_end_for

NOT_FOUND = ("not_found", "No such application.", 404)
QUEUE_DEFAULT = ("submitted", "payment_pending", "under_review", "correction_requested")
OPEN_NOT_DRAFT = ("submitted", "correction_requested", "eligibility_failed", "payment_pending", "under_review")


def valid_until_for(billing_period: str, approved_on: date) -> date | None:
    """Rule 6: one_time -> None; yearly -> 31 December of the approval year, or of the next year
    when approved on or after 1 October."""
    if billing_period == "one_time":
        return None
    return period_end_for(approved_on)  # BE-05: the rule lives in services/validity.py


def get_application(db: Session, application_id, lock: bool = False):
    row = db.execute(text(f"{APP_SELECT} WHERE a.id = :id" + (" FOR UPDATE OF a" if lock else "")),
                     {"id": str(application_id)}).mappings().first()
    if row is None:
        raise AppError(*NOT_FOUND)
    return row


def queue(db: Session, *, statuses, q, page: int, limit: int):
    statuses = list(statuses or QUEUE_DEFAULT)
    params = {"statuses": statuses, "like": like_contains(q) if q else None}
    where = """WHERE a.status = ANY(CAST(:statuses AS text[]))
                 AND (CAST(:like AS text) IS NULL OR a.application_no ILIKE :like ESCAPE '\\'
                      OR a.full_name ILIKE :like ESCAPE '\\' OR u.email ILIKE :like ESCAPE '\\')"""
    base = """FROM dcab.membership_applications a
              JOIN dcab.membership_categories c ON c.id = a.category_id
              JOIN dcab.users u ON u.id = a.applicant_user_id"""
    total = db.execute(text(f"SELECT count(*) {base} {where}"), params).scalar_one()
    rows = db.execute(text(f"""SELECT a.id, a.application_no, a.full_name, c.name AS category_name, a.status,
                                      a.submitted_at, a.fee_poisha,
                                      (SELECT count(*) FROM dcab.application_documents d
                                        WHERE d.application_id = a.id AND d.status = 'accepted') AS docs_accepted,
                                      (SELECT count(*) FROM dcab.application_documents d
                                        WHERE d.application_id = a.id AND d.status <> 'replaced') AS docs_total,
                                      (SELECT i.status FROM dcab.invoices i WHERE i.application_id = a.id
                                        AND i.status IN ('open', 'paid') LIMIT 1) AS invoice_status
                               {base} {where}
                               ORDER BY a.submitted_at NULLS LAST, a.id LIMIT :limit OFFSET :offset"""),
                      {**params, "limit": limit, "offset": offset(page, limit)}).mappings().all()
    items = [{"id": r["id"], "application_no": r["application_no"], "full_name": r["full_name"],
              "category_name": r["category_name"], "status": r["status"], "submitted_at": r["submitted_at"],
              "documents": f"{r['docs_accepted']} of {r['docs_total']}",
              "payment": ("No fee" if r["fee_poisha"] == 0 else
                          "Payment verified" if r["invoice_status"] == "paid" else "Payment pending")}
             for r in rows]
    return items, total


def _audit(db, action, row, actor, ip, summary, details=None):
    write_audit(db, action, summary, actor.id, actor.role, ip, details=details,
                entity_type="membership_application", entity_id=row["id"])


def review_document(db: Session, *, actor, application_id, doc_id, status: str, note: str | None, ip):
    row = get_application(db, application_id, lock=True)
    if row["status"] not in OPEN_NOT_DRAFT:
        raise AppError("invalid_status", "Documents can be reviewed only on a submitted application.", 409,
                       {"status": row["status"]})
    kind = db.execute(text("""UPDATE dcab.application_documents
                              SET status = :s, reviewed_by_user_id = :me, reviewed_at = now(), review_note = :n
                              WHERE id = :d AND application_id = :a AND status <> 'replaced' RETURNING kind"""),
                      {"s": status, "me": actor.id, "n": note, "d": str(doc_id), "a": row["id"]}).scalar_one_or_none()
    if kind is None:
        raise AppError("not_found", "No such document.", 404)
    _audit(db, "application.document_reviewed", row, actor, ip,
           f"Document ({kind}) {status} on {row['application_no']}",
           {"document_id": str(doc_id), "kind": kind, "status": status, "note": note})
    if status == "rejected":
        notify(db, user_id=row["applicant_user_id"], kind="application", template="application.document_rejected",
               title=f"A document on {row['application_no']} needs replacing",
               body=f"Your {kind.replace('_', ' ')} document was not accepted: {note}")
    db.commit()


def request_correction(db: Session, *, actor, application_id, note: str, ip):
    row = get_application(db, application_id, lock=True)
    if row["status"] not in ("submitted", "payment_pending", "under_review"):
        raise AppError("invalid_status", "Corrections can be requested only on a submitted application.", 409,
                       {"status": row["status"]})
    db.execute(text("""UPDATE dcab.membership_applications SET status = 'correction_requested', correction_note = :n
                       WHERE id = :id"""), {"n": note, "id": row["id"]})
    _audit(db, "application.correction_requested", row, actor, ip, f"Corrections requested on {row['application_no']}",
           {"note": note, "from_status": row["status"]})
    notify(db, user_id=row["applicant_user_id"], kind="application", template="application.correction_requested",
           title=f"Please update your application {row['application_no']}",
           body=f"Our team asked for a change before reviewing your application:\n{note}")
    db.commit()


def reject(db: Session, *, actor, application_id, note: str, ip):
    row = get_application(db, application_id, lock=True)
    if row["status"] not in OPEN_NOT_DRAFT:
        raise AppError("invalid_status", "Only a submitted, open application can be rejected.", 409,
                       {"status": row["status"]})
    db.execute(text("""UPDATE dcab.invoices SET status = 'cancelled', cancelled_at = now(),
                       cancel_reason = 'application rejected' WHERE application_id = :a AND status = 'open'"""),
               {"a": row["id"]})
    db.execute(text("""UPDATE dcab.membership_applications
                       SET status = 'rejected', reviewed_by_user_id = :me, reviewed_at = now(), decision_note = :n
                       WHERE id = :id"""), {"me": actor.id, "n": note, "id": row["id"]})
    _audit(db, "application.rejected", row, actor, ip, f"Application {row['application_no']} rejected",
           {"note": note, "from_status": row["status"]})
    notify(db, user_id=row["applicant_user_id"], kind="application", template="application.rejected",
           title=f"Your application {row['application_no']} was not approved",
           body=f"We are sorry, your membership application was not approved:\n{note}")
    db.commit()


def _not_ready(reason: str):
    return AppError("not_ready", f"This application cannot be approved yet: {reason}", 409, {"reason": reason})


def _waive_fee(db: Session, row, actor, ip):
    """DB-20: approve without payment. The unpaid fee is set to 0 and its open invoice cancelled, in the
    approval's transaction. A paid fee is never waived."""
    inv = live_invoice(db, row["id"])
    if inv is not None and inv["status"] == "paid":
        raise _not_ready("the fee is already paid; approve it normally")
    db.execute(text("""UPDATE dcab.invoices SET status = 'cancelled', cancelled_at = now(),
                       cancel_reason = 'fee waived by admin' WHERE application_id = :a AND status = 'open'"""),
               {"a": row["id"]})
    db.execute(text("UPDATE dcab.membership_applications SET fee_poisha = 0, status = 'under_review' WHERE id = :id"),
               {"id": row["id"]})
    _audit(db, "application.fee_waived", row, actor, ip, f"Fee waived for {row['application_no']}",
           {"fee_poisha": row["fee_poisha"], "invoice_no": inv["invoice_no"] if inv else None,
            "from_status": row["status"]})
    return {**row, "fee_poisha": 0, "status": "under_review"}


def approve(db: Session, *, actor, application_id, note: str | None, ip, today: date | None = None,
            waive_fee: bool = False):
    row = get_application(db, application_id, lock=True)  # a second admin waits here, then sees approved
    if waive_fee and row["fee_poisha"] > 0 and row["status"] in ("payment_pending", "under_review"):
        row = _waive_fee(db, row, actor, ip)
    if row["status"] != "under_review":
        raise _not_ready(f"its status is {row['status'].replace('_', ' ')}")
    if row["fee_poisha"] > 0:
        inv = live_invoice(db, row["id"])
        if inv is None or inv["status"] != "paid":
            raise _not_ready("the fee has not been paid")
    if db.execute(text("SELECT 1 FROM dcab.members WHERE user_id = :u"), {"u": row["applicant_user_id"]}).first():
        raise _not_ready("this person is already a member")
    cat = db.execute(text("SELECT billing_period FROM dcab.membership_categories WHERE id = :c"),
                     {"c": row["category_id"]}).mappings().one()
    today = today or dhaka_today()
    valid_until = valid_until_for(cat["billing_period"], today)

    db.execute(text("""UPDATE dcab.membership_applications
                       SET status = 'approved', reviewed_by_user_id = :me, reviewed_at = now(),
                           decision_note = :n WHERE id = :id"""),
               {"me": actor.id, "n": note or None, "id": row["id"]})
    member_no = next_member_no(db, today.year)
    photo = db.execute(text("""SELECT storage_key FROM dcab.application_documents
                               WHERE application_id = :a AND kind = 'photo' AND status = 'accepted'
                               ORDER BY reviewed_at DESC NULLS LAST, created_at DESC LIMIT 1"""),
                       {"a": row["id"]}).scalar_one_or_none()
    member_id = db.execute(text("""INSERT INTO dcab.members (member_no, user_id, category_id, application_id, status,
                                       display_name, organization_name, designation, profession, city, division,
                                       photo_storage_key, joined_on, valid_until, approved_by_user_id)
                                   VALUES (:no, :u, :c, :a, 'active', :name, :org, :des, :prof, :city, :div,
                                           :photo, :joined, :until, :me) RETURNING id"""),
                           {"no": member_no, "u": row["applicant_user_id"], "c": row["category_id"], "a": row["id"],
                            "name": row["full_name"], "org": row["organization_name"], "des": row["designation"],
                            "prof": row["profession"], "city": row["city"], "div": row["division"], "photo": photo,
                            "joined": today, "until": valid_until, "me": actor.id}).scalar_one()
    db.execute(text("""INSERT INTO dcab.member_id_cards (member_id, verify_code, valid_until, issued_by_user_id)
                       VALUES (:m, :code, :until, :me)"""),
               {"m": member_id, "code": random_code(22), "until": valid_until, "me": actor.id})
    db.execute(text("""INSERT INTO dcab.membership_periods (member_id, category_id, period_start, period_end,
                                                            fee_poisha, source, status)
                       VALUES (:m, :c, :start, :end, :fee, 'application', 'active')"""),
               {"m": member_id, "c": row["category_id"], "start": today, "end": valid_until,
                "fee": row["fee_poisha"]})
    until_text = f"valid until {valid_until:%d %B %Y}" if valid_until else "a life membership"
    notify(db, user_id=row["applicant_user_id"], kind="membership", template="application.approved",
           title=f"Welcome to DCAB - your member number is {member_no}",
           body=f"Your application {row['application_no']} is approved. Your member number is {member_no}, "
                f"{until_text}. Your digital ID card is in your member portal.")
    _audit(db, "application.approved", row, actor, ip, f"Application {row['application_no']} approved",
           {"member_no": member_no})
    write_audit(db, "member.created", f"Member {member_no} created from {row['application_no']}", actor.id,
                actor.role, ip, details={"application_id": str(row["id"]), "valid_until": str(valid_until)},
                entity_type="member", entity_id=member_id)
    db.commit()
    return member_id, member_no


def mark_application_paid(db: Session, application_id) -> bool:
    """Payment hand-off for BE-06: payment_pending -> under_review once the fee invoice is paid.
    Runs in the caller's transaction (the caller commits). Returns True when it moved."""
    row = get_application(db, application_id, lock=True)
    inv = live_invoice(db, row["id"])
    if row["status"] != "payment_pending" or inv is None or inv["status"] != "paid":
        return False
    db.execute(text("UPDATE dcab.membership_applications SET status = 'under_review' WHERE id = :id"),
               {"id": row["id"]})
    write_audit(db, "application.payment_received", f"Fee paid for {row['application_no']}; ready for review",
                None, None, None, details={"invoice_no": inv["invoice_no"]},
                entity_type="membership_application", entity_id=row["id"])
    return True
