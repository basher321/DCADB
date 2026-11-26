"""Member finance (specs/backend/06_finance.md contract 8): own invoices and receipts only."""
import re
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core import storage
from ..core.auth import CurrentUser, require_user
from ..core.errors import AppError
from ..core.timeutil import to_dhaka
from ..db import get_db
from ..schemas.finance import InvoiceDetail, InvoiceRow
from ..services import payment_service as svc, receipt_pdf

router = APIRouter(prefix="/v1/me", tags=["member finance"])
RECEIPT_RE = re.compile(r"^RCPT-[0-9]{4}-[0-9]{5,}$")
FINANCE_ROLES = ("finance", "admin", "super_admin")
METHOD_LABEL = {"sslcommerz": "Online (SSLCommerz)", "bkash_manual": "bKash", "nagad_manual": "Nagad",
                "rocket_manual": "Rocket", "bank_manual": "Bank transfer", "cash": "Cash"}


@router.get("/invoices", response_model=list[InvoiceRow])
def my_invoices(user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    # host adaptation: read invoices by owner directly; member_payments_v leaves out applicants who are
    # not members yet, and their application fee invoice must be listed too
    rows = db.execute(text(f"{svc.INVOICE_ROW_SQL} WHERE i.user_id = :u ORDER BY i.created_at DESC, i.id LIMIT 200"),
                      {"u": user.id}).mappings()
    return [svc.invoice_row(r) for r in rows]


@router.get("/invoices/{invoice_id}", response_model=InvoiceDetail)
def my_invoice(invoice_id: UUID, user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    row = db.execute(text(f"{svc.INVOICE_ROW_SQL} WHERE i.id = :i AND i.user_id = :u"),
                     {"i": str(invoice_id), "u": user.id}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such invoice.", 404)
    return {**svc.invoice_row(row), "payments": svc.payments_of_invoice(db, row["id"])}


@router.get("/receipts/{receipt_no}.pdf")
def receipt(receipt_no: str, user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    not_found = AppError("not_found", "No such receipt.", 404)
    if not RECEIPT_RE.fullmatch(receipt_no):
        raise not_found
    r = db.execute(text("""SELECT r.id, r.receipt_no, r.issued_at, r.pdf_storage_key, p.id AS payment_id, p.method,
                                  p.amount_poisha, p.sslcz_tran_id, p.external_txn_id, i.invoice_no, i.description,
                                  i.user_id, u.full_name, m.member_no
                           FROM dcab.receipts r JOIN dcab.payments p ON p.id = r.payment_id
                           JOIN dcab.invoices i ON i.id = p.invoice_id JOIN dcab.users u ON u.id = i.user_id
                           LEFT JOIN dcab.members m ON m.user_id = i.user_id
                           WHERE r.receipt_no = :n"""), {"n": receipt_no}).mappings().first()
    if r is None or (str(r["user_id"]) != user.id and user.role not in FINANCE_ROLES):
        raise not_found
    key = r["pdf_storage_key"]
    if key is None:
        issued = to_dhaka(r["issued_at"])
        pdf = receipt_pdf.build({"receipt_no": r["receipt_no"], "invoice_no": r["invoice_no"],
                                 "payment_ref": r["sslcz_tran_id"] or r["external_txn_id"] or str(r["payment_id"]),
                                 "issued_on": f"{issued:%d %B %Y}", "name": r["full_name"], "member_no": r["member_no"],
                                 "description": r["description"], "amount_poisha": r["amount_poisha"],
                                 "method": METHOD_LABEL.get(r["method"], r["method"])})
        key = f"private/receipts/{issued:%Y}/{r['receipt_no'].lower()}.pdf"
        _, digest = storage.write_new(key, pdf)
        db.execute(text("""UPDATE dcab.receipts SET pdf_storage_key = :k, pdf_sha256 = :h
                           WHERE id = :id AND pdf_storage_key IS NULL"""), {"k": key, "h": digest, "id": r["id"]})
        db.commit()
    try:
        path = storage.path_for(key)
    except ValueError:
        raise not_found from None
    if not path.is_file():
        raise not_found
    return FileResponse(path, media_type="application/pdf", filename=f"{r['receipt_no']}.pdf",
                        content_disposition_type="attachment",
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})
