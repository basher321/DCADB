"""SSLCommerz callbacks (specs/backend/06_finance.md contract 3): form posts from the gateway (ipn)
or from the payer's browser coming back (success, fail, cancel). No login and no origin check
(main.py exempts exactly these four paths). Each one first stores the message as a gateway_events
row without credentials. A redirect or IPN is never proof of payment: process() asks the
validation API."""
import logging

from fastapi import APIRouter, Depends, Request
from fastapi.responses import PlainTextResponse, RedirectResponse
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from ..db import get_db
from ..services import payment_service as svc

log = logging.getLogger("dcab.sslcommerz")
router = APIRouter(prefix="/v1/payments/sslcommerz", tags=["sslcommerz callbacks"], include_in_schema=False)
CALLBACK_PATHS = frozenset(f"/v1/payments/sslcommerz/{k}" for k in ("ipn", "success", "fail", "cancel"))
KIND = {"ipn": "ipn", "success": "redirect_success", "fail": "redirect_fail", "cancel": "redirect_cancel"}


async def _form(request: Request) -> dict:
    try:
        form = await request.form()
    except Exception:
        return {}
    return {str(k): str(v)[:2000] for k, v in form.items() if isinstance(v, str)}


def _handle(db: Session, which: str, form: dict) -> str:
    event_id, is_new = svc.record_event(db, KIND[which], form, note=svc.signature_note(db, form))
    db.commit()
    tran_id, val_id = form.get("tran_id"), form.get("val_id")
    if not is_new:  # the very same message again
        return "duplicate"
    if which in ("ipn", "success"):
        return svc.process(db, tran_id, val_id, event_id)
    svc.redirect_failed(db, tran_id, which, event_id)
    return "failed"


@router.post("/ipn")
async def ipn(request: Request, db: Session = Depends(get_db)):
    form = await _form(request)
    try:
        await run_in_threadpool(_handle, db, "ipn", form)
    except Exception:  # the gateway always gets 200; the event row and the log keep what happened
        log.exception("ipn processing failed")
        db.rollback()
    return PlainTextResponse("OK")


@router.post("/success")
async def success(request: Request, db: Session = Depends(get_db)):
    form = await _form(request)
    result = await run_in_threadpool(_handle, db, "success", form)
    if result == "duplicate":  # e.g. the IPN posted it first
        shown = await run_in_threadpool(_status_of, db, form.get("tran_id"))
    else:
        shown = {"posted": "success", "pending": "pending", "error": "pending"}.get(result, "failed")
    return RedirectResponse(svc.portal_redirect(shown), status_code=303)


def _status_of(db: Session, tran_id) -> str:
    from sqlalchemy import text
    st = db.execute(text("SELECT status FROM dcab.payments WHERE sslcz_tran_id = :t"),
                    {"t": tran_id or ""}).scalar_one_or_none()
    return {"posted": "success", "pending": "pending"}.get(st, "failed")


@router.post("/fail")
async def fail(request: Request, db: Session = Depends(get_db)):
    await run_in_threadpool(_handle, db, "fail", await _form(request))
    return RedirectResponse(svc.portal_redirect("failed"), status_code=303)


@router.post("/cancel")
async def cancel(request: Request, db: Session = Depends(get_db)):
    await run_in_threadpool(_handle, db, "cancel", await _form(request))
    return RedirectResponse(svc.portal_redirect("cancelled"), status_code=303)
