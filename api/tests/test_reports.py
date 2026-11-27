"""BE-10 reports (specs/backend/10_reports_assistant.md contract 2), on staging, rolled back. Expected
numbers come from rows the test makes in 2031 (or March 2001 for an ended event), far from the staging
sample data, or from a before/after difference."""
import secrets
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import text

from app.core import cache
from app.core.timeutil import DHAKA
from app.services import report_service as rs


@pytest.fixture(autouse=True)
def _fresh_cache():
    cache.clear()
    yield
    cache.clear()


def at(y, m, d, h=12):
    return datetime(y, m, d, h, tzinfo=DHAKA)


def post_payment(db, *, amount, posted_at, method="cash", purpose="donation"):
    """A posted payment (and its paid invoice) at a chosen time. Returns the payment id."""
    staff = db.execute(text("""INSERT INTO dcab.users (email, full_name, password_hash, role, status)
                               VALUES (:e, 'Test finance', '$argon2id$v=19$m=65536,t=3,p=4$dGVzdHNhbHQ$dGVzdGhhc2g', 'finance', 'active') RETURNING id"""),
                       {"e": f"fin{secrets.token_hex(5)}@test.invalid"}).scalar_one()
    inv = db.execute(text("""INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha)
                             VALUES (:u, :p, 'Test invoice', :t) RETURNING id"""),
                     {"u": staff, "p": purpose, "t": amount}).scalar_one()
    txn = None if method == "cash" else f"T{secrets.token_hex(6)}"
    return db.execute(text("""INSERT INTO dcab.payments (invoice_id, method, amount_poisha, status, external_txn_id,
                                                         verified_by, verified_at, posted_at)
                              VALUES (:i, :m, :a, 'posted', :x, :v, :at, :at) RETURNING id"""),
                      {"i": inv, "m": method, "a": amount, "x": txn, "v": staff, "at": posted_at}).scalar_one()


def refund(db, payment_id, amount, approved_at):
    staff = db.execute(text("SELECT verified_by FROM dcab.payments WHERE id = :p"), {"p": payment_id}).scalar_one()
    db.execute(text("""INSERT INTO dcab.refunds (payment_id, amount_poisha, reason, method, approved_by, approved_at)
                       VALUES (:p, :a, 'refund test', 'cash', :u, :at)"""),
               {"p": payment_id, "a": amount, "u": staff, "at": approved_at})


# --- range and roles -------------------------------------------------------------------------------------------------

def test_range_of_three_years_and_one_day_is_422(client, signed_in):
    _, _, h = signed_in("admin")
    ok = client.get("/v1/admin/reports/applications?from=2031-01-01&to=2034-01-01", headers=h)
    assert ok.status_code == 200
    r = client.get("/v1/admin/reports/applications?from=2031-01-01&to=2034-01-02", headers=h)
    assert r.status_code == 422 and r.json()["error"]["code"] == "bad_date_range"
    r = client.get("/v1/admin/reports/revenue?from=2031-02-01&to=2031-01-01", headers=h)
    assert r.status_code == 422 and r.json()["error"]["code"] == "bad_date_range"


def test_roles(client, signed_in):
    _, _, finance = signed_in("finance")
    _, _, editor = signed_in("content_editor")
    _, _, member = signed_in("member")
    q = "?from=2031-01-01&to=2031-12-31"
    assert client.get(f"/v1/admin/reports/revenue{q}", headers=finance).status_code == 200
    for path in ("engagement", "membership-growth", "applications"):
        assert client.get(f"/v1/admin/reports/{path}{q}", headers=finance).status_code == 403
    assert client.get("/v1/admin/reports/members-by-division", headers=finance).status_code == 403
    assert client.get(f"/v1/admin/reports/engagement{q}", headers=editor).status_code == 200
    assert client.get(f"/v1/admin/reports/revenue{q}", headers=editor).status_code == 403
    assert client.get(f"/v1/admin/reports/revenue.csv{q}", headers=editor).status_code == 403
    assert client.get(f"/v1/admin/reports/revenue{q}", headers=member).status_code == 403
    assert client.get(f"/v1/admin/reports/revenue{q}").status_code == 401


# --- a. membership growth --------------------------------------------------------------------------------------------

def test_membership_growth_months_zeros_and_estimate(client, db, signed_in, make_member):
    make_member("general", joined_on=date(2031, 2, 10))
    make_member("general", joined_on=date(2031, 2, 20))
    make_member("student", joined_on=date(2031, 4, 5))
    renewed = make_member("general", joined_on=date(2031, 2, 10))
    cat = db.execute(text("SELECT id FROM dcab.membership_categories WHERE code = 'general'")).scalar_one()
    db.execute(text("""INSERT INTO dcab.membership_periods (member_id, category_id, period_start, period_end, fee_poisha,
                                                            source, status)
                       VALUES (:m, :c, '2031-04-15', '2032-04-14', 100000, 'renewal', 'active')"""),
               {"m": renewed["member_id"], "c": cat})
    _, _, h = signed_in("admin")
    r = client.get("/v1/admin/reports/membership-growth?from=2031-02-01&to=2031-04-30", headers=h)
    assert r.status_code == 200
    body = r.json()
    months = {m["month"]: m for m in body["months"]}
    assert list(months) == ["2031-02", "2031-03", "2031-04"]
    assert months["2031-02"]["new_members"]["general"] == 3 and months["2031-02"]["new_total"] == 3
    assert months["2031-04"]["new_members"]["student"] == 1 and months["2031-04"]["renewals"] == 1
    march = months["2031-03"]
    assert march["new_total"] == 0 and march["renewals"] == 0 and march["upgrades"] == 0 and march["expiries"] == 0
    assert all(m["active_at_month_end_is_estimate"] is True for m in body["months"]) and "estimate" in body["estimate_note"]
    assert months["2031-04"]["active_at_month_end"] - months["2031-03"]["active_at_month_end"] == 1  # the student


def test_expiries_count_only_past_days(db, make_member):
    make_member("general", joined_on=date(2030, 1, 1), valid_until=date(2031, 5, 10))
    future = rs.membership_growth(db, date(2031, 5, 1), date(2031, 5, 31), today=date(2031, 5, 5))
    past = rs.membership_growth(db, date(2031, 5, 1), date(2031, 5, 31), today=date(2031, 6, 1))
    assert past["months"][0]["expiries"] - future["months"][0]["expiries"] == 1


# --- b. applications -------------------------------------------------------------------------------------------------

def test_applications_counts_and_days(client, db, signed_in):
    cat = db.execute(text("SELECT id FROM dcab.membership_categories WHERE code = 'general'")).scalar_one()
    reviewer, _, _ = signed_in("admin")
    rows = [("approved", 2), ("approved", 4), ("approved", 9), ("rejected", 3), ("under_review", None)]
    for status, days in rows:
        uid, _, _ = signed_in("member")
        sub = at(2031, 7, 1)
        db.execute(text("""INSERT INTO dcab.membership_applications (applicant_user_id, category_id, status, full_name,
                                                                    submitted_at, reviewed_at, reviewed_by_user_id,
                                                                    decision_note, created_at)
                           VALUES (:u, :c, :s, 'Test Applicant', :sub, :rev, :by, :note, :created)"""),
                   {"u": uid, "c": cat, "s": status, "sub": sub,
                    "rev": sub + timedelta(days=days or 1) if status != "under_review" else None,
                    "by": reviewer if status != "under_review" else None,
                    "note": "Not eligible" if status == "rejected" else None, "created": at(2031, 6, 30)})
    _, _, h = signed_in("admin")
    body = client.get("/v1/admin/reports/applications?from=2031-06-01&to=2031-07-31", headers=h).json()
    assert body["by_status"]["approved"] == 3 and body["by_status"]["rejected"] == 1
    assert body["by_status"]["under_review"] == 1 and body["total"] == 5 and body["by_status"]["draft"] == 0
    assert body["approved"] == 3 and body["rejected"] == 1
    assert body["avg_days_to_approval"] == 5.0 and body["median_days_to_approval"] == 4.0


# --- c. revenue ------------------------------------------------------------------------------------------------------

def test_revenue_by_purpose_and_method_matches_finance_daily_v(client, db, signed_in):
    a = post_payment(db, amount=200000, posted_at=at(2031, 3, 5), method="cash", purpose="donation")
    post_payment(db, amount=50000, posted_at=at(2031, 3, 20), method="bank_manual", purpose="other")
    post_payment(db, amount=70000, posted_at=at(2031, 5, 2), method="bank_manual", purpose="donation")
    refund(db, a, 30000, at(2031, 4, 1))
    _, _, h = signed_in("finance")
    body = client.get("/v1/admin/reports/revenue?from=2031-03-01&to=2031-05-31", headers=h).json()
    assert body["totals"]["received_poisha"] == 320000 and body["totals"]["reversed_poisha"] == 30000
    assert body["totals"]["net_poisha"] == 290000 and body["totals"]["net_display"] == "৳2,900"
    periods = {p["period"]: p for p in body["periods"]}
    assert list(periods) == ["2031-03", "2031-04", "2031-05"]
    assert periods["2031-04"]["net_poisha"] == -30000 and periods["2031-04"]["net_display"] == "-৳300"
    purpose = {p["purpose"]: p for p in body["by_purpose"]}
    assert purpose["donation"]["received_poisha"] == 270000 and purpose["donation"]["reversed_poisha"] == 30000
    assert purpose["other"]["net_poisha"] == 50000 and purpose["event_fee"]["net_poisha"] == 0
    method = {m["method"]: m for m in body["by_method"]}
    assert method["cash"]["net_poisha"] == 170000 and method["bank_manual"]["received_poisha"] == 120000
    view = dict(db.execute(text("""SELECT method, sum(amount_poisha) FROM dcab.finance_daily_v
                                   WHERE day BETWEEN '2031-03-01' AND '2031-05-31' GROUP BY method""")).all())
    assert {k: v["received_poisha"] for k, v in method.items() if v["received_poisha"]} == {k: int(v) for k, v in view.items()}
    assert sum(view.values()) == body["totals"]["received_poisha"]


def test_revenue_group_day(client, db, signed_in):
    post_payment(db, amount=10000, posted_at=at(2031, 3, 5, 23))  # 23:00 Dhaka is still 5 March
    _, _, h = signed_in("admin")
    body = client.get("/v1/admin/reports/revenue?from=2031-03-01&to=2031-03-07&group=day", headers=h).json()
    days = [p["period"] for p in body["periods"]]
    assert days == [f"2031-03-0{d}" for d in range(1, 8)]
    assert {p["period"]: p["received_poisha"] for p in body["periods"]}["2031-03-05"] == 10000


# --- d. members by division ------------------------------------------------------------------------------------------

def test_members_by_division_not_set(client, db, signed_in, make_member):
    _, _, h = signed_in("admin")
    before = client.get("/v1/admin/reports/members-by-division", headers=h).json()
    m = make_member("professional")
    db.execute(text("UPDATE dcab.members SET division = NULL WHERE id = :i"), {"i": m["member_id"]})
    cache.clear()
    after = client.get("/v1/admin/reports/members-by-division", headers=h).json()
    b = {r["division"]: r for r in before["divisions"]}
    a = {r["division"]: r for r in after["divisions"]}
    assert list(a)[-1] == "Not set" and a["Not set"]["label"] == "Not set"
    assert a["Not set"]["by_category"]["professional"] - b["Not set"]["by_category"]["professional"] == 1
    assert after["total"] - before["total"] == 1


# --- e. engagement ---------------------------------------------------------------------------------------------------

def test_engagement_attendance_rate(client, db, signed_in, make_event):
    e = make_event(audience="public", starts_in_hours=48)
    regs = []
    for i in range(4):
        regs.append(db.execute(text("""
            INSERT INTO dcab.event_registrations (event_id, guest_name, guest_email, ticket_code, status, fee_poisha,
                                                  confirmed_at)
            VALUES (:e, 'Guest Person', :m, :t, 'confirmed', 0, now()) RETURNING id"""),
            {"e": e["id"], "m": f"g{i}{secrets.token_hex(3)}@test.invalid",
             "t": "".join(secrets.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567") for _ in range(10))}).scalar_one())
    for r in regs[:3]:
        db.execute(text("INSERT INTO dcab.event_attendance (registration_id, method) VALUES (:r, 'manual')"), {"r": r})
    db.execute(text("""UPDATE dcab.events SET starts_at = '2001-03-10 10:00+06', ends_at = '2001-03-10 13:00+06'
                       WHERE id = :e"""), {"e": e["id"]})
    _, _, h = signed_in("content_editor")
    body = client.get("/v1/admin/reports/engagement?from=2001-01-01&to=2001-12-31", headers=h).json()
    assert body["events_held"] == 1 and body["registrations_confirmed"] == 4 and body["attended"] == 3
    assert body["attendance_rate"] == 0.75
    assert set(body["certificates_by_kind"]) == {"membership", "training", "event_attendance"}
    assert set(body["contact_messages_by_status"]) == {"new", "in_progress", "replied", "closed", "spam"}


# --- CSV -------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("path,header", [
    ("membership-growth.csv?from=2031-01-01&to=2031-03-31", "month,new_"),
    ("applications.csv?from=2031-01-01&to=2031-03-31", "metric,value"),
    ("revenue.csv?from=2031-01-01&to=2031-03-31", "section,key,received_taka,reversed_taka,net_taka"),
    ("members-by-division.csv", "division,"),
    ("engagement.csv?from=2031-01-01&to=2031-03-31", "metric,value"),
])
def test_each_csv_has_header_and_audit(client, db, signed_in, path, header):
    uid, _, h = signed_in("admin")
    r = client.get(f"/v1/admin/reports/{path}", headers=h)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.text.splitlines()[0].startswith(header) and len(r.text.splitlines()) > 1
    name = path.split(".csv")[0]
    audit = db.execute(text("""SELECT details FROM dcab.audit_logs WHERE action = 'report.exported'
                               AND actor_user_id = :u"""), {"u": uid}).scalars().all()
    assert len(audit) == 1 and audit[0]["report"] == name


def test_finance_exports_revenue_not_engagement(client, db, signed_in):
    post_payment(db, amount=12345, posted_at=at(2031, 1, 15))
    uid, _, h = signed_in("finance")
    r = client.get("/v1/admin/reports/revenue.csv?from=2031-01-01&to=2031-01-31", headers=h)
    assert r.status_code == 200 and "123.45" in r.text
    assert "total,total,123.45,0.00,123.45" in r.text
    assert client.get("/v1/admin/reports/engagement.csv?from=2031-01-01&to=2031-01-31", headers=h).status_code == 403
    assert db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE action = 'report.exported' AND actor_user_id = :u"),
                      {"u": uid}).scalar_one() == 1
