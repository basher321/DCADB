"""BE-06 manual and cash payments (rolled back; proof files in tmp_path)."""
from sqlalchemy import text

from conftest import make_image


def submit(client, inv_id, h, ref="TX12345678", method="bkash", proof=True):
    files = {"proof": ("screenshot.png", make_image("PNG"), "image/png")} if proof else None
    return client.post(f"/v1/payments/invoices/{inv_id}/manual",
                       data={"method": method, "payer_reference": ref, "payer_account": "01711111111"},
                       files=files, headers=h)


def test_submit_and_reference_used(client, db, open_invoice, _temporary_storage):
    inv, h, uid = open_invoice()
    r = submit(client, inv["id"], h)
    assert r.status_code == 201 and r.json()["status"] == "pending"
    pid = r.json()["payment_id"]
    p = db.execute(text("SELECT method, status, external_txn_id FROM dcab.payments WHERE id = :p"), {"p": pid}).one()
    assert tuple(p) == ("bkash_manual", "pending", "TX12345678")
    assert list((_temporary_storage / "private" / "payment-proofs" / pid).iterdir())
    inv2, h2, _ = open_invoice()
    r = submit(client, inv2["id"], h2, ref="tx12345678")  # same bKash ID, any letter case
    assert r.status_code == 409 and r.json()["error"]["code"] == "reference_used"
    assert submit(client, inv2["id"], h2, ref="TX12345678", method="nagad", proof=False).status_code == 201
    assert submit(client, inv["id"], h, ref="bad ref!").status_code == 422
    assert db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE entity_id = :p AND action = "
                           "'payment.manual_submitted'"), {"p": pid}).scalar_one() == 1


def test_verify_decline_and_access(client, db, open_invoice, signed_in):
    inv, h, uid = open_invoice()
    pid = submit(client, inv["id"], h).json()["payment_id"]
    assert client.post(f"/v1/admin/payments/{pid}/verify", headers=h).status_code == 403
    fid, _, fin = signed_in("finance")
    assert client.get(f"/v1/files/payment-proofs/{pid}", headers=h).status_code == 403
    proof = client.get(f"/v1/files/payment-proofs/{pid}", headers=fin)
    assert proof.status_code == 200 and proof.headers["x-content-type-options"] == "nosniff"
    queue = client.get("/v1/admin/payments", params={"awaiting": True, "q": "TX12345678"}, headers=fin).json()
    assert [i["id"] for i in queue["items"]] == [pid] and queue["items"][0]["awaiting_verification"]
    r = client.post(f"/v1/admin/payments/{pid}/verify", headers=fin)
    assert r.status_code == 200 and r.json()["receipt_no"].startswith("RCPT-")
    row = db.execute(text("SELECT status, verified_by FROM dcab.payments WHERE id = :p"), {"p": pid}).one()
    assert row.status == "posted" and str(row.verified_by) == fid
    assert db.execute(text("SELECT count(*) FROM dcab.notifications WHERE user_id = :u AND kind = 'payment'"),
                      {"u": uid}).scalar_one() == 1
    assert client.post(f"/v1/admin/payments/{pid}/verify", headers=fin).status_code == 409

    inv2, h2, uid2 = open_invoice()
    pid2 = submit(client, inv2["id"], h2, ref="TX99999999").json()["payment_id"]
    assert client.post(f"/v1/admin/payments/{pid2}/decline", json={"reason": "no"}, headers=fin).status_code == 422
    r = client.post(f"/v1/admin/payments/{pid2}/decline", json={"reason": "No such transaction found"}, headers=fin)
    assert r.status_code == 200
    row = db.execute(text("SELECT status, failure_reason FROM dcab.payments WHERE id = :p"), {"p": pid2}).one()
    assert tuple(row) == ("rejected", "No such transaction found")
    assert db.execute(text("SELECT count(*) FROM dcab.outbound_messages WHERE user_id = :u AND template = "
                           "'payment.declined'"), {"u": uid2}).scalar_one() == 1
    detail = client.get(f"/v1/admin/payments/{pid}", headers=fin).json()
    assert detail["payment"]["status"] == "posted" and detail["proof_url"]


def test_record_cash(client, db, open_invoice, signed_in):
    inv, h, _ = open_invoice()
    fid, _, fin = signed_in("finance")
    r = client.post(f"/v1/admin/invoices/{inv['id']}/record-cash", json={"reference": "Office cash book 12"},
                    headers=fin)
    assert r.status_code == 201, r.text
    row = db.execute(text("SELECT method, status, verified_by FROM dcab.payments WHERE id = :p"),
                     {"p": r.json()["payment_id"]}).one()
    assert row.method == "cash" and row.status == "posted" and str(row.verified_by) == fid
    assert db.execute(text("SELECT status FROM dcab.invoices WHERE id = :i"), {"i": inv["id"]}).scalar_one() == "paid"
    r = client.post(f"/v1/admin/invoices/{inv['id']}/record-cash", json={"reference": "again"}, headers=fin)
    assert r.status_code == 409 and r.json()["error"]["code"] == "invoice_not_open"
    assert client.post(f"/v1/admin/invoices/{inv['id']}/record-cash", json={"reference": "x"},
                       headers=h).status_code == 403
