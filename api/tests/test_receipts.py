"""BE-06 receipt PDFs (rolled back; files in tmp_path)."""
from sqlalchemy import text

from app.services import receipt_pdf


def _paid_receipt(client, open_invoice, signed_in):
    inv, h, uid = open_invoice(250050)
    _, _, fin = signed_in("finance")
    r = client.post(f"/v1/admin/invoices/{inv['id']}/record-cash", json={"reference": "Cash 0001"}, headers=fin)
    return r.json()["receipt_no"], h, inv


def test_owner_downloads_and_second_is_stored(client, db, open_invoice, signed_in, monkeypatch, _temporary_storage):
    receipt_no, h, inv = _paid_receipt(client, open_invoice, signed_in)
    r = client.get(f"/v1/me/receipts/{receipt_no}.pdf", headers=h)
    assert r.status_code == 200 and r.content.startswith(b"%PDF-")
    assert r.headers["content-type"] == "application/pdf" and r.headers["cache-control"] == "no-store"
    row = db.execute(text("SELECT pdf_storage_key, pdf_sha256 FROM dcab.receipts WHERE receipt_no = :n"),
                     {"n": receipt_no}).one()
    assert row.pdf_storage_key.startswith("private/receipts/") and len(row.pdf_sha256) == 64
    assert (_temporary_storage / row.pdf_storage_key).is_file()

    def must_not_build(_):
        raise AssertionError("regenerated")
    monkeypatch.setattr(receipt_pdf, "build", must_not_build)
    again = client.get(f"/v1/me/receipts/{receipt_no}.pdf", headers=h)
    assert again.status_code == 200 and again.content == r.content

    _, _, other = signed_in("member")
    assert client.get(f"/v1/me/receipts/{receipt_no}.pdf", headers=other).status_code == 404
    assert client.get("/v1/me/receipts/RCPT-2026-99999999.pdf", headers=h).status_code == 404
    assert client.get("/v1/me/receipts/nonsense.pdf", headers=h).status_code == 404
    invoices = client.get("/v1/me/invoices", headers=h).json()
    assert invoices[0]["receipt_no"] == receipt_no and invoices[0]["amount_display"] == "৳2,500.50"


def test_pdf_amount_text():
    pdf = receipt_pdf.build({"receipt_no": "RCPT-2026-00001", "invoice_no": "INV-2026-00001", "payment_ref": "x",
                             "issued_on": "26 November 2026", "name": "Test", "member_no": None, "description": "Fee",
                             "amount_poisha": 200000, "method": "Cash"})
    assert pdf.startswith(b"%PDF-") and receipt_pdf.tk(200000) == "Tk 2,000.00"
