"""BE-06 online payments: start, process, callbacks, fulfilment (mocked gateway; rolled back)."""
import uuid
from datetime import timedelta

from sqlalchemy import text

from app.core.numbers import dhaka_today
from app.services import payment_service as svc
from conftest import FakeGateway
from test_applications_admin import submitted

CB = "/v1/payments/sslcommerz"


def start(client, inv_id, headers):
    return client.post(f"/v1/payments/invoices/{inv_id}/sslcommerz", headers=headers)


_seen_trans: set = set()


def tran_of(db, inv_id):
    """The tran_id of the newest attempt for this invoice. Every row in one test transaction has the same
    created_at, so "newest" means the one this helper has not returned before."""
    trans = db.execute(text("SELECT sslcz_tran_id FROM dcab.payments WHERE invoice_id = :i AND sslcz_tran_id IS NOT NULL"),
                       {"i": inv_id}).scalars().all()
    new = [t for t in trans if t not in _seen_trans]
    assert len(new) == 1, new
    _seen_trans.add(new[0])
    return new[0]


def pay_status(db, tran):
    return db.execute(text("SELECT status, failure_reason, note FROM dcab.payments WHERE sslcz_tran_id = :t"),
                      {"t": tran}).one()


def test_start(client, db, gateway, open_invoice, signed_in):
    inv, h, _ = open_invoice()
    _, _, other = signed_in("member")
    assert start(client, inv["id"], other).status_code == 404
    r = start(client, inv["id"], h)
    assert r.status_code == 200 and r.json()["gateway_url"].startswith("https://sandbox.sslcommerz.com/")
    tran = tran_of(db, inv["id"])
    assert tran.startswith("DCAB") and len(tran) == 24 and pay_status(db, tran).status == "pending"
    sent = gateway.requests[-1].content.decode()
    assert f"tran_id={tran}" in sent and "ipn_url=https%3A%2F%2Fapi.dcaban.org%2Fv1%2Fpayments%2Fsslcommerz%2Fipn" in sent

    gateway.session = {"status": "FAILED", "failedreason": "Invalid data"}
    r = start(client, inv["id"], h)
    assert r.status_code == 502 and r.json()["error"]["code"] == "gateway_unavailable"
    failed = pay_status(db, tran_of(db, inv["id"]))
    assert failed.status == "failed" and "Invalid data" in failed.failure_reason


def test_not_configured_is_503(client, open_invoice, monkeypatch):
    from app.core.config import GatewayNotConfigured

    def not_set(db):
        raise GatewayNotConfigured("online payment is not set up")
    monkeypatch.setattr(svc, "gateway_config", not_set)
    inv, h, _ = open_invoice()
    r = start(client, inv["id"], h)
    assert r.status_code == 503 and r.json()["error"]["code"] == "gateway_not_configured"


def test_ipn_posts_once_and_moves_application(client, db, gateway, signed_in):
    uid, h, a = submitted(client, signed_in)
    inv = db.execute(text("SELECT id, total_poisha FROM dcab.invoices WHERE application_id = :a"),
                     {"a": a["id"]}).one()
    start(client, inv.id, h)
    tran = tran_of(db, inv.id)
    val = gateway.valid(tran, inv.total_poisha)
    form = {"tran_id": tran, "val_id": val, "status": "VALID", "amount": "1000.00", "store_passwd": "leak?",
            "currency": "BDT"}
    r = client.post(f"{CB}/ipn", data=form)
    assert r.status_code == 200 and r.text == "OK"
    assert pay_status(db, tran).status == "posted"
    assert db.execute(text("SELECT status FROM dcab.invoices WHERE id = :i"), {"i": inv.id}).scalar_one() == "paid"
    assert db.execute(text("SELECT status FROM dcab.membership_applications WHERE id = :a"),
                      {"a": a["id"]}).scalar_one() == "under_review"
    receipt = db.execute(text("SELECT r.receipt_no FROM dcab.receipts r JOIN dcab.payments p ON p.id = r.payment_id "
                              "WHERE p.sslcz_tran_id = :t"), {"t": tran}).scalar_one()
    assert receipt.startswith("RCPT-")
    m = db.execute(text("SELECT is_mandatory FROM dcab.outbound_messages WHERE user_id = :u AND template = "
                        "'payment.receipt'"), {"u": uid}).scalar_one()
    assert m is True
    assert db.execute(text("SELECT count(*) FROM dcab.audit_logs a JOIN dcab.payments p ON p.id = a.entity_id "
                           "WHERE p.sslcz_tran_id = :t AND a.action = 'payment.posted'"), {"t": tran}).scalar_one() == 1
    payloads = db.execute(text("SELECT payload::text FROM dcab.gateway_events WHERE tran_id = :t"),
                          {"t": tran}).scalars().all()
    assert payloads and all("store_passwd" not in p and "leak?" not in p and FakeGateway.STORE_PASSWORD not in p
                            for p in payloads)

    # the success redirect arrives too: logged duplicate, nothing else changes
    r = client.post(f"{CB}/success", data={**form, "value_b": "redirect"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("payment=success")
    results = db.execute(text("SELECT kind, result FROM dcab.gateway_events WHERE tran_id = :t ORDER BY received_at, "
                              "kind"), {"t": tran}).all()
    assert ("redirect_success", "duplicate") in [tuple(x) for x in results]
    assert db.execute(text("SELECT count(*) FROM dcab.receipts r JOIN dcab.payments p ON p.id = r.payment_id "
                           "WHERE p.invoice_id = :i"), {"i": inv.id}).scalar_one() == 1
    assert client.post(f"{CB}/ipn", data=form).text == "OK"  # the very same IPN again


def test_wrong_amount_and_risk_and_unknown(client, db, gateway, open_invoice):
    inv, h, _ = open_invoice(200000)
    start(client, inv["id"], h)
    tran = tran_of(db, inv["id"])
    val = gateway.valid(tran, 200000, amount_text="1999.99")
    client.post(f"{CB}/ipn", data={"tran_id": tran, "val_id": val})
    p = pay_status(db, tran)
    assert p.status == "failed" and "amount" in p.failure_reason
    assert db.execute(text("SELECT count(*) FROM dcab.notifications WHERE title LIKE :t"),
                      {"t": f"%could not be confirmed: {tran}%"}).scalar_one() >= 1

    start(client, inv["id"], h)
    tran2 = tran_of(db, inv["id"])
    val2 = gateway.valid(tran2, 200000, val_id="VAL0002", risk="1")
    r = client.post(f"{CB}/success", data={"tran_id": tran2, "val_id": val2}, follow_redirects=False)
    assert r.headers["location"].endswith("payment=pending")
    p2 = pay_status(db, tran2)
    assert p2.status == "pending" and p2.note == svc.HELD_NOTE

    r = client.post(f"{CB}/ipn", data={"tran_id": "DCABUNKNOWN0000000000000", "val_id": "X"})
    assert r.text == "OK"
    assert db.execute(text("SELECT result FROM dcab.gateway_events WHERE tran_id = 'DCABUNKNOWN0000000000000'"))\
        .scalar_one() == "rejected"


def test_second_payment_for_paid_invoice_fails(client, db, gateway, open_invoice):
    inv, h, _ = open_invoice()
    start(client, inv["id"], h)
    t1 = tran_of(db, inv["id"])
    start(client, inv["id"], h)
    t2 = tran_of(db, inv["id"])
    client.post(f"{CB}/ipn", data={"tran_id": t1, "val_id": gateway.valid(t1, inv["total_poisha"], val_id="V1")})
    client.post(f"{CB}/ipn", data={"tran_id": t2, "val_id": gateway.valid(t2, inv["total_poisha"], val_id="V2")})
    assert pay_status(db, t1).status == "posted"
    p2 = pay_status(db, t2)
    assert p2.status == "failed" and p2.failure_reason == "invoice already paid"


def test_fail_and_cancel_redirects(client, db, gateway, open_invoice):
    inv, h, _ = open_invoice()
    start(client, inv["id"], h)
    t1 = tran_of(db, inv["id"])
    r = client.post(f"{CB}/fail", data={"tran_id": t1, "status": "FAILED"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("payment=failed")
    assert pay_status(db, t1).status == "failed"
    start(client, inv["id"], h)
    t2 = tran_of(db, inv["id"])
    r = client.post(f"{CB}/cancel", data={"tran_id": t2, "status": "CANCELLED"}, follow_redirects=False)
    assert r.headers["location"].endswith("payment=cancelled") and pay_status(db, t2).failure_reason == "cancelled by payer"


def test_origin_exemption_only_for_callbacks(client):
    evil = {"Origin": "https://evil.example"}
    r = client.post(f"{CB}/ipn", data={"tran_id": "x"}, headers=evil)
    assert r.status_code == 200
    r = client.post(f"/v1/payments/invoices/{uuid.uuid4()}/sslcommerz", headers=evil)
    assert r.status_code == 403 and r.json()["error"]["code"] == "bad_origin"
    assert client.post(f"{CB}/ipnx", headers=evil).status_code == 403


def test_fulfilment_renewal_upgrade_and_failure(client, db, gateway, make_member, signed_in):
    m = make_member(valid_until=dhaka_today() + timedelta(days=20))
    out = client.post("/v1/me/membership/renew", headers=m["headers"]).json()
    start(client, out["invoice"]["id"], m["headers"])
    tran = tran_of(db, out["invoice"]["id"])
    client.post(f"{CB}/ipn", data={"tran_id": tran, "val_id": gateway.valid(tran, out["invoice"]["total_poisha"],
                                                                           val_id="VR1")})
    vu = db.execute(text("SELECT valid_until FROM dcab.members WHERE id = :m"), {"m": m["member_id"]}).scalar_one()
    assert str(vu) == out["period"]["period_end"]

    _, _, admin_h = signed_in("admin")
    g = make_member("general")
    rid = client.post("/v1/me/membership/upgrade", json={"to_category_code": "professional"},
                      headers=g["headers"]).json()["id"]
    inv = client.post(f"/v1/admin/change-requests/{rid}/approve", headers=admin_h).json()["invoice"]
    start(client, inv["id"], g["headers"])
    t2 = tran_of(db, inv["id"])
    client.post(f"{CB}/ipn", data={"tran_id": t2, "val_id": gateway.valid(t2, inv["total_poisha"], val_id="VU1")})
    assert db.execute(text("SELECT c.code FROM dcab.members m JOIN dcab.membership_categories c ON c.id = m.category_id "
                           "WHERE m.id = :m"), {"m": g["member_id"]}).scalar_one() == "professional"

    # a hand-off that raises leaves the payment unposted
    g2 = make_member("general")
    rid2 = client.post("/v1/me/membership/upgrade", json={"to_category_code": "life"},
                       headers=g2["headers"]).json()["id"]
    inv2 = client.post(f"/v1/admin/change-requests/{rid2}/approve", headers=admin_h).json()["invoice"]
    start(client, inv2["id"], g2["headers"])
    t3 = tran_of(db, inv2["id"])
    db.execute(text("UPDATE dcab.membership_change_requests SET status = 'cancelled' WHERE id = :r"), {"r": rid2})
    client.post(f"{CB}/ipn", data={"tran_id": t3, "val_id": gateway.valid(t3, inv2["total_poisha"], val_id="VU2")})
    assert pay_status(db, t3).status == "pending"
    assert db.execute(text("SELECT status FROM dcab.invoices WHERE id = :i"), {"i": inv2["id"]}).scalar_one() == "open"
    assert db.execute(text("SELECT result FROM dcab.gateway_events WHERE tran_id = :t AND kind = 'ipn'"),
                      {"t": t3}).scalar_one() == "rejected"
