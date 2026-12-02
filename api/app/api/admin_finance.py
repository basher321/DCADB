"""Finance administration (specs/backend/06_finance.md contracts 6, 7, 9). Finance routes:
require_permission("finance") (BE-18; super_admin always passes); reversals: "finance_reverse"."""
import csv
import io
from datetime import date, datetime, time, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, client_ip, require_permission
from ..core.errors import AppError
from ..core.numbers import dhaka_today
from ..core.pagination import like_contains, offset
from ..core.timeutil import DHAKA
from ..db import get_db
from ..integrations.sslcommerz import poisha_to_str
from ..schemas.finance import (CashIn, DailyRow, InvoicePage, InvoicePurpose, InvoiceStatus, PaymentDetail,
                               PaymentMethod, PaymentPage, PaymentStatus, ReasonIn, ReverseIn, ReverseOut, Summary)
from ..services import payment_service as svc
from ..services.audit import write_audit

router = APIRouter(prefix="/v1", tags=["admin finance"])
finance = require_permission("finance")
admin = require_permission("finance_reverse")


def _range(start: date | None, end: date | None):
    if start and end and start > end:
        raise AppError("bad_date_range", "The start date is after the end date.", 400)
    lo = datetime.combine(start, time.min, tzinfo=DHAKA) if start else None
    hi = datetime.combine(end + timedelta(days=1), time.min, tzinfo=DHAKA) if end else None
    return lo, hi


# --- payments -------------------------------------------------------------------------------------------------------

@router.get("/admin/payments", response_model=PaymentPage, dependencies=[Depends(finance)])
def payments(status: PaymentStatus | None = None, method: PaymentMethod | None = None,
             provider: str | None = Query(None, pattern=r"^(sslcommerz|manual)$"),
             awaiting: bool | None = None, from_: date | None = Query(None, alias="from"), to: date | None = None,
             q: str | None = Query(None, max_length=100), page: int = Query(1, ge=1, le=100000),
             limit: int = Query(25, ge=1, le=100), db: Session = Depends(get_db)):
    lo, hi = _range(from_, to)
    params = {"status": status, "method": method, "provider": provider, "lo": lo, "hi": hi,
              "like": like_contains(q) if q else None}
    where = """WHERE (CAST(:status AS text) IS NULL OR p.status = :status)
                 AND (CAST(:method AS text) IS NULL OR p.method = :method)
                 AND (CAST(:provider AS text) IS NULL OR (p.method = 'sslcommerz') = (:provider = 'sslcommerz'))
                 AND (CAST(:lo AS timestamptz) IS NULL OR p.created_at >= :lo)
                 AND (CAST(:hi AS timestamptz) IS NULL OR p.created_at < :hi)
                 AND (CAST(:like AS text) IS NULL OR i.invoice_no ILIKE :like ESCAPE '\\'
                      OR p.sslcz_tran_id ILIKE :like ESCAPE '\\' OR p.external_txn_id ILIKE :like ESCAPE '\\')"""
    if awaiting:
        where += " AND p.status = 'pending' AND (p.method <> 'sslcommerz' OR p.note LIKE 'held for review%')"
    total = db.execute(text(f"""SELECT count(*) FROM dcab.payments p JOIN dcab.invoices i ON i.id = p.invoice_id
                                {where}"""), params).scalar_one()
    rows = db.execute(text(f"{svc.PAYMENT_ROW_SQL} {where} ORDER BY p.created_at DESC, p.id LIMIT :limit OFFSET :off"),
                      {**params, "limit": limit, "off": offset(page, limit)}).mappings().all()
    return {"items": [svc.payment_row(r) for r in rows], "page": page, "limit": limit, "total": total}


@router.get("/admin/payments/{payment_id}", response_model=PaymentDetail, dependencies=[Depends(finance)])
def payment_detail(payment_id: UUID, db: Session = Depends(get_db)):
    row = db.execute(text(f"{svc.PAYMENT_ROW_SQL} WHERE p.id = :p"), {"p": str(payment_id)}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such payment.", 404)
    inv = db.execute(text(f"{svc.INVOICE_ROW_SQL} WHERE i.id = :i"), {"i": row["invoice_id"]}).mappings().one()
    email = db.execute(text("SELECT email FROM dcab.users WHERE id = :u"), {"u": inv["user_id"]}).scalar_one()
    events = db.execute(text("""SELECT id, kind, result, received_at, note FROM dcab.gateway_events
                                WHERE payment_id = :p ORDER BY received_at, id"""), {"p": row["id"]}).mappings().all()
    proof = svc.proof_path(row["id"])
    return {"payment": svc.payment_row(row), "invoice": svc.invoice_row(inv), "payer_email": email,
            "events": [dict(e) for e in events],
            "proof_url": f"/v1/files/payment-proofs/{row['id']}" if proof else None}


@router.get("/files/payment-proofs/{payment_id}", dependencies=[Depends(finance)])
def payment_proof(payment_id: UUID):
    path = svc.proof_path(payment_id)
    if path is None:
        raise AppError("not_found", "No proof file for this payment.", 404)
    media = {"pdf": "application/pdf", "jpg": "image/jpeg", "png": "image/png"}.get(path.suffix[1:], "application/octet-stream")
    return FileResponse(path, media_type=media, filename=f"payment-proof-{payment_id}{path.suffix}",
                        content_disposition_type="attachment",
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


@router.post("/admin/payments/{payment_id}/verify")
def verify(payment_id: UUID, request: Request, user: CurrentUser = Depends(finance), db: Session = Depends(get_db)):
    receipt_no = svc.verify(db, actor=user, payment_id=payment_id, ip=client_ip(request))
    return {"status": "posted", "receipt_no": receipt_no}


@router.post("/admin/payments/{payment_id}/decline")
def decline(payment_id: UUID, body: ReasonIn, request: Request, user: CurrentUser = Depends(finance),
            db: Session = Depends(get_db)):
    svc.decline(db, actor=user, payment_id=payment_id, reason=body.reason, ip=client_ip(request))
    return {"status": "rejected"}


@router.post("/admin/invoices/{invoice_id}/record-cash", status_code=201)
def record_cash(invoice_id: UUID, body: CashIn, request: Request, user: CurrentUser = Depends(finance),
                db: Session = Depends(get_db)):
    pid, receipt_no = svc.record_cash(db, actor=user, invoice_id=invoice_id, reference=body.reference,
                                      ip=client_ip(request))
    return {"payment_id": str(pid), "status": "posted", "receipt_no": receipt_no}


@router.post("/admin/payments/{payment_id}/reverse", response_model=ReverseOut)
def reverse(payment_id: UUID, body: ReverseIn, request: Request, user: CurrentUser = Depends(admin),
            db: Session = Depends(get_db)):
    rid, ref = svc.reverse(db, actor=user, payment_id=payment_id, kind=body.kind, reason=body.reason,
                           ip=client_ip(request))
    return {"refund_id": rid, "reference": ref}


# --- invoices and reports -------------------------------------------------------------------------------------------

@router.get("/admin/invoices", response_model=InvoicePage, dependencies=[Depends(finance)])
def invoices(status: InvoiceStatus | None = None, purpose: InvoicePurpose | None = None,
             from_: date | None = Query(None, alias="from"), to: date | None = None,
             q: str | None = Query(None, max_length=100), page: int = Query(1, ge=1, le=100000),
             limit: int = Query(25, ge=1, le=100), db: Session = Depends(get_db)):
    lo, hi = _range(from_, to)
    params = {"status": status, "purpose": purpose, "lo": lo, "hi": hi, "like": like_contains(q) if q else None}
    where = """WHERE (CAST(:status AS text) IS NULL OR i.status = :status)
                 AND (CAST(:purpose AS text) IS NULL OR i.purpose = :purpose)
                 AND (CAST(:lo AS timestamptz) IS NULL OR i.created_at >= :lo)
                 AND (CAST(:hi AS timestamptz) IS NULL OR i.created_at < :hi)
                 AND (CAST(:like AS text) IS NULL OR i.invoice_no ILIKE :like ESCAPE '\\'
                      OR i.description ILIKE :like ESCAPE '\\')"""
    total = db.execute(text(f"SELECT count(*) FROM dcab.invoices i {where}"), params).scalar_one()
    rows = db.execute(text(f"{svc.INVOICE_ROW_SQL} {where} ORDER BY i.created_at DESC, i.id LIMIT :limit OFFSET :off"),
                      {**params, "limit": limit, "off": offset(page, limit)}).mappings().all()
    return {"items": [svc.invoice_row(r) for r in rows], "page": page, "limit": limit, "total": total}


def _month_start(d: date) -> datetime:
    return datetime(d.year, d.month, 1, tzinfo=DHAKA)


def _add_months(d: date, n: int) -> date:
    m = d.year * 12 + d.month - 1 + n
    return date(m // 12, m % 12 + 1, 1)


@router.get("/admin/finance/summary", response_model=Summary, dependencies=[Depends(finance)])
def summary(db: Session = Depends(get_db)):
    today = dhaka_today()
    first = date(today.year, today.month, 1)

    def net(lo: date, hi: date):
        a, b = _month_start(lo), _month_start(hi)
        received = db.execute(text("""SELECT COALESCE(sum(amount_poisha), 0) FROM dcab.payments
                                      WHERE status = 'posted' AND posted_at >= :a AND posted_at < :b"""),
                              {"a": a, "b": b}).scalar_one()
        reversed_ = db.execute(text("""SELECT COALESCE(sum(amount_poisha), 0) FROM dcab.refunds
                                       WHERE approved_at >= :a AND approved_at < :b"""), {"a": a, "b": b}).scalar_one()
        return int(received), int(reversed_)

    received, reversed_ = net(first, _add_months(first, 1))
    months = []
    for k in range(7, -1, -1):
        start = _add_months(first, -k)
        r, v = net(start, _add_months(start, 1))
        months.append({"month": f"{start:%Y-%m}", "net_poisha": r - v})
    pending = db.execute(text("""SELECT count(*) FROM dcab.payments WHERE status = 'pending'
                                 AND (method <> 'sslcommerz' OR note LIKE 'held for review%')""")).scalar_one()
    open_inv = db.execute(text("SELECT count(*) FROM dcab.invoices WHERE status = 'open'")).scalar_one()
    return {"month": f"{first:%Y-%m}", "received_poisha": received, "reversed_poisha": reversed_,
            "net_poisha": received - reversed_, "pending_verification": pending, "open_invoices": open_inv,
            "last_months": months}


@router.get("/admin/finance/daily", response_model=list[DailyRow], dependencies=[Depends(finance)])
def daily(from_: date = Query(..., alias="from"), to: date = Query(...), db: Session = Depends(get_db)):
    if from_ > to:
        raise AppError("bad_date_range", "The start date is after the end date.", 400)
    if (to - from_).days >= 366:
        raise AppError("validation_error", "Choose at most 366 days.", 422,
                       {"fields": [{"field": "to", "message": "at most 366 days after from"}]})
    rows = db.execute(text("""SELECT day, method, payments_count, amount_poisha FROM dcab.finance_daily_v
                              WHERE day BETWEEN :a AND :b ORDER BY day, method"""), {"a": from_, "b": to}).mappings()
    return [dict(r) for r in rows]


@router.get("/admin/finance/payments.csv")
def payments_csv(request: Request, from_: date = Query(..., alias="from"), to: date = Query(...),
                 user: CurrentUser = Depends(finance), db: Session = Depends(get_db)):
    if (to - from_).days >= 366 or from_ > to:
        raise AppError("validation_error", "Choose a range of at most 366 days.", 422)
    lo, hi = _range(from_, to)
    rows = db.execute(text("""
        SELECT 'payment' AS kind, p.posted_at AS at, i.invoice_no, r.receipt_no, p.method, p.amount_poisha,
               COALESCE(p.sslcz_tran_id, p.external_txn_id) AS reference, i.description
        FROM dcab.payments p JOIN dcab.invoices i ON i.id = p.invoice_id
        LEFT JOIN dcab.receipts r ON r.payment_id = p.id
        WHERE p.status = 'posted' AND p.posted_at >= :lo AND p.posted_at < :hi
        UNION ALL
        SELECT 'refund', f.approved_at, i.invoice_no, r.receipt_no, f.method, -f.amount_poisha, f.reference, f.reason
        FROM dcab.refunds f JOIN dcab.payments p ON p.id = f.payment_id JOIN dcab.invoices i ON i.id = p.invoice_id
        LEFT JOIN dcab.receipts r ON r.payment_id = p.id
        WHERE f.approved_at >= :lo AND f.approved_at < :hi
        ORDER BY at, invoice_no"""), {"lo": lo, "hi": hi}).mappings().all()
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["type", "date_dhaka", "invoice_no", "receipt_no", "method", "amount_taka", "reference", "description"])
    for r in rows:
        amount = r["amount_poisha"]
        w.writerow([r["kind"], r["at"].astimezone(DHAKA).strftime("%Y-%m-%d %H:%M"), r["invoice_no"],
                    r["receipt_no"] or "", r["method"], ("-" if amount < 0 else "") + poisha_to_str(abs(amount)),
                    r["reference"] or "", r["description"]])
    write_audit(db, "finance.exported", f"Payments CSV {from_} to {to} exported", user.id, user.role,
                client_ip(request), details={"from": str(from_), "to": str(to), "rows": len(rows)},
                entity_type=None, entity_id=None)
    db.commit()
    return Response(out.getvalue().encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="dcab-payments-{from_}-{to}.csv"',
                             "Cache-Control": "no-store"})
