"""DB-20 registration with or without payment (specs/db/20_registration_payment.md), rolled back."""
from sqlalchemy import text

from test_applications_admin import submitted
from test_applications_applicant import complete, create
from test_approval import pay


def _free(db, code="general"):
    db.execute(text("UPDATE dcab.membership_categories SET payment_required = false WHERE code = :c"), {"c": code})


def test_admin_switches_payment_per_type(client, db, signed_in):
    _, _, admin_h = signed_in("admin")
    cid, fee = db.execute(text("SELECT id, fee_poisha FROM dcab.membership_categories WHERE code = 'general'")).one()
    r = client.patch(f"/v1/admin/membership-categories/{cid}", json={"payment_required": False}, headers=admin_h)
    assert r.status_code == 200, r.text
    assert r.json()["payment_required"] is False and r.json()["fee_display"] == "Free registration"
    assert r.json()["fee_poisha"] == fee  # the amount is kept for later
    details = db.execute(text("""SELECT details FROM dcab.audit_logs WHERE action = 'membership.category_updated'
                                 AND entity_id = :c ORDER BY created_at DESC LIMIT 1"""), {"c": cid}).scalar_one()
    assert details["payment_required"] is False
    pub = {c["code"]: c for c in client.get("/v1/membership/categories").json()}
    assert pub["general"]["fee_poisha"] == 0 and pub["general"]["fee_display"] == "Free registration"
    r = client.patch(f"/v1/admin/membership-categories/{cid}", json={"payment_required": True}, headers=admin_h)
    assert r.json()["payment_required"] is True and r.json()["fee_poisha"] == fee
    _, _, member_h = signed_in("member")
    r = client.patch(f"/v1/admin/membership-categories/{cid}", json={"payment_required": False}, headers=member_h)
    assert r.status_code == 403


def test_free_type_goes_to_review_without_invoice(client, db, signed_in):
    _, _, admin_h = signed_in("admin")
    _free(db)
    _, _, a = submitted(client, signed_in)
    assert a["status"] == "under_review" and a["fee_poisha"] == 0 and a["invoice"] is None
    assert a["fee_display"] == "No payment needed"
    r = client.post(f"/v1/admin/applications/{a['id']}/approve", json={}, headers=admin_h)
    assert r.status_code == 200, r.text
    period_fee = db.execute(text("SELECT fee_poisha FROM dcab.membership_periods WHERE member_id = :m"),
                            {"m": r.json()["member"]["id"]}).scalar_one()
    assert period_fee == 0


def test_draft_follows_switch_at_submit(client, db, signed_in):
    _, _, h = signed_in("member")
    a = create(client, h)
    assert a["fee_poisha"] > 0
    _free(db)
    complete(client, h, a["id"])
    r = client.post(f"/v1/applications/{a['id']}/submit", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "under_review" and r.json()["fee_poisha"] == 0 and r.json()["invoice"] is None


def test_paying_type_still_needs_payment(client, signed_in):
    _, _, admin_h = signed_in("admin")
    _, _, a = submitted(client, signed_in)
    assert a["status"] == "payment_pending" and a["fee_poisha"] > 0
    r = client.post(f"/v1/admin/applications/{a['id']}/approve", json={}, headers=admin_h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_ready"


def test_approve_without_payment(client, db, signed_in):
    _, _, admin_h = signed_in("admin")
    _, _, a = submitted(client, signed_in)
    fee = a["fee_poisha"]
    r = client.post(f"/v1/admin/applications/{a['id']}/approve", json={"waive_fee": True}, headers=admin_h)
    assert r.status_code == 200, r.text
    assert r.json()["application"]["status"] == "approved" and r.json()["application"]["fee_poisha"] == 0
    inv = db.execute(text("SELECT status, cancel_reason FROM dcab.invoices WHERE application_id = :a"),
                     {"a": a["id"]}).one()
    assert tuple(inv) == ("cancelled", "fee waived by admin")
    details = db.execute(text("""SELECT details FROM dcab.audit_logs WHERE action = 'application.fee_waived'
                                 AND entity_id = :a"""), {"a": a["id"]}).scalar_one()
    assert details["fee_poisha"] == fee and details["from_status"] == "payment_pending"
    period_fee = db.execute(text("SELECT fee_poisha FROM dcab.membership_periods WHERE member_id = :m"),
                            {"m": r.json()["member"]["id"]}).scalar_one()
    assert period_fee == 0


def test_paid_fee_is_never_waived(client, db, signed_in):
    aid, _, admin_h = signed_in("admin")
    _, _, a = submitted(client, signed_in)
    pay(db, a["id"], aid)
    r = client.post(f"/v1/admin/applications/{a['id']}/approve", json={"waive_fee": True}, headers=admin_h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_ready"
    assert db.execute(text("SELECT status FROM dcab.invoices WHERE application_id = :a AND status = 'paid'"),
                      {"a": a["id"]}).scalar_one() == "paid"
