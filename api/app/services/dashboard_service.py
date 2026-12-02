"""Admin dashboard in one call (specs/backend/10_reports_assistant.md contract 1). Read-only. Each staff
person gets only the sections their permission areas allow (BE-18); a section they may not see is absent
from the answer, not empty. Money comes from report_service.revenue, so the dashboard, the revenue report
and finance_daily_v agree."""
from datetime import date, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..schemas.audit import AUDIT_SELECT, audit_item
from . import report_service as rs

ALL = ("members", "money", "events", "activity", "inbox")
# BE-18: sections follow permission areas ("members" counts: every staff role). With the role defaults this is
# exactly the old split: admin all; finance members + money; content editor members + events + inbox.
SECTION_PERMISSION = {"members": None, "money": "finance", "events": "events", "activity": "audit", "inbox": "messages"}


def sections(permissions) -> tuple[str, ...]:
    have = set(permissions)
    return tuple(n for n in ALL if SECTION_PERMISSION[n] is None or SECTION_PERMISSION[n] in have)
PENDING = ("submitted", "payment_pending", "under_review")


def members(db: Session, today: date) -> dict:
    cats = db.execute(text("""SELECT c.code, c.name, count(m.id) AS count
                              FROM dcab.membership_categories c
                              LEFT JOIN dcab.members m ON m.category_id = c.id AND m.status = 'active'
                              GROUP BY c.id, c.code, c.name, c.sort_order ORDER BY c.sort_order, c.code""")).mappings().all()
    pending = dict(db.execute(text("""SELECT status, count(*) FROM dcab.membership_applications
                                      WHERE status IN ('submitted', 'payment_pending', 'under_review')
                                      GROUP BY status""")).all())
    expiring = db.execute(text("""SELECT count(*) FROM dcab.members WHERE status = 'active'
                                  AND valid_until BETWEEN :t AND :t30"""),
                          {"t": today, "t30": today + timedelta(days=30)}).scalar_one()
    by_cat = [{"code": c["code"], "name": c["name"], "count": int(c["count"])} for c in cats]
    p = {s: int(pending.get(s, 0)) for s in PENDING}
    return {"active_members": sum(c["count"] for c in by_cat), "by_category": by_cat,
            "pending_applications": {**p, "total": sum(p.values())}, "expiring_in_30_days": int(expiring)}


def money(db: Session, today: date) -> dict:
    first = rs.month_start(today)
    rev = rs.revenue(db, rs.add_months(first, -7), rs.month_end(first), "month")
    this = rev["periods"][-1]
    pending = db.execute(text("""SELECT count(*) FROM dcab.payments WHERE status = 'pending'
                                 AND (method <> 'sslcommerz' OR note LIKE 'held for review%')""")).scalar_one()
    open_inv = db.execute(text("SELECT count(*) FROM dcab.invoices WHERE status = 'open'")).scalar_one()
    return {"month": this["period"],
            "revenue_this_month": {k: v for k, v in this.items() if k != "period"},
            "last_months": [{"month": r["period"], "net_poisha": r["net_poisha"], "net_display": r["net_display"]}
                            for r in rev["periods"]],
            "payments_pending_verification": int(pending), "open_invoices": int(open_inv)}


def events(db: Session, today: date) -> dict:
    lo, hi = rs.bounds(rs.month_start(today), rs.month_end(today))
    signups = db.execute(text("""SELECT count(*) FROM dcab.event_registrations
                                 WHERE status IN ('confirmed', 'pending_payment')
                                   AND created_at >= :lo AND created_at < :hi"""), {"lo": lo, "hi": hi}).scalar_one()
    nxt = db.execute(text("""SELECT id, slug, title, starts_at, city, mode, capacity, seats_left
                             FROM dcab.event_public_v WHERE status = 'published' AND starts_at > now()
                             ORDER BY starts_at, id LIMIT 3""")).mappings().all()
    return {"month": f"{today:%Y-%m}", "signups_this_month": int(signups), "next_events": [dict(r) for r in nxt]}


def activity(db: Session) -> dict:
    rows = db.execute(text(f"{AUDIT_SELECT} ORDER BY a.occurred_at DESC, a.id DESC LIMIT 5")).mappings().all()
    return {"items": [audit_item(r).model_dump() for r in rows]}


def inbox(db: Session) -> dict:
    n = db.execute(text("SELECT count(*) FROM dcab.contact_messages WHERE status = 'new'")).scalar_one()
    latest = db.execute(text("""SELECT id, name, subject, created_at FROM dcab.contact_messages WHERE status = 'new'
                                ORDER BY created_at DESC, id LIMIT 5""")).mappings().all()
    return {"new_messages": int(n), "latest": [dict(r) for r in latest]}


def build(db: Session, allowed: tuple[str, ...], today: date) -> dict:
    makers = {"members": lambda: members(db, today), "money": lambda: money(db, today),
              "events": lambda: events(db, today), "activity": lambda: activity(db), "inbox": lambda: inbox(db)}
    return {name: makers[name]() for name in ALL if name in allowed}
