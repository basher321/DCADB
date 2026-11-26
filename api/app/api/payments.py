"""Member payment routes (specs/backend/06_finance.md contracts 2 and 6; host adaptation of /api/v1)."""
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, client_ip, require_user
from ..core.errors import AppError
from ..db import get_db
from ..schemas.finance import GatewayUrl, ManualCreated, ManualMethod
from ..services import payment_service as svc

router = APIRouter(prefix="/v1/payments", tags=["payments"])


@router.post("/invoices/{invoice_id}/sslcommerz", response_model=GatewayUrl)
def start_online(invoice_id: UUID, user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    return {"gateway_url": svc.start_online(db, user=user, invoice_id=invoice_id)}


@router.post("/invoices/{invoice_id}/manual", status_code=201, response_model=ManualCreated)
def submit_manual(invoice_id: UUID, request: Request, method: ManualMethod = Form(...),
                  payer_reference: str = Form(..., min_length=4, max_length=100),
                  payer_account: str | None = Form(None, max_length=40), proof: UploadFile | None = File(None),
                  user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    reference = payer_reference.strip()
    if not 4 <= len(reference) <= 40 or not all(c.isascii() and (c.isalnum() or c == "-") for c in reference):
        # DB-05: external_txn_id is 4..40 letters, digits or hyphens
        raise AppError("validation_error", "payer_reference: use the transaction ID as shown (letters, digits, -).",
                       422, {"fields": [{"field": "payer_reference", "message": "letters, digits or - only, 4 to 40"}]})
    pid = svc.submit_manual(db, user=user, invoice_id=invoice_id, method=method, reference=reference,
                            account=(payer_account or "").strip() or None,
                            proof=proof.file if proof is not None and proof.filename else None, ip=client_ip(request))
    return {"payment_id": pid, "status": "pending"}
