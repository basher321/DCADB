"""BE-06 finance lists, summary, daily totals and CSV (rolled back)."""
import csv
import io

from sqlalchemy import text

from app.core.numbers import dhaka_today


def test_summary_daily_csv(client, db, open_invoice, signed_in):
    _, _, fin = signed_in("finance")
    _, _, admin_h = signed_in("admin")
    before = client.get("/v1/admin/finance/summary", headers=fin).json()
    inv1, _, _ = open_invoice(300000)
    inv2, _, _ = open_invoice(150050)
    p1 = client.post(f"/v1/admin/invoices/{inv1['id']}/record-cash", json={"reference": "Cash A1"},
                     headers=fin).json()["payment_id"]
    client.post(f"/v1/admin/invoices/{inv2['id']}/record-cash", json={"reference": "Cash A2"}, headers=fin)
    client.post(f"/v1/admin/payments/{p1}/reverse", json={"kind": "correction", "reason": "Recorded by mistake"},
                headers=admin_h)
    after = client.get("/v1/admin/finance/summary", headers=fin).json()
    assert after["received_poisha"] - before["received_poisha"] == 450050
    assert after["reversed_poisha"] - before["reversed_poisha"] == 300000
    assert after["net_poisha"] - before["net_poisha"] == 150050 and len(after["last_months"]) == 8

    today = str(dhaka_today())
    daily = client.get("/v1/admin/finance/daily", params={"from": today, "to": today}, headers=fin).json()
    assert any(r["method"] == "cash" and r["amount_poisha"] >= 450050 for r in daily)
    r = client.get("/v1/admin/finance/daily", params={"from": "2025-01-01", "to": "2026-01-02"}, headers=fin)
    assert r.status_code == 422

    r = client.get("/v1/admin/finance/payments.csv", params={"from": today, "to": today}, headers=fin)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8"))))
    assert rows[0][:6] == ["type", "date_dhaka", "invoice_no", "receipt_no", "method", "amount_taka"]
    mine = {(x[0], x[2], x[5]) for x in rows[1:] if x[2] in (inv1["invoice_no"], inv2["invoice_no"])}
    assert mine == {("payment", inv1["invoice_no"], "3000.00"), ("payment", inv2["invoice_no"], "1500.50"),
                    ("refund", inv1["invoice_no"], "-3000.00")}
    assert db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE action = 'finance.exported' "
                           "AND details->>'from' = :d"), {"d": today}).scalar_one() == 1


def test_lists_and_access(client, open_invoice, signed_in):
    inv, h, _ = open_invoice()
    _, _, fin = signed_in("finance")
    for path in ("/v1/admin/payments", "/v1/admin/invoices", "/v1/admin/finance/summary"):
        assert client.get(path, headers=h).status_code == 403
        assert client.get(path, headers=fin).status_code == 200
    r = client.get("/v1/admin/invoices", params={"q": inv["invoice_no"]}, headers=fin).json()
    assert [i["id"] for i in r["items"]] == [str(inv["id"])] and r["items"][0]["status"] == "open"
    assert client.get("/v1/admin/payments", params={"from": "2026-05-02", "to": "2026-05-01"},
                      headers=fin).status_code == 400
