"""BE-05 upgrades (rolled back)."""
from sqlalchemy import text

from app.core.numbers import dhaka_today
from app.services import upgrade_service
from app.services.validity import period_end_for
from test_renewals import pay_invoice


def _request(client, m, code):
    return client.post("/v1/me/membership/upgrade", json={"to_category_code": code, "note": "Please"},
                       headers=m["headers"])


def test_request_rules(client, db, make_member):
    m = make_member("general")
    opts = [o["code"] for o in client.get("/v1/me/membership", headers=m["headers"]).json()["upgrade"]["options"]]
    assert "professional" in opts and "life" in opts and "student" not in opts
    r = _request(client, m, "professional")
    assert r.status_code == 201 and r.json()["status"] == "requested"
    r = _request(client, m, "life")
    assert r.status_code == 409 and r.json()["error"]["code"] == "request_exists"
    life = make_member("life")
    for code in ("general", "professional", "student", "life", "gold"):
        r = _request(client, life, code)
        assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_upgrade", code
    assert db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE entity_id = :m AND action = "
                           "'membership.upgrade_requested'"), {"m": m["member_id"]}).scalar_one() == 1


def test_approve_pay_and_category_changes(client, db, make_member, signed_in):
    aid, _, admin_h = signed_in("admin")
    m = make_member("general")
    rid = _request(client, m, "professional").json()["id"]
    r = client.post(f"/v1/admin/change-requests/{rid}/approve", headers=admin_h)
    assert r.status_code == 200 and r.json()["status"] == "approved"
    inv = r.json()["invoice"]
    fee = db.execute(text("SELECT fee_poisha FROM dcab.membership_categories WHERE code = 'professional'")).scalar_one()
    assert inv["purpose"] == "upgrade_fee" and inv["status"] == "open" and inv["total_poisha"] == fee
    assert db.execute(text("SELECT count(*) FROM dcab.outbound_messages WHERE user_id = :u AND template = "
                           "'membership.upgrade_approved'"), {"u": m["user_id"]}).scalar_one() == 1
    cat = db.execute(text("SELECT c.code FROM dcab.members m JOIN dcab.membership_categories c ON c.id = m.category_id "
                          "WHERE m.id = :m"), {"m": m["member_id"]}).scalar_one()
    assert cat == "general"  # unchanged until paid

    assert upgrade_service.mark_upgrade_paid(db, rid) is False
    pay_invoice(db, inv["id"], aid)
    assert upgrade_service.mark_upgrade_paid(db, rid) is True
    row = db.execute(text("""SELECT c.code, m.valid_until FROM dcab.members m
                             JOIN dcab.membership_categories c ON c.id = m.category_id WHERE m.id = :m"""),
                     {"m": m["member_id"]}).one()
    assert row.code == "professional" and row.valid_until == period_end_for(dhaka_today())
    assert db.execute(text("SELECT count(*) FROM dcab.membership_periods WHERE member_id = :m AND source = 'upgrade' "
                           "AND status = 'active'"), {"m": m["member_id"]}).scalar_one() == 1
    assert upgrade_service.mark_upgrade_paid(db, rid) is False  # idempotent


def test_upgrade_to_life_has_no_end(client, db, make_member, signed_in):
    aid, _, admin_h = signed_in("admin")
    m = make_member("professional")
    rid = _request(client, m, "life").json()["id"]
    inv = client.post(f"/v1/admin/change-requests/{rid}/approve", headers=admin_h).json()["invoice"]
    pay_invoice(db, inv["id"], aid)
    assert upgrade_service.mark_upgrade_paid(db, rid) is True
    assert db.execute(text("SELECT valid_until FROM dcab.members WHERE id = :m"),
                      {"m": m["member_id"]}).scalar_one() is None


def test_cancel_and_reject(client, db, make_member, signed_in):
    _, _, admin_h = signed_in("admin")
    m = make_member("general")
    rid = _request(client, m, "professional").json()["id"]
    client.post(f"/v1/admin/change-requests/{rid}/approve", headers=admin_h)
    r = client.post("/v1/me/membership/upgrade/cancel", headers=m["headers"])
    assert r.status_code == 200
    inv = db.execute(text("SELECT status FROM dcab.invoices WHERE change_request_id = :r"), {"r": rid}).scalar_one()
    assert inv == "cancelled"
    assert db.execute(text("SELECT status FROM dcab.membership_change_requests WHERE id = :r"),
                      {"r": rid}).scalar_one() == "cancelled"

    rid2 = _request(client, m, "life").json()["id"]
    assert client.post(f"/v1/admin/change-requests/{rid2}/reject", json={"note": ""}, headers=admin_h).status_code == 422
    r = client.post(f"/v1/admin/change-requests/{rid2}/reject", json={"note": "Not eligible yet"}, headers=admin_h)
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    assert db.execute(text("SELECT count(*) FROM dcab.notifications WHERE user_id = :u AND title LIKE '%not approved%'"),
                      {"u": m["user_id"]}).scalar_one() == 1
    again = client.post(f"/v1/admin/change-requests/{rid2}/approve", headers=admin_h)
    assert again.status_code == 409
