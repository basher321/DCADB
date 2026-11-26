"""Upgrades (specs/backend/05_members.md). A higher category is one with a higher fee (host
adaptation: the categories' sort_order does not rank them). The category changes only when the
upgrade invoice is paid (mark_upgrade_paid, called by BE-06)."""
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..core.numbers import dhaka_today, fee_display
from .audit import write_audit
from .member_service import own_member
from .notify import notify
from .validity import period_end_for

REQ_SELECT = """SELECT r.*, fc.name AS from_category, tc.name AS to_category, tc.code AS to_category_code,
                       tc.fee_poisha, tc.billing_period AS to_billing, m.member_no, m.display_name AS member_name,
                       m.user_id
                FROM dcab.membership_change_requests r
                JOIN dcab.membership_categories fc ON fc.id = r.from_category_id
                JOIN dcab.membership_categories tc ON tc.id = r.to_category_id
                JOIN dcab.members m ON m.id = r.member_id"""


def _invoice(db: Session, request_id):
    return db.execute(text("""SELECT id, invoice_no, purpose, total_poisha, status FROM dcab.invoices
                              WHERE change_request_id = :r AND status IN ('open', 'paid')"""),
                      {"r": request_id}).mappings().first()


def request_out(db: Session, r, admin: bool = False) -> dict:
    out = {"id": r["id"], "from_category": r["from_category"], "to_category": r["to_category"],
           "to_category_code": r["to_category_code"], "status": r["status"], "note": r["note"],
           "decided_at": r["decided_at"], "created_at": r["created_at"], "invoice": _invoice(db, r["id"])}
    if admin:
        out.update(member_id=r["member_id"], member_no=r["member_no"], member_name=r["member_name"],
                   fee_poisha=r["fee_poisha"])
    return out


def requests_of(db: Session, member_id):
    rows = db.execute(text(f"{REQ_SELECT} WHERE r.member_id = :m ORDER BY r.created_at DESC, r.id"),
                      {"m": member_id}).mappings().all()
    return [request_out(db, r) for r in rows]


def open_request(db: Session, member_id, lock: bool = False):
    """requested, or approved and not yet paid (the member is not in the target category yet)."""
    return db.execute(text(f"""{REQ_SELECT} WHERE r.member_id = :m
                               AND (r.status = 'requested' OR (r.status = 'approved' AND m.category_id <> r.to_category_id
                                    AND EXISTS (SELECT 1 FROM dcab.invoices i WHERE i.change_request_id = r.id
                                                AND i.status = 'open')))
                               ORDER BY r.created_at DESC LIMIT 1""" + (" FOR UPDATE OF r" if lock else "")),
                      {"m": member_id}).mappings().first()


def options(db: Session, m):
    rows = db.execute(text("""SELECT code, name, fee_poisha FROM dcab.membership_categories
                              WHERE is_active AND id <> :c AND fee_poisha > :fee
                              ORDER BY fee_poisha, sort_order"""),
                      {"c": m["category_id"], "fee": m["category_fee"]}).mappings().all()
    return [{**r, "fee_display": fee_display(r["fee_poisha"])} for r in rows]


def upgrade_state(db: Session, m) -> dict:
    r = open_request(db, m["id"])
    return {"open_request": request_out(db, r) if r else None, "options": options(db, m)}


def request_upgrade(db: Session, *, user, to_code: str, note, ip):
    m = own_member(db, user.id, lock=True)
    target = next((o for o in options(db, m) if o["code"] == to_code), None)
    if target is None:
        raise AppError("invalid_upgrade", "Choose a higher membership category than your current one.", 422)
    if open_request(db, m["id"]):
        raise AppError("request_exists", "You already have an upgrade request open.", 409)
    to_id = db.execute(text("SELECT id FROM dcab.membership_categories WHERE code = :c"), {"c": to_code}).scalar_one()
    rid = db.execute(text("""INSERT INTO dcab.membership_change_requests (member_id, from_category_id, to_category_id,
                                                                          note)
                             VALUES (:m, :f, :t, :n) RETURNING id"""),
                     {"m": m["id"], "f": m["category_id"], "t": to_id, "n": note}).scalar_one()
    write_audit(db, "membership.upgrade_requested", f"{m['member_no']} asked to upgrade to {target['name']}",
                user.id, user.role, ip, details={"request_id": str(rid), "to": to_code},
                entity_type="member", entity_id=m["id"])
    db.commit()
    return request_out(db, db.execute(text(f"{REQ_SELECT} WHERE r.id = :r"), {"r": rid}).mappings().one())


def cancel_upgrade(db: Session, *, user, ip):
    m = own_member(db, user.id, lock=True)
    r = open_request(db, m["id"], lock=True)
    if r is None:
        raise AppError("not_found", "You have no open upgrade request.", 404)
    db.execute(text("""UPDATE dcab.invoices SET status = 'cancelled', cancelled_at = now(),
                       cancel_reason = 'upgrade cancelled' WHERE change_request_id = :r AND status = 'open'"""),
               {"r": r["id"]})
    db.execute(text("UPDATE dcab.membership_change_requests SET status = 'cancelled' WHERE id = :r"), {"r": r["id"]})
    write_audit(db, "membership.upgrade_cancelled", f"{m['member_no']} cancelled the upgrade request", user.id,
                user.role, ip, details={"request_id": str(r["id"]), "from_status": r["status"]},
                entity_type="member", entity_id=m["id"])
    db.commit()


# --- admin --------------------------------------------------------------------------------------------------------

def admin_list(db: Session, status: str | None):
    rows = db.execute(text(f"""{REQ_SELECT} WHERE (CAST(:s AS text) IS NULL OR r.status = :s)
                               ORDER BY r.created_at, r.id LIMIT 500"""), {"s": status}).mappings().all()
    return [request_out(db, r, admin=True) for r in rows]


def _locked_request(db: Session, request_id):
    r = db.execute(text(f"{REQ_SELECT} WHERE r.id = :r FOR UPDATE OF r"), {"r": str(request_id)}).mappings().first()
    if r is None:
        raise AppError("not_found", "No such request.", 404)
    if r["status"] != "requested":
        raise AppError("invalid_status", f"This request is {r['status']}.", 409, {"status": r["status"]})
    return r


def approve(db: Session, *, actor, request_id, ip):
    r = _locked_request(db, request_id)
    db.execute(text("""UPDATE dcab.membership_change_requests SET status = 'approved', decided_by = :me,
                       decided_at = now() WHERE id = :r"""), {"me": actor.id, "r": r["id"]})
    db.execute(text("""INSERT INTO dcab.invoices (user_id, member_id, purpose, change_request_id, description,
                                                  total_poisha, created_by)
                       VALUES (:u, :m, 'upgrade_fee', :r, :d, :t, :me)"""),
               {"u": r["user_id"], "m": r["member_id"], "r": r["id"], "t": r["fee_poisha"], "me": actor.id,
                "d": f"Upgrade to {r['to_category']} ({r['member_no']})"})
    notify(db, user_id=r["user_id"], kind="membership", template="membership.upgrade_approved",
           title=f"Your upgrade to {r['to_category']} is approved",
           body=f"Your request to upgrade to {r['to_category']} is approved. Please pay the "
                f"{fee_display(r['fee_poisha'])} fee from your member portal; the new category starts once it is paid.")
    write_audit(db, "membership.upgrade_approved", f"Upgrade of {r['member_no']} to {r['to_category']} approved",
                actor.id, actor.role, ip, details={"request_id": str(r["id"]), "fee_poisha": r["fee_poisha"]},
                entity_type="member", entity_id=r["member_id"])
    db.commit()
    return r["id"]


def reject(db: Session, *, actor, request_id, note: str, ip):
    r = _locked_request(db, request_id)
    db.execute(text("""UPDATE dcab.membership_change_requests SET status = 'rejected', decided_by = :me,
                       decided_at = now(), note = :n WHERE id = :r"""), {"me": actor.id, "n": note, "r": r["id"]})
    notify(db, user_id=r["user_id"], kind="membership", template="membership.upgrade_rejected",
           title=f"Your upgrade to {r['to_category']} was not approved", body=note)
    write_audit(db, "membership.upgrade_rejected", f"Upgrade of {r['member_no']} to {r['to_category']} rejected",
                actor.id, actor.role, ip, details={"request_id": str(r["id"]), "note": note},
                entity_type="member", entity_id=r["member_id"])
    db.commit()
    return r["id"]


def get(db: Session, request_id, admin: bool = True):
    r = db.execute(text(f"{REQ_SELECT} WHERE r.id = :r"), {"r": str(request_id)}).mappings().first()
    if r is None:
        raise AppError("not_found", "No such request.", 404)
    return request_out(db, r, admin=admin)


def mark_upgrade_paid(db: Session, change_request_id, today=None) -> bool:
    """BE-06 hand-off, in the caller's transaction. Idempotent: False when nothing changed."""
    r = db.execute(text(f"{REQ_SELECT} WHERE r.id = :r FOR UPDATE OF r"), {"r": str(change_request_id)}).mappings().first()
    if r is None or r["status"] != "approved":  # an upgrade invoice exists only after an admin approved
        return False
    inv = _invoice(db, r["id"])
    if inv is None or inv["status"] != "paid":
        return False
    m = db.execute(text("SELECT id, category_id, member_no FROM dcab.members WHERE id = :m FOR UPDATE"),
                   {"m": r["member_id"]}).mappings().one()
    if m["category_id"] == r["to_category_id"]:
        return False
    today = today or dhaka_today()
    end = None if r["to_billing"] == "one_time" else period_end_for(today)
    db.execute(text("""UPDATE dcab.members SET category_id = :c, valid_until = :e,
                       status = CASE WHEN status = 'expired' THEN 'active' ELSE status END WHERE id = :m"""),
               {"c": r["to_category_id"], "e": end, "m": m["id"]})
    db.execute(text("UPDATE dcab.member_id_cards SET valid_until = :e WHERE member_id = :m AND status = 'active'"),
               {"e": end, "m": m["id"]})
    db.execute(text("""INSERT INTO dcab.membership_periods (member_id, category_id, period_start, period_end, fee_poisha,
                                                            source, status)
                       VALUES (:m, :c, :s, :e, :fee, 'upgrade', 'active')
                       ON CONFLICT (member_id, period_start) DO NOTHING"""),
               {"m": m["id"], "c": r["to_category_id"], "s": today, "e": end, "fee": inv["total_poisha"]})
    until = f"valid until {end:%d %B %Y}" if end else "a life membership"
    notify(db, user_id=r["user_id"], kind="membership", template="membership.upgraded",
           title=f"You are now a {r['to_category']} member",
           body=f"Your membership {m['member_no']} is now {r['to_category']}, {until}.")
    write_audit(db, "membership.upgraded", f"{m['member_no']} upgraded to {r['to_category']}", None, None, None,
                details={"request_id": str(r["id"]), "invoice_no": inv["invoice_no"], "valid_until": str(end)},
                entity_type="member", entity_id=m["id"])
    return True
