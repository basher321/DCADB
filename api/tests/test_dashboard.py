"""BE-10 admin dashboard (specs/backend/10_reports_assistant.md contract 1), on staging, rolled back.
Money for "this month" is checked through the service with a fixed far-future today (June 2031), so the
staging sample payments cannot change the expected numbers."""
import secrets
from datetime import date, datetime

import pytest
from sqlalchemy import text

from app.core import cache
from app.core.permissions import defaults
from app.core.timeutil import DHAKA
from app.services import dashboard_service

ALL = {"members", "money", "events", "activity", "inbox"}


@pytest.fixture(autouse=True)
def _fresh_cache():
    cache.clear()
    yield
    cache.clear()


def _post(db, amount, posted_at):
    staff = db.execute(text("""INSERT INTO dcab.users (email, full_name, password_hash, role, status)
                               VALUES (:e, 'Test finance', '$argon2id$v=19$m=65536,t=3,p=4$dGVzdHNhbHQ$dGVzdGhhc2g', 'finance', 'active') RETURNING id"""),
                       {"e": f"fin{secrets.token_hex(5)}@test.invalid"}).scalar_one()
    inv = db.execute(text("""INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha)
                             VALUES (:u, 'donation', 'Test invoice', :t) RETURNING id"""),
                     {"u": staff, "t": amount}).scalar_one()
    pid = db.execute(text("""INSERT INTO dcab.payments (invoice_id, method, amount_poisha, status, verified_by,
                                                        verified_at, posted_at)
                             VALUES (:i, 'cash', :a, 'posted', :v, :at, :at) RETURNING id"""),
                     {"i": inv, "a": amount, "v": staff, "at": posted_at}).scalar_one()
    return pid, staff


def test_admin_gets_all_five_sections(client, signed_in):
    for role in ("admin", "super_admin"):
        _, _, h = signed_in(role)
        r = client.get("/v1/admin/dashboard", headers=h)
        assert r.status_code == 200 and set(r.json()) == ALL, role
    body = r.json()
    assert len(body["money"]["last_months"]) == 8 and body["money"]["revenue_this_month"]["net_display"].count("৳") == 1
    assert len(body["activity"]["items"]) <= 5 and len(body["events"]["next_events"]) <= 3
    assert body["members"]["active_members"] == sum(c["count"] for c in body["members"]["by_category"])


def test_sections_by_role(client, signed_in):
    _, _, finance = signed_in("finance")
    assert set(client.get("/v1/admin/dashboard", headers=finance).json()) == {"members", "money"}
    _, _, editor = signed_in("content_editor")
    body = client.get("/v1/admin/dashboard", headers=editor).json()
    assert set(body) == {"members", "events", "inbox"} and "money" not in body
    _, _, member = signed_in("member")
    assert client.get("/v1/admin/dashboard", headers=member).status_code == 403
    assert client.get("/v1/admin/dashboard").status_code == 401


def test_revenue_this_month_is_posted_minus_reversed(db):
    today = date(2031, 6, 15)
    a, staff = _post(db, 300000, datetime(2031, 6, 2, 10, tzinfo=DHAKA))
    _post(db, 120000, datetime(2031, 6, 14, 22, tzinfo=DHAKA))
    _post(db, 99900, datetime(2031, 5, 31, 23, tzinfo=DHAKA))  # last month
    db.execute(text("""INSERT INTO dcab.refunds (payment_id, amount_poisha, reason, method, approved_by, approved_at)
                       VALUES (:p, 50000, 'refund test', 'cash', :u, '2031-06-10 12:00+06')"""), {"p": a, "u": staff})
    money = dashboard_service.build(db, dashboard_service.sections(defaults("finance")), today)["money"]
    assert money["month"] == "2031-06"
    m = money["revenue_this_month"]
    assert (m["received_poisha"], m["reversed_poisha"], m["net_poisha"]) == (420000, 50000, 370000)
    assert m["net_display"] == "৳3,700"
    months = {x["month"]: x["net_poisha"] for x in money["last_months"]}
    assert list(months)[0] == "2030-11" and list(months)[-1] == "2031-06"
    assert months["2031-05"] == 99900 and months["2031-06"] == 370000


def test_members_section_counts(db, make_member):
    today = date(2098, 1, 1)  # no sample member ends near this day
    before = dashboard_service.build(db, dashboard_service.sections(defaults("admin")), today)["members"]
    make_member("general", valid_until=date(2098, 1, 20))
    after = dashboard_service.build(db, dashboard_service.sections(defaults("admin")), today)["members"]
    assert after["active_members"] - before["active_members"] == 1
    assert after["expiring_in_30_days"] - before["expiring_in_30_days"] == 1
    assert set(after["pending_applications"]) == {"submitted", "payment_pending", "under_review", "total"}


def test_dashboard_is_cached_per_role(client, db, signed_in):
    _, _, h = signed_in("content_editor")
    first = client.get("/v1/admin/dashboard", headers=h).json()["inbox"]["new_messages"]
    db.execute(text("""INSERT INTO dcab.contact_messages (name, email, subject, message)
                       VALUES ('Test Person', 'cache@test.invalid', 'Cache check', 'Hello there')"""))
    assert client.get("/v1/admin/dashboard", headers=h).json()["inbox"]["new_messages"] == first  # 60 s cache
    _, _, admin = signed_in("admin")
    assert client.get("/v1/admin/dashboard", headers=admin).json()["inbox"]["new_messages"] == first + 1
