"""Admin reports (specs/backend/10_reports_assistant.md contract 2; plans/backend/10_reports_assistant_plan.md
section 2). Read-only. Dates are Asia/Dhaka dates, `to` inclusive, at most 3 years apart; every month or
day in the range is present (zeros when empty) so charts have no gaps. Money is integer poisha with a
*_display text; received money follows the finance_daily_v rule exactly (posted payments by Dhaka day of
posted_at), reversed money is refunds by Dhaka day of approved_at."""
import csv
import io
from datetime import date, datetime, time, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..core.money import format_taka
from ..core.timeutil import DHAKA

MAX_YEARS = 3
CATEGORY_SQL = "SELECT code, name FROM dcab.membership_categories ORDER BY sort_order, code"
APPLICATION_STATUSES = ("draft", "submitted", "correction_requested", "eligibility_failed", "payment_pending",
                        "under_review", "approved", "rejected", "withdrawn")
PURPOSES = ("application_fee", "membership_fee", "renewal_fee", "upgrade_fee", "event_fee", "training_fee",
            "donation", "other")
METHODS = ("sslcommerz", "bkash_manual", "nagad_manual", "rocket_manual", "bank_manual", "cash")
DIVISIONS = ("dhaka", "chattogram", "rajshahi", "khulna", "barishal", "sylhet", "rangpur", "mymensingh")
NOT_SET = "Not set"
CERTIFICATE_KINDS = ("membership", "training", "event_attendance")
CONTACT_STATUSES = ("new", "in_progress", "replied", "closed", "spam")
ESTIMATE_NOTE = ("active_at_month_end is an estimate: past status changes are not stored, so it counts members "
                 "who had joined, were not terminated and whose membership had not ended by the month end.")


# --- helpers -------------------------------------------------------------------------------------------------------

def add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 February
        return d.replace(year=d.year + years, day=28)


def check_range(start: date, end: date) -> None:
    if start > end or end > add_years(start, MAX_YEARS):
        raise AppError("bad_date_range", "Choose a start date on or before the end date, at most 3 years apart.", 422,
                       {"from": str(start), "to": str(end), "max_years": MAX_YEARS})


def bounds(start: date, end: date) -> tuple[datetime, datetime]:
    """[start 00:00 Dhaka, end + 1 day 00:00 Dhaka)."""
    return (datetime.combine(start, time.min, tzinfo=DHAKA),
            datetime.combine(end + timedelta(days=1), time.min, tzinfo=DHAKA))


def month_start(d: date) -> date:
    return date(d.year, d.month, 1)


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


def month_end(m: date) -> date:
    return add_months(m, 1) - timedelta(days=1)


def months(start: date, end: date) -> list[date]:
    out, m = [], month_start(start)
    while m <= end:
        out.append(m)
        m = add_months(m, 1)
    return out


def signed_display(poisha: int) -> str:
    return ("-" if poisha < 0 else "") + format_taka(abs(int(poisha)))


def taka_text(poisha: int) -> str:
    """CSV money: taka with two decimals, '-' for negative."""
    p = abs(int(poisha))
    return ("-" if poisha < 0 else "") + f"{p // 100}.{p % 100:02d}"


def money(prefix: str, poisha: int) -> dict:
    return {f"{prefix}_poisha": int(poisha), f"{prefix}_display": signed_display(int(poisha))}


def _key(m: date) -> str:
    return f"{m:%Y-%m}"


def _categories(db: Session) -> list[dict]:
    return [dict(r) for r in db.execute(text(CATEGORY_SQL)).mappings()]


# --- a. membership growth --------------------------------------------------------------------------------------------

def membership_growth(db: Session, start: date, end: date, today: date) -> dict:
    check_range(start, end)
    ms = months(start, end)
    cats = _categories(db)
    p = {"a": start, "b": end}
    new = {}
    for r in db.execute(text("""SELECT date_trunc('month', m.joined_on)::date AS month, c.code, count(*) AS n
                                FROM dcab.members m JOIN dcab.membership_categories c ON c.id = m.category_id
                                WHERE m.joined_on BETWEEN :a AND :b GROUP BY 1, 2"""), p).mappings():
        new[(r["month"], r["code"])] = r["n"]
    renewals = dict(db.execute(text("""SELECT date_trunc('month', period_start)::date, count(*)
                                       FROM dcab.membership_periods
                                       WHERE source = 'renewal' AND status = 'active'
                                         AND period_start BETWEEN :a AND :b GROUP BY 1"""), p).all())
    upgrades = dict(db.execute(text("""SELECT date_trunc('month', period_start)::date, count(*)
                                       FROM dcab.membership_periods
                                       WHERE source = 'upgrade' AND status <> 'cancelled'
                                         AND period_start BETWEEN :a AND :b GROUP BY 1"""), p).all())
    last_past = min(end, today - timedelta(days=1))  # an expiry "fell" only once the day has passed
    expiries = {}
    if last_past >= start:
        expiries = dict(db.execute(text("""SELECT date_trunc('month', valid_until)::date, count(*) FROM dcab.members
                                           WHERE valid_until BETWEEN :a AND :e GROUP BY 1"""),
                                   {"a": start, "e": last_past}).all())
    active = dict(db.execute(text("""
        SELECT me.month, count(m.id)
        FROM unnest(CAST(:months AS date[])) AS me(month)
        LEFT JOIN dcab.members m
          ON m.joined_on <= (me.month + interval '1 month' - interval '1 day')::date
         AND (m.terminated_at IS NULL
              OR m.terminated_at >= ((me.month + interval '1 month')::timestamp AT TIME ZONE 'Asia/Dhaka'))
         AND (m.valid_until IS NULL OR m.valid_until >= (me.month + interval '1 month' - interval '1 day')::date)
        GROUP BY me.month"""), {"months": ms}).all())
    rows = []
    for m in ms:
        by_cat = {c["code"]: int(new.get((m, c["code"]), 0)) for c in cats}
        rows.append({"month": _key(m), "new_members": by_cat, "new_total": sum(by_cat.values()),
                     "renewals": int(renewals.get(m, 0)), "upgrades": int(upgrades.get(m, 0)),
                     "expiries": int(expiries.get(m, 0)), "active_at_month_end": int(active.get(m, 0)),
                     "active_at_month_end_is_estimate": True})
    return {"from": start, "to": end, "categories": cats, "months": rows, "estimate_note": ESTIMATE_NOTE}


# --- b. applications -------------------------------------------------------------------------------------------------

def applications(db: Session, start: date, end: date) -> dict:
    check_range(start, end)
    lo, hi = bounds(start, end)
    p = {"lo": lo, "hi": hi}
    counts = dict(db.execute(text("""SELECT status, count(*) FROM dcab.membership_applications
                                     WHERE created_at >= :lo AND created_at < :hi GROUP BY status"""), p).all())
    st = db.execute(text("""
        SELECT count(*) AS n, avg(days) AS avg_days,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY days) AS median_days
        FROM (SELECT extract(epoch FROM reviewed_at - submitted_at) / 86400.0 AS days
              FROM dcab.membership_applications
              WHERE status = 'approved' AND created_at >= :lo AND created_at < :hi
                AND submitted_at IS NOT NULL AND reviewed_at IS NOT NULL) x"""), p).mappings().one()
    by_status = {s: int(counts.get(s, 0)) for s in APPLICATION_STATUSES}

    def r1(v):
        return None if v is None else round(float(v), 1)
    return {"from": start, "to": end, "by_status": by_status, "total": sum(by_status.values()),
            "approved": by_status["approved"], "rejected": by_status["rejected"],
            "avg_days_to_approval": r1(st["avg_days"]), "median_days_to_approval": r1(st["median_days"])}


# --- c. revenue ------------------------------------------------------------------------------------------------------

def revenue(db: Session, start: date, end: date, group: str = "month") -> dict:
    check_range(start, end)
    lo, hi = bounds(start, end)
    received = db.execute(text("""
        SELECT (p.posted_at AT TIME ZONE 'Asia/Dhaka')::date AS day, p.method, i.purpose,
               sum(p.amount_poisha)::bigint AS amount
        FROM dcab.payments p JOIN dcab.invoices i ON i.id = p.invoice_id
        WHERE p.status = 'posted' AND (p.posted_at AT TIME ZONE 'Asia/Dhaka')::date BETWEEN :a AND :b
        GROUP BY 1, 2, 3"""), {"a": start, "b": end}).mappings().all()
    reversed_ = db.execute(text("""
        SELECT (f.approved_at AT TIME ZONE 'Asia/Dhaka')::date AS day, p.method, i.purpose,
               sum(f.amount_poisha)::bigint AS amount
        FROM dcab.refunds f JOIN dcab.payments p ON p.id = f.payment_id JOIN dcab.invoices i ON i.id = p.invoice_id
        WHERE f.approved_at >= :lo AND f.approved_at < :hi
        GROUP BY 1, 2, 3"""), {"lo": lo, "hi": hi}).mappings().all()
    if group == "day":
        keys = [start + timedelta(days=n) for n in range((end - start).days + 1)]

        def bucket(d):
            return d
    else:
        keys = months(start, end)

        def bucket(d):
            return month_start(d)
    per = {k: [0, 0] for k in keys}
    purpose = {k: [0, 0] for k in PURPOSES}
    method = {k: [0, 0] for k in METHODS}
    total = [0, 0]
    for idx, rows in ((0, received), (1, reversed_)):
        for r in rows:
            amt = int(r["amount"])
            per[bucket(r["day"])][idx] += amt
            purpose.setdefault(r["purpose"], [0, 0])[idx] += amt
            method.setdefault(r["method"], [0, 0])[idx] += amt
            total[idx] += amt

    def line(rec, extra):
        rec_, rev = rec
        return {**extra, **money("received", rec_), **money("reversed", rev), **money("net", rec_ - rev)}
    return {"from": start, "to": end, "group": group,
            "totals": line(total, {}),
            "periods": [line(per[k], {"period": str(k) if group == "day" else _key(k)}) for k in keys],
            "by_purpose": [line(v, {"purpose": k}) for k, v in purpose.items()],
            "by_method": [line(v, {"method": k}) for k, v in method.items()]}


# --- d. members by division ------------------------------------------------------------------------------------------

def members_by_division(db: Session) -> dict:
    cats = _categories(db)
    counts = {}
    for r in db.execute(text("""SELECT COALESCE(m.division, :ns) AS division, c.code, count(*) AS n
                                FROM dcab.members m JOIN dcab.membership_categories c ON c.id = m.category_id
                                WHERE m.status = 'active' GROUP BY 1, 2"""), {"ns": NOT_SET}).mappings():
        counts[(r["division"], r["code"])] = int(r["n"])
    rows = []
    for d in DIVISIONS + (NOT_SET,):
        by_cat = {c["code"]: counts.get((d, c["code"]), 0) for c in cats}
        rows.append({"division": d, "label": d.capitalize() if d != NOT_SET else NOT_SET, "by_category": by_cat,
                     "total": sum(by_cat.values())})
    totals = {c["code"]: sum(r["by_category"][c["code"]] for r in rows) for c in cats}
    return {"categories": cats, "divisions": rows, "totals": totals, "total": sum(totals.values())}


# --- e. engagement ---------------------------------------------------------------------------------------------------

def engagement(db: Session, start: date, end: date) -> dict:
    check_range(start, end)
    lo, hi = bounds(start, end)
    p = {"lo": lo, "hi": hi, "a": start, "b": end}
    ev = db.execute(text("""
        WITH held AS (SELECT id FROM dcab.events
                      WHERE status IN ('published', 'completed') AND ends_at >= :lo AND ends_at < :hi
                        AND ends_at < now())
        SELECT (SELECT count(*) FROM held) AS events_held,
               count(r.id) FILTER (WHERE r.status = 'confirmed') AS confirmed,
               count(a.id) FILTER (WHERE r.status = 'confirmed') AS attended
        FROM held h JOIN dcab.event_registrations r ON r.event_id = h.id
        LEFT JOIN dcab.event_attendance a ON a.registration_id = r.id"""), p).mappings().one()
    held = int(ev["events_held"])
    tr = db.execute(text("""
        SELECT count(*) FILTER (WHERE enrolled_at >= :lo AND enrolled_at < :hi) AS enrolments,
               count(*) FILTER (WHERE status = 'completed' AND completed_at >= :lo AND completed_at < :hi) AS completions,
               COALESCE(sum(cpd_points_awarded) FILTER (WHERE status = 'completed' AND completed_at >= :lo
                                                          AND completed_at < :hi), 0) AS cpd
        FROM dcab.training_enrolments
        WHERE (enrolled_at >= :lo AND enrolled_at < :hi) OR (completed_at >= :lo AND completed_at < :hi)"""),
                    p).mappings().one()
    certs = dict(db.execute(text("""SELECT kind, count(*) FROM dcab.certificates WHERE issued_on BETWEEN :a AND :b
                                    GROUP BY kind"""), p).all())
    contact = dict(db.execute(text("""SELECT status, count(*) FROM dcab.contact_messages
                                      WHERE created_at >= :lo AND created_at < :hi GROUP BY status"""), p).all())
    notes = db.execute(text("""SELECT count(*) AS sent, count(read_at) AS read FROM dcab.notifications
                               WHERE created_at >= :lo AND created_at < :hi"""), p).mappings().one()
    confirmed, attended = int(ev["confirmed"]), int(ev["attended"])
    sent, read = int(notes["sent"]), int(notes["read"])
    return {"from": start, "to": end,
            "events_held": held, "registrations_confirmed": confirmed, "attended": attended,
            "attendance_rate": round(attended / confirmed, 2) if confirmed else None,
            "training_enrolments": int(tr["enrolments"]), "training_completions": int(tr["completions"]),
            "cpd_points_awarded": int(tr["cpd"]),
            "certificates_by_kind": {k: int(certs.get(k, 0)) for k in CERTIFICATE_KINDS},
            "contact_messages_by_status": {k: int(contact.get(k, 0)) for k in CONTACT_STATUSES},
            "notifications_sent": sent, "notifications_read": read,
            "notification_read_rate": round(read / sent, 2) if sent else None}


# --- CSV -------------------------------------------------------------------------------------------------------------

def to_csv(name: str, data: dict) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    if name == "membership-growth":
        codes = [c["code"] for c in data["categories"]]
        w.writerow(["month"] + [f"new_{c}" for c in codes] +
                   ["new_total", "renewals", "upgrades", "expiries", "active_at_month_end_estimate"])
        for m in data["months"]:
            w.writerow([m["month"]] + [m["new_members"][c] for c in codes] +
                       [m["new_total"], m["renewals"], m["upgrades"], m["expiries"], m["active_at_month_end"]])
    elif name == "applications":
        w.writerow(["metric", "value"])
        for s, n in data["by_status"].items():
            w.writerow([f"status_{s}", n])
        for k in ("total", "approved", "rejected", "avg_days_to_approval", "median_days_to_approval"):
            w.writerow([k, "" if data[k] is None else data[k]])
    elif name == "revenue":
        w.writerow(["section", "key", "received_taka", "reversed_taka", "net_taka"])

        def row(section, key, r):
            w.writerow([section, key, taka_text(r["received_poisha"]), taka_text(r["reversed_poisha"]),
                        taka_text(r["net_poisha"])])
        for r in data["periods"]:
            row(data["group"], r["period"], r)
        for r in data["by_purpose"]:
            row("purpose", r["purpose"], r)
        for r in data["by_method"]:
            row("method", r["method"], r)
        row("total", "total", data["totals"])
    elif name == "members-by-division":
        codes = [c["code"] for c in data["categories"]]
        w.writerow(["division"] + codes + ["total"])
        for r in data["divisions"]:
            w.writerow([r["label"]] + [r["by_category"][c] for c in codes] + [r["total"]])
        w.writerow(["Total"] + [data["totals"][c] for c in codes] + [data["total"]])
    elif name == "engagement":
        w.writerow(["metric", "value"])
        for k, v in data.items():
            if k in ("from", "to"):
                continue
            if isinstance(v, dict):
                for kk, vv in v.items():
                    w.writerow([f"{k}.{kk}", vv])
            else:
                w.writerow([k, "" if v is None else v])
    else:
        raise ValueError(name)
    return out.getvalue()
