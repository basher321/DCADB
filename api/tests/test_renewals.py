"""BE-05 validity rule and renewals (rolled back)."""
from datetime import date, timedelta

from sqlalchemy import text

from app.core.numbers import dhaka_today
from app.services import renewal_service
from app.services.validity import next_renewal_period, period_end_for


def pay_invoice(db, invoice_id, verifier_id):
    """A posted payment is the only way the database lets an invoice become paid (DB-05)."""
    total = db.execute(text("SELECT total_poisha FROM dcab.invoices WHERE id = :i"), {"i": invoice_id}).scalar_one()
    pid = db.execute(text("INSERT INTO dcab.payments (invoice_id, method, amount_poisha) VALUES (:i, 'cash', :t) "
                          "RETURNING id"), {"i": invoice_id, "t": total}).scalar_one()
    db.execute(text("UPDATE dcab.payments SET status = 'posted', verified_by = :v, verified_at = now(), "
                    "posted_at = now() WHERE id = :p"), {"v": verifier_id, "p": pid})


def test_validity_rule():
    assert period_end_for(date(2026, 3, 10)) == date(2026, 12, 31)
    assert period_end_for(date(2026, 10, 1)) == date(2027, 12, 31)
    assert next_renewal_period(date(2026, 12, 31), date(2026, 12, 1)) == (date(2027, 1, 1), date(2027, 12, 31))
    assert next_renewal_period(date(2026, 12, 31), date(2026, 12, 31)) == (date(2027, 1, 1), date(2027, 12, 31))
    assert next_renewal_period(date(2026, 3, 1), date(2026, 3, 11)) == (date(2026, 3, 11), date(2026, 12, 31))
    assert next_renewal_period(date(2026, 3, 1), date(2026, 11, 2)) == (date(2026, 11, 2), date(2027, 12, 31))


def test_life_and_too_early_and_too_late(client, make_member):
    life = make_member("life")
    r = client.post("/v1/me/membership/renew", headers=life["headers"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_renewable"
    early = make_member(valid_until=dhaka_today() + timedelta(days=120))
    r = client.post("/v1/me/membership/renew", headers=early["headers"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "too_early"
    assert client.get("/v1/me/membership", headers=early["headers"]).json()["renewal"]["allowed"] is False
    late = make_member(valid_until=dhaka_today() - timedelta(days=400), status="expired")
    r = client.post("/v1/me/membership/renew", headers=late["headers"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "must_reapply"


def test_renew_30_days_before(client, db, make_member):
    vu = dhaka_today() + timedelta(days=30)
    m = make_member(valid_until=vu)
    state = client.get("/v1/me/membership", headers=m["headers"]).json()["renewal"]
    start, end = next_renewal_period(vu, dhaka_today())
    assert state["allowed"] and state["next_period_start"] == str(start)
    fee = db.execute(text("SELECT fee_poisha FROM dcab.membership_categories WHERE code = 'general'")).scalar_one()
    r = client.post("/v1/me/membership/renew", headers=m["headers"])
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["period"]["period_start"] == str(start) and out["period"]["period_end"] == str(end)
    assert out["period"]["status"] == "pending_payment" and out["period"]["source"] == "renewal"
    assert out["invoice"]["purpose"] == "renewal_fee" and out["invoice"]["total_poisha"] == fee
    again = client.post("/v1/me/membership/renew", headers=m["headers"])
    assert again.status_code == 200 and again.json() == out
    assert db.execute(text("SELECT count(*) FROM dcab.invoices WHERE member_id = :m"),
                      {"m": m["member_id"]}).scalar_one() == 1
    assert db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE entity_id = :m AND action = "
                           "'membership.renewal_started'"), {"m": m["member_id"]}).scalar_one() == 1


def test_renew_after_expiry_then_paid(client, db, make_member, signed_in):
    finance_id, _, _ = signed_in("finance")
    m = make_member(valid_until=dhaka_today() - timedelta(days=10), status="expired")
    out = client.post("/v1/me/membership/renew", headers=m["headers"]).json()
    assert out["period"]["period_start"] == str(dhaka_today())
    assert out["period"]["period_end"] == str(period_end_for(dhaka_today()))
    assert renewal_service.mark_renewal_paid(db, out["period"]["id"]) is False  # not paid yet
    pay_invoice(db, out["invoice"]["id"], finance_id)
    assert renewal_service.mark_renewal_paid(db, out["period"]["id"]) is True
    row = db.execute(text("SELECT status, valid_until FROM dcab.members WHERE id = :m"), {"m": m["member_id"]}).one()
    assert row.status == "active" and str(row.valid_until) == out["period"]["period_end"]
    card = db.execute(text("SELECT valid_until FROM dcab.member_id_cards WHERE member_id = :m"),
                      {"m": m["member_id"]}).scalar_one()
    assert str(card) == out["period"]["period_end"]
    audits = db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE entity_id = :m AND action = "
                             "'membership.renewed'"), {"m": m["member_id"]}).scalar_one()
    assert audits == 1
    assert renewal_service.mark_renewal_paid(db, out["period"]["id"]) is False  # idempotent
    assert db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE entity_id = :m AND action = "
                           "'membership.renewed'"), {"m": m["member_id"]}).scalar_one() == 1
