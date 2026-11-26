"""BE-06 reversals (rolled back; mocked gateway)."""
from sqlalchemy import text

from test_payments_online import CB, start, tran_of

BODY = {"kind": "refund", "reason": "Paid twice by mistake"}


def test_manual_reverse(client, db, open_invoice, signed_in):
    inv, h, uid = open_invoice()
    _, _, fin = signed_in("finance")
    _, _, admin_h = signed_in("admin")
    pid = client.post(f"/v1/admin/invoices/{inv['id']}/record-cash", json={"reference": "Cash 0002"},
                      headers=fin).json()["payment_id"]
    assert client.post(f"/v1/admin/payments/{pid}/reverse", json=BODY, headers=fin).status_code == 403
    r = client.post(f"/v1/admin/payments/{pid}/reverse", json=BODY, headers=admin_h)
    assert r.status_code == 200, r.text
    f = db.execute(text("SELECT amount_poisha, method, reason FROM dcab.refunds WHERE payment_id = :p"), {"p": pid}).one()
    assert f.amount_poisha == inv["total_poisha"] and f.method == "cash" and f.reason.startswith("refund: ")
    detail = client.get(f"/v1/me/invoices/{inv['id']}", headers=h).json()
    assert detail["refunded"] is True and detail["payments"][0]["refunded_poisha"] == inv["total_poisha"]
    assert db.execute(text("SELECT count(*) FROM dcab.outbound_messages WHERE user_id = :u AND template = "
                           "'payment.refunded'"), {"u": uid}).scalar_one() == 1
    again = client.post(f"/v1/admin/payments/{pid}/reverse", json=BODY, headers=admin_h)
    assert again.status_code == 409 and again.json()["error"]["code"] == "not_reversible"


def test_gateway_refund_and_failure(client, db, gateway, open_invoice, signed_in):
    _, _, admin_h = signed_in("admin")
    inv, h, _ = open_invoice()
    start(client, inv["id"], h)
    tran = tran_of(db, inv["id"])
    client.post(f"{CB}/ipn", data={"tran_id": tran, "val_id": gateway.valid(tran, inv["total_poisha"], val_id="VF1")})
    pid = db.execute(text("SELECT id FROM dcab.payments WHERE sslcz_tran_id = :t"), {"t": tran}).scalar_one()

    gateway.refund_answer = {"APIConnect": "DONE", "status": "failed", "errorReason": "Insufficient balance"}
    r = client.post(f"/v1/admin/payments/{pid}/reverse", json=BODY, headers=admin_h)
    assert r.status_code == 502 and r.json()["error"]["code"] == "gateway_unavailable"
    assert db.execute(text("SELECT count(*) FROM dcab.refunds WHERE payment_id = :p"), {"p": pid}).scalar_one() == 0

    gateway.refund_answer = {"APIConnect": "DONE", "status": "success", "refund_ref_id": "REFOK777"}
    r = client.post(f"/v1/admin/payments/{pid}/reverse", json=BODY, headers=admin_h)
    assert r.status_code == 200 and r.json()["reference"] == "REFOK777"
    sent = gateway.requests[-1].url.params
    assert sent["bank_tran_id"] == "BANKVF1" and sent["refund_amount"] == "2000.00" and sent["refund_trans_id"]
    assert db.execute(text("SELECT reference FROM dcab.refunds WHERE payment_id = :p"), {"p": pid}).scalar_one() \
        == "REFOK777"
