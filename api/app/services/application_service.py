"""Applicant side of membership applications (specs/backend/04_applications.md), plain SQL.

Every query on an application includes the signed-in user, so another person's id is simply
"not found". Fees come only from membership_categories (copied by the DB trigger).
"""
import pathlib
import re

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core import storage
from ..core.errors import AppError
from ..core.numbers import fee_display
from ..schemas.applications import EDITABLE_STATUSES
from . import eligibility
from .audit import write_audit
from .notify import notify

NOT_FOUND = ("not_found", "No such application.", 404)
MAX_DOCUMENTS = 10
FIELD_COLUMNS = {"full_name": "full_name", "profession": "profession", "organization": "organization_name",
                 "designation": "designation", "city": "city", "division": "division",
                 "experience_years": "experience_years", "education": "education"}

APP_SELECT = """SELECT a.*, c.code AS category_code, c.name AS category_name, u.email AS applicant_email,
                       c.payment_required AS category_payment_required,
                       c.required_document_kinds AS category_required_documents
                FROM dcab.membership_applications a
                JOIN dcab.membership_categories c ON c.id = a.category_id
                JOIN dcab.users u ON u.id = a.applicant_user_id"""


# --- reading ------------------------------------------------------------------------------------------------------

def documents_of(db: Session, application_id, include_replaced: bool = False):
    return db.execute(text(f"""SELECT id, kind, original_filename, content_type, size_bytes, status, review_note,
                                      created_at, storage_key
                               FROM dcab.application_documents WHERE application_id = :a
                               {'' if include_replaced else "AND status <> 'replaced'"}
                               ORDER BY created_at, id"""), {"a": application_id}).mappings().all()


def live_invoice(db: Session, application_id):
    return db.execute(text("""SELECT id, invoice_no, total_poisha, status FROM dcab.invoices
                              WHERE application_id = :a AND status IN ('open', 'paid')"""),
                      {"a": application_id}).mappings().first()


def application_out(db: Session, row, admin: bool = False) -> dict:
    docs = documents_of(db, row["id"], include_replaced=admin)
    inv = live_invoice(db, row["id"])
    out = {"id": row["id"], "application_no": row["application_no"], "status": row["status"],
           "category_code": row["category_code"], "category_name": row["category_name"],
           "full_name": row["full_name"], "profession": row["profession"], "organization": row["organization_name"],
           "designation": row["designation"], "city": row["city"], "division": row["division"],
           "experience_years": row["experience_years"], "education": row["education"],
           "fee_poisha": row["fee_poisha"], "fee_display": fee_display(row["fee_poisha"]) if row["fee_poisha"] else "No payment needed",
           "submitted_at": row["submitted_at"], "eligibility_result": row["eligibility_result"],
           "correction_note": row["correction_note"], "decision_note": row["decision_note"],
           "documents": [{k: d[k] for k in ("id", "kind", "original_filename", "content_type", "size_bytes",
                                            "status", "review_note", "created_at")} for d in docs],
           "invoice": ({k: inv[k] for k in ("invoice_no", "total_poisha", "status")} if inv else None),
           "created_at": row["created_at"]}
    if admin:
        out.update(applicant_user_id=row["applicant_user_id"], applicant_email=row["applicant_email"],
                   reviewed_at=row["reviewed_at"])
    return out


def own_application(db: Session, user_id, application_id, lock: bool = False):
    row = db.execute(text(f"{APP_SELECT} WHERE a.id = :id AND a.applicant_user_id = :me"
                          + (" FOR UPDATE OF a" if lock else "")),
                     {"id": str(application_id), "me": user_id}).mappings().first()
    if row is None:
        raise AppError(*NOT_FOUND)
    return row


def get_mine(db: Session, user_id):
    row = db.execute(text(f"""{APP_SELECT} WHERE a.applicant_user_id = :me
                              ORDER BY (a.status NOT IN ('approved', 'rejected', 'withdrawn')) DESC,
                                       a.created_at DESC, a.id DESC
                              LIMIT 1"""), {"me": user_id}).mappings().first()
    if row is None:
        raise AppError("not_found", "You have no membership application yet.", 404)
    return row


# --- create / edit ------------------------------------------------------------------------------------------------

def _active_category(db: Session, code: str):
    # DB-20: a type that does not ask for payment gives its applications fee 0
    cat = db.execute(text("""SELECT id, code, CASE WHEN payment_required THEN fee_poisha ELSE 0 END AS fee_poisha
                             FROM dcab.membership_categories WHERE code = :c AND is_active"""),
                     {"c": code}).mappings().first()
    if cat is None:
        raise AppError("invalid_category", "Choose one of the membership categories on offer.", 422)
    return cat


def create(db: Session, *, user, fields: dict, ip):
    cat = _active_category(db, fields.pop("category_code"))
    existing = db.execute(text("""SELECT id FROM dcab.membership_applications WHERE applicant_user_id = :me
                                  AND status NOT IN ('approved', 'rejected', 'withdrawn')"""),
                          {"me": user.id}).scalar_one_or_none()
    if existing is not None:
        raise AppError("application_exists", "You already have an open application.", 409, {"id": str(existing)})
    cols = {FIELD_COLUMNS[k]: v for k, v in fields.items() if k in FIELD_COLUMNS}
    names = ", ".join(cols)
    try:
        with db.begin_nested():  # a parallel request's open application -> 409, nothing else undone
            app_id = db.execute(text(f"""INSERT INTO dcab.membership_applications
                                         (applicant_user_id, category_id{', ' + names if names else ''})
                                         VALUES (:me, :cat{''.join(', :' + c for c in cols)}) RETURNING id"""),
                                {"me": user.id, "cat": cat["id"], **cols}).scalar_one()
    except IntegrityError:
        raise AppError("application_exists", "You already have an open application.", 409) from None
    row = own_application(db, user.id, app_id)
    write_audit(db, "application.created", f"Application {row['application_no']} started", user.id, user.role, ip,
                entity_type="membership_application", entity_id=app_id)
    db.commit()
    return row


def _editable(row) -> None:
    if row["status"] not in EDITABLE_STATUSES:
        raise AppError("not_editable", "This application cannot be changed now.", 409, {"status": row["status"]})


def update(db: Session, *, user, application_id, fields: dict, ip):
    row = own_application(db, user.id, application_id, lock=True)
    _editable(row)
    sets, params = [], {"id": row["id"]}
    if fields.get("category_code"):
        cat = _active_category(db, fields["category_code"])
        sets += ["category_id = :cat", "fee_poisha = :fee"]
        params.update(cat=cat["id"], fee=cat["fee_poisha"])
    for k, col in FIELD_COLUMNS.items():
        if k in fields:
            if k == "full_name" and not fields[k]:
                continue
            sets.append(f"{col} = :{col}")
            params[col] = fields[k]
    if sets:
        db.execute(text(f"UPDATE dcab.membership_applications SET {', '.join(sets)} WHERE id = :id"), params)
        write_audit(db, "application.updated", f"Application {row['application_no']} updated", user.id, user.role,
                    ip, details={"fields": sorted(k for k in fields if k != "category_code" or fields[k])},
                    entity_type="membership_application", entity_id=row["id"])
        db.commit()
    return own_application(db, user.id, application_id)


# --- documents ----------------------------------------------------------------------------------------------------

def _safe_name(name: str | None) -> str:
    name = pathlib.PurePosixPath((name or "").replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    return (name or "upload")[:255]


def add_document(db: Session, *, user, application_id, kind: str, fileobj, filename: str | None, ip):
    row = own_application(db, user.id, application_id, lock=True)
    _editable(row)
    count = db.execute(text("""SELECT count(*) FROM dcab.application_documents
                               WHERE application_id = :a AND status <> 'replaced'"""),
                       {"a": row["id"]}).scalar_one()
    if count >= MAX_DOCUMENTS:
        raise AppError("too_many_documents", f"An application can have at most {MAX_DOCUMENTS} documents. "
                                             "Remove one first.", 409)
    stored = storage.save_upload(fileobj, f"private/applications/{row['id']}", any_image=True)
    doc_id = db.execute(text("""INSERT INTO dcab.application_documents
                                (application_id, kind, storage_key, original_filename, content_type, size_bytes,
                                 sha256, uploaded_by_user_id)
                                VALUES (:a, :k, :key, :name, :ct, :size, :sha, :me) RETURNING id"""),
                        {"a": row["id"], "k": kind, "key": stored.key, "name": _safe_name(filename),
                         "ct": stored.content_type, "size": stored.size_bytes, "sha": stored.sha256,
                         "me": user.id}).scalar_one()
    write_audit(db, "application.document_uploaded", f"Document ({kind}) added to {row['application_no']}",
                user.id, user.role, ip, details={"kind": kind, "document_id": str(doc_id)},
                entity_type="membership_application", entity_id=row["id"])
    db.commit()
    return next(d for d in documents_of(db, row["id"]) if d["id"] == doc_id)


def remove_document(db: Session, *, user, application_id, doc_id, ip):
    row = own_application(db, user.id, application_id, lock=True)
    _editable(row)
    kind = db.execute(text("""UPDATE dcab.application_documents SET status = 'replaced'
                              WHERE id = :d AND application_id = :a AND status <> 'replaced' RETURNING kind"""),
                      {"d": str(doc_id), "a": row["id"]}).scalar_one_or_none()
    if kind is None:
        raise AppError("not_found", "No such document.", 404)
    write_audit(db, "application.document_removed", f"Document ({kind}) removed from {row['application_no']}",
                user.id, user.role, ip, details={"kind": kind, "document_id": str(doc_id)},
                entity_type="membership_application", entity_id=row["id"])
    db.commit()


# --- submit / withdraw --------------------------------------------------------------------------------------------

def missing_items(db: Session, row) -> list[str]:
    """What the application still lacks for its membership type (the same check submit runs)."""
    kinds = [d["kind"] for d in documents_of(db, row["id"]) if d["status"] in ("uploaded", "accepted")]
    fields = {k: row[col] for k, col in FIELD_COLUMNS.items()}
    return eligibility.check(row["category_code"], fields, kinds, list(row["category_required_documents"] or []))


def eligibility_of(db: Session, *, user, application_id) -> dict:
    """Read-only checklist for the apply form: nothing is changed."""
    row = own_application(db, user.id, application_id)
    return {"missing": missing_items(db, row),
            "required_documents": list(row["category_required_documents"] or [])}


def submit(db: Session, *, user, application_id, ip):
    row = own_application(db, user.id, application_id, lock=True)
    _editable(row)
    missing = missing_items(db, row)
    if missing:
        db.execute(text("""UPDATE dcab.membership_applications
                           SET status = 'eligibility_failed', eligibility_result = 'not_eligible',
                               eligibility_checked_at = now(), submitted_at = COALESCE(submitted_at, now())
                           WHERE id = :id"""), {"id": row["id"]})
        write_audit(db, "application.eligibility_failed", f"Application {row['application_no']} is missing items",
                    user.id, user.role, ip, details={"missing": missing},
                    entity_type="membership_application", entity_id=row["id"])
        notify(db, user_id=user.id, kind="application", template="application.not_eligible",
               title=f"Your application {row['application_no']} needs more information",
               body="Before we can review it, please add:\n- " + "\n- ".join(missing))
        db.commit()
        raise AppError("not_eligible", "Your application is missing some items.", 422, {"missing": missing})

    status = "under_review"
    if row["fee_poisha"] > 0 and not row["category_payment_required"]:
        # DB-20: the admin switched payment off for this type after the draft was started
        inv = live_invoice(db, row["id"])
        if inv is None or inv["status"] == "open":
            db.execute(text("""UPDATE dcab.invoices SET status = 'cancelled', cancelled_at = now(),
                               cancel_reason = 'payment not required' WHERE application_id = :a AND status = 'open'"""),
                       {"a": row["id"]})
            db.execute(text("UPDATE dcab.membership_applications SET fee_poisha = 0 WHERE id = :id"), {"id": row["id"]})
            row = {**row, "fee_poisha": 0}
    if row["fee_poisha"] > 0:
        inv = live_invoice(db, row["id"])
        if inv is None:
            db.execute(text("""INSERT INTO dcab.invoices (user_id, purpose, application_id, description, total_poisha,
                                                          created_by)
                               VALUES (:u, 'application_fee', :a, :d, :t, :u)"""),
                       {"u": user.id, "a": row["id"], "t": row["fee_poisha"],
                        "d": f"{row['category_name']} membership fee ({row['application_no']})"[:300]})
            status = "payment_pending"
        elif inv["status"] == "open":
            status = "payment_pending"
    db.execute(text("""UPDATE dcab.membership_applications
                       SET status = :s, eligibility_result = 'eligible', eligibility_checked_at = now(),
                           submitted_at = now()
                       WHERE id = :id"""), {"s": status, "id": row["id"]})
    write_audit(db, "application.submitted", f"Application {row['application_no']} submitted", user.id, user.role,
                ip, details={"status": status}, entity_type="membership_application", entity_id=row["id"])
    next_step = ("Please pay the membership fee from your member portal; we will review your application "
                 "after the payment." if status == "payment_pending" else "We will review it soon.")
    notify(db, user_id=user.id, kind="application", template="application.submitted",
           title=f"Application {row['application_no']} received",
           body=f"Thank you. We have received your membership application {row['application_no']}. {next_step}")
    db.commit()
    return own_application(db, user.id, application_id)


WITHDRAWABLE = ("draft", "submitted", "correction_requested", "eligibility_failed", "payment_pending")


def withdraw(db: Session, *, user, application_id, ip):
    row = own_application(db, user.id, application_id, lock=True)
    if row["status"] not in WITHDRAWABLE:
        raise AppError("not_withdrawable", "This application cannot be withdrawn now.", 409, {"status": row["status"]})
    db.execute(text("""UPDATE dcab.invoices SET status = 'cancelled', cancelled_at = now(), cancel_reason = 'withdrawn'
                       WHERE application_id = :a AND status = 'open'"""), {"a": row["id"]})
    db.execute(text("UPDATE dcab.membership_applications SET status = 'withdrawn' WHERE id = :id"), {"id": row["id"]})
    write_audit(db, "application.withdrawn", f"Application {row['application_no']} withdrawn", user.id, user.role,
                ip, details={"from_status": row["status"]}, entity_type="membership_application", entity_id=row["id"])
    db.commit()
    return own_application(db, user.id, application_id)
