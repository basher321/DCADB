"""Renewals (specs/backend/05_members.md): one pending renewal period with one open invoice; the
price comes from the member's current category; dates follow the 31 December rule in Dhaka."""
from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..core.numbers import dhaka_today
from .audit import write_audit
from .member_service import own_member
from .notify import notify
from .validity import next_renewal_period

OPEN_DAYS_BEFORE = 90
MAX_DAYS_AFTER = 365


def periods(db: Session, member_id):
    return [dict(r) for r in db.execute(text("""SELECT p.id, c.name AS category_name, p.period_start, p.period_end,
                                                       p.fee_poisha, p.source, p.status
                                                FROM dcab.membership_periods p
                                                JOIN dcab.membership_categories c ON c.id = p.category_id
                                                WHERE p.member_id = :m ORDER BY p.period_start DESC, p.created_at DESC"""),
                                        {"m": member_id}).mappings().all()]


def _period(db: Session, period_id):
    return db.execute(text("""SELECT p.id, c.name AS category_name, p.period_start, p.period_end, p.fee_poisha,
                                     p.source, p.status
                              FROM dcab.membership_periods p JOIN dcab.membership_categories c ON c.id = p.category_id
                              WHERE p.id = :p"""), {"p": period_id}).mappings().one()


def _period_invoice(db: Session, period_id):
    return db.execute(text("""SELECT id, invoice_no, purpose, total_poisha, status FROM dcab.invoices
                              WHERE membership_period_id = :p AND status IN ('open', 'paid')"""),
                      {"p": period_id}).mappings().first()


def _pending_renewal(db: Session, member_id):
    return db.execute(text("""SELECT id FROM dcab.membership_periods WHERE member_id = :m AND source = 'renewal'
                              AND status = 'pending_payment' ORDER BY created_at DESC LIMIT 1"""),
                      {"m": member_id}).scalar_one_or_none()


def _window(m, today: date):
    """(error code or None, plain reason)."""
    if m["billing_period"] == "one_time":
        return "not_renewable", "Life membership does not need renewing."
    if m["status"] in ("suspended", "terminated"):
        return "not_renewable", f"This membership is {m['status']}. Please contact DCAB."
    vu = m["valid_until"]
    if vu is None:
        return "not_renewable", "This membership has no end date."
    if (vu - today).days > OPEN_DAYS_BEFORE:
        return "too_early", f"Renewal opens {OPEN_DAYS_BEFORE} days before your membership ends."
    if (today - vu).days > MAX_DAYS_AFTER:
        return "must_reapply", "Your membership ended more than a year ago. Please apply again."
    return None, None


def renewal_state(db: Session, m, today: date | None = None) -> dict:
    today = today or dhaka_today()
    pending = _pending_renewal(db, m["id"])
    if pending:
        p = _period(db, pending)
        return {"allowed": True, "reason": "A renewal is waiting for payment.", "next_period_start": p["period_start"],
                "next_period_end": p["period_end"], "fee_poisha": p["fee_poisha"],
                "open_invoice": _period_invoice(db, pending)}
    code, reason = _window(m, today)
    if code:
        return {"allowed": False, "reason": reason, "next_period_start": None, "next_period_end": None,
                "fee_poisha": None, "open_invoice": None}
    start, end = next_renewal_period(m["valid_until"], today)
    return {"allowed": True, "reason": None, "next_period_start": start, "next_period_end": end,
            "fee_poisha": m["category_fee"], "open_invoice": None}


def start_renewal(db: Session, *, user, ip, today: date | None = None):
    """Returns (period, invoice, created)."""
    today = today or dhaka_today()
    m = own_member(db, user.id, lock=True)  # serialises double clicks
    pending = _pending_renewal(db, m["id"])
    if pending:
        return _period(db, pending), _period_invoice(db, pending), False
    code, reason = _window(m, today)
    if code:
        raise AppError(code, reason, 409)
    start, end = next_renewal_period(m["valid_until"], today)
    pid = db.execute(text("""INSERT INTO dcab.membership_periods (member_id, category_id, period_start, period_end,
                                                                  fee_poisha, source, status)
                             VALUES (:m, :c, :s, :e, :fee, 'renewal', 'pending_payment') RETURNING id"""),
                     {"m": m["id"], "c": m["category_id"], "s": start, "e": end, "fee": m["category_fee"]}).scalar_one()
    db.execute(text("""INSERT INTO dcab.invoices (user_id, member_id, purpose, membership_period_id, description,
                                                  total_poisha, created_by)
                       VALUES (:u, :m, 'renewal_fee', :p, :d, :t, :u)"""),
               {"u": user.id, "m": m["id"], "p": pid, "t": m["category_fee"],
                "d": f"{m['category_name']} membership renewal {start:%d %b %Y} - {end:%d %b %Y}"})
    write_audit(db, "membership.renewal_started", f"Renewal started for {m['member_no']}", user.id, user.role, ip,
                details={"period_id": str(pid), "start": str(start), "end": str(end), "fee_poisha": m["category_fee"]},
                entity_type="member", entity_id=m["id"])
    db.commit()
    return _period(db, pid), _period_invoice(db, pid), True


def mark_renewal_paid(db: Session, period_id) -> bool:
    """BE-06 hand-off, in the caller's transaction. Idempotent: False when nothing changed."""
    p = db.execute(text("""SELECT p.id, p.member_id, p.period_end, p.status, p.source FROM dcab.membership_periods p
                           WHERE p.id = :p FOR UPDATE"""), {"p": str(period_id)}).mappings().first()
    if p is None or p["status"] != "pending_payment" or p["source"] != "renewal":
        return False
    inv = _period_invoice(db, p["id"])
    if inv is None or inv["status"] != "paid":
        return False
    m = db.execute(text("SELECT id, member_no, user_id, status FROM dcab.members WHERE id = :m FOR UPDATE"),
                   {"m": p["member_id"]}).mappings().one()
    db.execute(text("UPDATE dcab.membership_periods SET status = 'active' WHERE id = :p"), {"p": p["id"]})
    db.execute(text("""UPDATE dcab.members SET valid_until = :e,
                       status = CASE WHEN status = 'expired' THEN 'active' ELSE status END WHERE id = :m"""),
               {"e": p["period_end"], "m": m["id"]})
    db.execute(text("UPDATE dcab.member_id_cards SET valid_until = :e WHERE member_id = :m AND status = 'active'"),
               {"e": p["period_end"], "m": m["id"]})
    notify(db, user_id=m["user_id"], kind="membership", template="membership.renewed",
           title="Your DCAB membership is renewed",
           body=f"Thank you. Membership {m['member_no']} is now valid until {p['period_end']:%d %B %Y}.")
    write_audit(db, "membership.renewed", f"Membership {m['member_no']} renewed to {p['period_end']}", None, None,
                None, details={"period_id": str(p["id"]), "invoice_no": inv["invoice_no"],
                               "from_status": m["status"]}, entity_type="member", entity_id=m["id"])
    return True
