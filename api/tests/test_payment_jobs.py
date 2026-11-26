"""BE-06 jobs: cancel unfinished online payments, reconcile with the (mocked) gateway; rolled back."""
from sqlalchemy import text

from app.services import payment_service as svc
from test_payments_online import start, tran_of


def _age(db, tran, interval):
    db.execute(text(f"UPDATE dcab.payments SET created_at = now() - interval '{interval}' WHERE sslcz_tran_id = :t"),
               {"t": tran})


def test_cancel_stale(client, db, gateway, open_invoice, signed_in):
    inv, h, _ = open_invoice()
    start(client, inv["id"], h)
    stale = tran_of(db, inv["id"])
    _age(db, stale, "3 hours")
    inv2, h2, _ = open_invoice()
    _, _, fin = signed_in("finance")
    posted = client.post(f"/v1/admin/invoices/{inv2['id']}/record-cash", json={"reference": "Cash J1"},
                         headers=fin).json()["payment_id"]
    assert svc.cancel_stale(db) >= 1
    assert db.execute(text("SELECT status, failure_reason FROM dcab.payments WHERE sslcz_tran_id = :t"),
                      {"t": stale}).one() == ("failed", "abandoned (stale)")
    assert db.execute(text("SELECT status FROM dcab.payments WHERE id = :p"), {"p": posted}).scalar_one() == "posted"


def test_reconcile_posts_once(client, db, gateway, open_invoice):
    inv, h, _ = open_invoice()
    start(client, inv["id"], h)
    tran = tran_of(db, inv["id"])
    _age(db, tran, "45 minutes")
    val = gateway.valid(tran, inv["total_poisha"], val_id="VREC1")
    gateway.queries[tran] = {"APIConnect": "DONE", "no_of_trans_found": 1,
                             "element": [{"status": "VALID", "tran_id": tran, "val_id": val, "amount": "2000.00"}]}
    first = svc.reconcile(db)
    assert first["posted"] >= 1
    assert db.execute(text("SELECT status FROM dcab.payments WHERE sslcz_tran_id = :t"), {"t": tran}).scalar_one() \
        == "posted"
    second = svc.reconcile(db)
    assert second["posted"] == 0
