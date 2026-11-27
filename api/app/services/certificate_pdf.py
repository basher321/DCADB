"""Certificate PDF (specs/backend/07_events_training.md contract 7): landscape A4, built-in fonts,
a QR code image of the verify URL, and REVOKED across the page for revoked certificates."""
import io

import segno
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

ASSOCIATION = "Data Center Association of Bangladesh (DCAB)"


def _latin(value) -> str:
    return str(value or "").encode("latin-1", "replace").decode("latin-1")


def build(c: dict) -> bytes:
    """c: title, recipient_name, issued_on (text), certificate_no, verify_url, revoked (bool); optional
    signature_path, signatory_name, signatory_title (BE-12, set by the super admin in Settings)."""
    out = io.BytesIO()
    pdf = canvas.Canvas(out, pagesize=landscape(A4), invariant=1)
    pdf.setTitle(f"{c['certificate_no']} {c['title']}"[:200])
    pdf.setAuthor(ASSOCIATION)
    w, h = landscape(A4)
    pdf.setLineWidth(2)
    pdf.rect(12 * mm, 12 * mm, w - 24 * mm, h - 24 * mm)
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawCentredString(w / 2, h - 35 * mm, _latin(ASSOCIATION))
    pdf.setFont("Helvetica-Bold", 26)
    pdf.drawCentredString(w / 2, h - 60 * mm, _latin(c["title"])[:80])
    pdf.setFont("Helvetica", 14)
    pdf.drawCentredString(w / 2, h - 80 * mm, "This certifies that")
    pdf.setFont("Helvetica-Bold", 24)
    pdf.drawCentredString(w / 2, h - 95 * mm, _latin(c["recipient_name"]))
    pdf.setFont("Helvetica", 12)
    pdf.drawString(25 * mm, 40 * mm, f"Issued on {c['issued_on']}")
    pdf.drawString(25 * mm, 33 * mm, f"Certificate no. {c['certificate_no']}")
    pdf.setFont("Helvetica", 9)
    pdf.drawString(25 * mm, 26 * mm, _latin(f"Check this certificate at {c['verify_url']}"))
    if c.get("signature_path"):
        sx, sy = w / 2 - 35 * mm, 38 * mm
        pdf.drawImage(ImageReader(str(c["signature_path"])), sx, sy, 70 * mm, 22 * mm, preserveAspectRatio=True,
                      anchor="c", mask="auto")
        pdf.line(w / 2 - 35 * mm, 37 * mm, w / 2 + 35 * mm, 37 * mm)
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawCentredString(w / 2, 32 * mm, _latin(c.get("signatory_name") or ""))
        pdf.setFont("Helvetica", 10)
        pdf.drawCentredString(w / 2, 27 * mm, _latin(c.get("signatory_title") or ""))
    qr = io.BytesIO()
    segno.make(c["verify_url"], error="m").save(qr, kind="png", scale=6)
    qr.seek(0)
    pdf.drawImage(ImageReader(qr), w - 65 * mm, 22 * mm, 40 * mm, 40 * mm)
    if c.get("revoked"):
        pdf.saveState()
        pdf.setFillColorRGB(0.8, 0, 0)
        pdf.setFont("Helvetica-Bold", 110)
        pdf.translate(w / 2, h / 2)
        pdf.rotate(25)
        pdf.drawCentredString(0, -30, "REVOKED")
        pdf.restoreState()
    pdf.showPage()
    pdf.save()
    return out.getvalue()
