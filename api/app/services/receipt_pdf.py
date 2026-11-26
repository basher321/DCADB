"""Receipt PDF (specs/backend/06_finance.md contract 8), made with reportlab's built-in Helvetica.
Amounts are written "Tk 2,000.00" because the built-in fonts have no taka sign."""
import io

from reportlab.lib.pagesizes import A5
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

ASSOCIATION = "Data Center Association of Bangladesh (DCAB)"


def tk(poisha: int) -> str:
    return f"Tk {poisha // 100:,}.{poisha % 100:02d}"


def _ascii(value) -> str:
    """Built-in PDF fonts cover Latin-1 only; anything else becomes '?'."""
    return str(value or "").encode("latin-1", "replace").decode("latin-1")


def build(r: dict) -> bytes:
    """r: receipt_no, payment_ref, issued_on (Dhaka date text), name, member_no, description,
    amount_poisha, method, invoice_no."""
    out = io.BytesIO()
    c = canvas.Canvas(out, pagesize=A5, invariant=1)
    c.setTitle(f"Receipt {r['receipt_no']}")
    c.setAuthor(ASSOCIATION)
    w, h = A5
    y = h - 20 * mm
    c.setFont("Helvetica-Bold", 13)
    c.drawString(15 * mm, y, _ascii(ASSOCIATION))
    y -= 8 * mm
    c.setFont("Helvetica-Bold", 18)
    c.drawString(15 * mm, y, "Payment receipt")
    c.setFont("Helvetica-Bold", 14)
    c.drawRightString(w - 15 * mm, y, "Paid")
    y -= 12 * mm
    rows = [("Receipt no.", r["receipt_no"]), ("Invoice no.", r["invoice_no"]), ("Payment ref.", r["payment_ref"]),
            ("Date", r["issued_on"]), ("Received from", r["name"]), ("Member no.", r.get("member_no") or "-"),
            ("For", r["description"]), ("Method", r["method"]), ("Amount", tk(r["amount_poisha"]))]
    for label, value in rows:
        c.setFont("Helvetica", 10)
        c.drawString(15 * mm, y, label)
        c.setFont("Helvetica-Bold" if label == "Amount" else "Helvetica", 10)
        c.drawString(50 * mm, y, _ascii(value)[:70])
        y -= 7 * mm
    y -= 6 * mm
    c.setFont("Helvetica-Oblique", 8)
    c.drawString(15 * mm, y, "This receipt was issued electronically and needs no signature.")
    c.showPage()
    c.save()
    return out.getvalue()
