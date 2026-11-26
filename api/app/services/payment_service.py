"""Payments (specs/backend/06_finance.md), mapped onto the DB-05 tables (plan section 0):
payments.status pending / posted / failed / rejected; online payments use method sslcommerz and
sslcz_tran_id; reversals are rows in refunds; receipts use the DB-08 table.

An online payment is posted only by process(), after the validation API confirmed status, tran_id,
BDT and the exact amount. post() runs the posting, receipt, fulfilment, notification and audit in
the caller's transaction (inside a savepoint), so they commit together or not at all.
"""
import hashlib
import json
import os
import secrets

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core import storage
from ..core.auth import PUBLIC_BASE_URL
from ..core.config import GatewayNotConfigured, gateway_config
from ..core.errors import AppError
from ..integrations import sslcommerz as gw
from .audit import write_audit
from .fulfilment import FulfilmentError, run as run_fulfilment
from .notify import notify

TRAN_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
HELD_NOTE = "held for review: high risk"
MANUAL_METHODS = {"bkash": "bkash_manual", "nagad": "nagad_manual", "rocket": "rocket_manual",
                  "bank_transfer": "bank_manual"}
REFUND_METHOD = {"sslcommerz": "sslcommerz", "bkash_manual": "bkash", "nagad_manual": "nagad",
                 "rocket_manual": "rocket", "bank_manual": "bank", "cash": "cash"}
FINANCE_ROLES = ("finance", "admin", "super_admin")
PAYMENT_SELECT = """SELECT p.*, i.invoice_no, i.user_id AS payer_id, i.purpose, i.description, i.total_poisha,
                           i.status AS invoice_status, i.application_id, i.membership_period_id,
                           i.change_request_id, i.member_id
                    FROM dcab.payments p JOIN dcab.invoices i ON i.id = p.invoice_id"""


# --- small helpers --------------------------------------------------------------------------------------------------

def new_tran_id() -> str:
    return "DCAB" + "".join(secrets.choice(TRAN_ALPHABET) for _ in range(20))


def callback_urls() -> dict:
    """Host adaptation: the API has its own address (api.dcaban.org), not PUBLIC_BASE_URL (the website)."""
    base = (os.environ.get("API_PUBLIC_URL") or "https://api.dcaban.org").rstrip("/")
    return {k: f"{base}/v1/payments/sslcommerz/{k}" for k in ("success", "fail", "cancel", "ipn")}


def portal_redirect(result: str) -> str:
    return f"{PUBLIC_BASE_URL or 'https://dcaban.org'}/member?tab=finance&payment={result}"


def awaiting_verification(p) -> bool:
    """The spec's pending_verification: manual payments, and online payments held for high risk."""
    return p["status"] == "pending" and (p["method"] != "sslcommerz" or (p["note"] or "").startswith("held for review"))


def notify_finance(db: Session, title: str, body: str) -> None:
    ids = db.execute(text("SELECT id FROM dcab.users WHERE role IN ('finance', 'admin', 'super_admin') "
                          "AND status = 'active' ORDER BY id LIMIT 50")).scalars().all()
    for uid in ids:
        notify(db, user_id=uid, kind="payment", template="payment.alert", title=title, body=body,
               link_url="/admin")


def own_invoice(db: Session, user_id, invoice_id, lock: bool = False):
    row = db.execute(text("SELECT * FROM dcab.invoices WHERE id = :i AND user_id = :u"
                          + (" FOR UPDATE" if lock else "")),
                     {"i": str(invoice_id), "u": user_id}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such invoice.", 404)
    return row


def get_payment(db: Session, payment_id, lock: bool = False):
    row = db.execute(text(f"{PAYMENT_SELECT} WHERE p.id = :p" + (" FOR UPDATE OF p" if lock else "")),
                     {"p": str(payment_id)}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such payment.", 404)
    return row


def _invoice_open(inv) -> None:
    if inv["status"] != "open":
        raise AppError("invoice_not_open", f"This invoice is {inv['status']}.", 409, {"status": inv["status"]})


# --- gateway events -------------------------------------------------------------------------------------------------

def record_event(db: Session, kind: str, payload: dict, note: str | None = None) -> tuple:
    """Store a gateway message once (payload_sha256 is unique). Returns (event id, is_new)."""
    clean = gw.strip_credentials(payload)
    canonical = json.dumps({"kind": kind, "payload": clean}, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    eid = db.execute(text("""INSERT INTO dcab.gateway_events (kind, tran_id, val_id, payload, payload_sha256, note)
                             VALUES (:k, :t, :v, CAST(:p AS jsonb), :h, :n)
                             ON CONFLICT (payload_sha256) DO NOTHING RETURNING id"""),
                     {"k": kind, "t": str(clean.get("tran_id") or "")[:64] or None,
                      "v": str(clean.get("val_id") or "")[:100] or None, "p": json.dumps(clean), "h": digest,
                      "n": note}).scalar_one_or_none()
    if eid is not None:
        return eid, True
    return db.execute(text("SELECT id FROM dcab.gateway_events WHERE payload_sha256 = :h"),
                      {"h": digest}).scalar_one(), False


def finish_event(db: Session, event_id, result: str, payment_id=None, note: str | None = None) -> None:
    if event_id is None:
        return
    db.execute(text("""UPDATE dcab.gateway_events SET result = :r, processed_at = now(), payment_id = :p,
                       note = COALESCE(:n, note) WHERE id = :e AND result = 'pending'"""),
               {"r": result, "p": payment_id, "n": (note or None) and note[:500], "e": event_id})


def signature_note(db: Session, form: dict) -> str:
    try:
        cfg = gateway_config(db)
    except GatewayNotConfigured:
        return "signature: not checked (gateway not set up)"
    if not form.get("verify_sign"):
        return "signature: absent"
    return "signature: valid" if gw.verify_sign(form, cfg.store_password) else "signature: invalid"


# --- starting an online payment -------------------------------------------------------------------------------------

def start_online(db: Session, *, user, invoice_id) -> str:
    inv = own_invoice(db, user.id, invoice_id, lock=True)
    _invoice_open(inv)
    try:
        cfg = gateway_config(db)
    except GatewayNotConfigured:
        raise AppError("gateway_not_configured", "Online payment is not available yet.", 503) from None
    tran_id = new_tran_id()
    pid = db.execute(text("""INSERT INTO dcab.payments (invoice_id, method, amount_poisha, sslcz_tran_id, submitted_by)
                             VALUES (:i, 'sslcommerz', :a, :t, :u) RETURNING id"""),
                     {"i": inv["id"], "a": inv["total_poisha"], "t": tran_id, "u": user.id}).scalar_one()
    write_audit(db, "payment.started", f"Online payment started for {inv['invoice_no']}", user.id, user.role, None,
                details={"tran_id": tran_id}, entity_type="payment", entity_id=pid)
    db.commit()  # the payment exists before the member leaves for the gateway
    person = db.execute(text("SELECT full_name, email, phone FROM dcab.users WHERE id = :u"),
                        {"u": user.id}).mappings().one()
    city = db.execute(text("SELECT city FROM dcab.members WHERE user_id = :u"), {"u": user.id}).scalar_one_or_none()
    category = "Event" if inv["purpose"] in ("event_fee", "training_fee") else "Membership"
    try:
        return gw.init_session(cfg, tran_id=tran_id, amount_poisha=inv["total_poisha"],
                               product_name=inv["description"], product_category=category,
                               customer={"name": person["full_name"], "email": person["email"],
                                         "phone": (person["phone"] or "").replace("+88", "") or None, "city": city},
                               urls=callback_urls(), value_a=str(pid))
    except gw.GatewayError as e:
        db.execute(text("UPDATE dcab.payments SET status = 'failed', failure_reason = :r WHERE id = :p "
                        "AND status = 'pending'"), {"r": f"gateway: {e}"[:300], "p": pid})
        db.commit()
        raise AppError("gateway_unavailable", "The payment gateway is not available right now. Please try again.",
                       502) from None


# --- process / post -------------------------------------------------------------------------------------------------

def _fail(db: Session, payment_id, reason: str, status: str = "failed") -> None:
    db.execute(text("UPDATE dcab.payments SET status = :s, failure_reason = :r WHERE id = :p AND status = 'pending'"),
               {"s": status, "r": reason[:300], "p": payment_id})


def post(db: Session, payment_id, *, verified_by=None, gateway: dict | None = None) -> str:
    """Post a pending payment; runs in a savepoint of the caller's transaction (no commit here).
    Returns the receipt number. Any failure undoes everything inside the savepoint."""
    with db.begin_nested():
        p = get_payment(db, payment_id, lock=True)
        sets = ["status = 'posted'", "posted_at = now()"]
        params = {"p": p["id"], "v": verified_by}
        if verified_by is not None:
            sets += ["verified_by = :v", "verified_at = now()"]
        if gateway:
            sets += ["sslcz_val_id = COALESCE(:val, sslcz_val_id)", "sslcz_bank_tran_id = COALESCE(:bank, sslcz_bank_tran_id)",
                     "sslcz_card_type = COALESCE(:card, sslcz_card_type)"]
            params.update(val=gateway.get("val_id"), bank=gateway.get("bank_tran_id"), card=gateway.get("card_type"))
        db.execute(text(f"UPDATE dcab.payments SET {', '.join(sets)} WHERE id = :p"), params)  # DB pays the invoice
        receipt_no = db.execute(text("INSERT INTO dcab.receipts (payment_id) VALUES (:p) RETURNING receipt_no"),
                                {"p": p["id"]}).scalar_one()
        inv = db.execute(text("SELECT * FROM dcab.invoices WHERE id = :i"), {"i": p["invoice_id"]}).mappings().one()
        run_fulfilment(db, inv)
        notify(db, user_id=p["payer_id"], kind="payment", template="payment.receipt",
               title=f"Payment received - receipt {receipt_no}",
               body=f"We received {gw.poisha_to_str(p['total_poisha'])} BDT for {p['description']} "
                    f"(invoice {p['invoice_no']}). Your receipt {receipt_no} is in your member portal.",
               mandatory=True)
        role = None
        if verified_by is not None:
            role = db.execute(text("SELECT role FROM dcab.users WHERE id = :u"), {"u": verified_by}).scalar_one()
        write_audit(db, "payment.posted", f"Payment for {p['invoice_no']} posted; receipt {receipt_no}", verified_by,
                    role, None, details={"method": p["method"], "amount_poisha": p["amount_poisha"],
                                         "receipt_no": receipt_no, "invoice_no": p["invoice_no"]},
                    entity_type="payment", entity_id=p["id"])
    return receipt_no


def process(db: Session, tran_id: str | None, val_id: str | None, event_id=None) -> str:
    """The only way an online payment is posted. Commits. Returns posted, pending, failed,
    duplicate, rejected or error."""
    p = db.execute(text(f"{PAYMENT_SELECT} WHERE p.sslcz_tran_id = :t FOR UPDATE OF p"),
                   {"t": tran_id or ""}).mappings().first() if tran_id else None
    if p is None:
        finish_event(db, event_id, "rejected", note="unknown tran_id")
        db.commit()
        return "rejected"
    if p["status"] == "posted":
        finish_event(db, event_id, "duplicate", p["id"])
        db.commit()
        return "duplicate"
    if p["status"] != "pending" or awaiting_verification(p):
        finish_event(db, event_id, "duplicate" if awaiting_verification(p) else "rejected", p["id"],
                     note=f"payment is {p['status']}")
        db.commit()
        return "pending" if awaiting_verification(p) else "rejected"
    if not val_id:
        finish_event(db, event_id, "rejected", p["id"], note="no val_id")
        db.commit()
        return "rejected"
    try:
        cfg = gateway_config(db)
        answer = gw.validate(cfg, val_id)
    except (GatewayNotConfigured, gw.GatewayError) as e:
        finish_event(db, event_id, "error", p["id"], note=f"validation not possible: {e}")
        db.commit()
        return "error"
    vid, _ = record_event(db, "validation", answer)

    problem = None
    status = str(answer.get("status", "")).upper()
    currency = str(answer.get("currency_type") or answer.get("currency") or "").upper()
    try:
        amount = gw.str_to_poisha(answer.get("currency_amount") if answer.get("currency_type") else answer.get("amount"))
    except (TypeError, ValueError):
        amount = None
    if status not in ("VALID", "VALIDATED"):
        problem = f"validation status {status or 'missing'}"
    elif str(answer.get("tran_id")) != p["sslcz_tran_id"]:
        problem = "tran_id does not match"
    elif currency != "BDT":
        problem = f"currency {currency or 'missing'}"
    elif amount != p["total_poisha"]:
        problem = "amount does not match the invoice"
    if problem:
        _fail(db, p["id"], f"not confirmed: {problem}")
        finish_event(db, event_id, "rejected", p["id"], note=problem)
        finish_event(db, vid, "rejected", p["id"], note=problem)
        notify_finance(db, f"Online payment could not be confirmed: {p['sslcz_tran_id']}",
                       f"Invoice {p['invoice_no']}: {problem}.")
        db.commit()
        return "failed"
    if p["invoice_status"] != "open":
        _fail(db, p["id"], "invoice already paid" if p["invoice_status"] == "paid" else f"invoice {p['invoice_status']}")
        finish_event(db, event_id, "rejected", p["id"], note="invoice not open")
        finish_event(db, vid, "rejected", p["id"], note="invoice not open")
        notify_finance(db, f"Payment to refund: {p['sslcz_tran_id']}",
                       f"Invoice {p['invoice_no']} was already {p['invoice_status']}; this second payment was confirmed "
                       "by the gateway and must be refunded.")
        db.commit()
        return "failed"
    gateway = {"val_id": answer.get("val_id") or val_id, "bank_tran_id": answer.get("bank_tran_id"),
               "card_type": str(answer.get("card_type") or "")[:60] or None}
    if str(answer.get("risk_level", "0")) == "1":
        db.execute(text("""UPDATE dcab.payments SET note = :n, sslcz_val_id = :val, sslcz_bank_tran_id = :bank,
                           sslcz_card_type = :card WHERE id = :p"""),
                   {"n": HELD_NOTE, "val": gateway["val_id"], "bank": gateway["bank_tran_id"],
                    "card": gateway["card_type"], "p": p["id"]})
        finish_event(db, event_id, "applied", p["id"], note=HELD_NOTE)
        finish_event(db, vid, "applied", p["id"], note=HELD_NOTE)
        notify_finance(db, f"Online payment held for review: {p['sslcz_tran_id']}",
                       f"Invoice {p['invoice_no']}: the gateway marked this payment high risk. Check it before verifying.")
        write_audit(db, "payment.held", f"Online payment for {p['invoice_no']} held (high risk)", None, None, None,
                    entity_type="payment", entity_id=p["id"])
        db.commit()
        return "pending"
    try:
        post(db, p["id"], gateway=gateway)
    except Exception as e:  # the savepoint already undid the posting (FulfilmentError or a DB guard)
        reason = str(e) if isinstance(e, FulfilmentError) else "posting failed"
        finish_event(db, event_id, "rejected", p["id"], note=f"not posted: {reason}")
        finish_event(db, vid, "rejected", p["id"], note=f"not posted: {reason}")
        notify_finance(db, f"Online payment not posted: {p['sslcz_tran_id']}",
                       f"Invoice {p['invoice_no']}: the gateway confirmed the payment but it could not be posted "
                       f"({reason}). Please check and refund if needed.")
        db.commit()
        return "rejected"
    finish_event(db, event_id, "applied", p["id"])
    finish_event(db, vid, "applied", p["id"])
    db.commit()
    return "posted"


def redirect_failed(db: Session, tran_id: str | None, kind: str, event_id) -> None:
    """fail / cancel redirect: a pending, not held online payment becomes failed; never a posted one."""
    p = db.execute(text(f"{PAYMENT_SELECT} WHERE p.sslcz_tran_id = :t FOR UPDATE OF p"),
                   {"t": tran_id or ""}).mappings().first() if tran_id else None
    if p is None:
        finish_event(db, event_id, "rejected", note="unknown tran_id")
    elif p["status"] == "pending" and not awaiting_verification(p):
        _fail(db, p["id"], "cancelled by payer" if kind == "cancel" else "failed at the gateway")
        finish_event(db, event_id, "applied", p["id"])
    else:
        finish_event(db, event_id, "duplicate", p["id"], note=f"payment is {p['status']}")
    db.commit()


# --- manual and cash ------------------------------------------------------------------------------------------------

def submit_manual(db: Session, *, user, invoice_id, method: str, reference: str, account: str | None, proof, ip):
    inv = own_invoice(db, user.id, invoice_id, lock=True)
    _invoice_open(inv)
    db_method = MANUAL_METHODS[method]
    used = db.execute(text("""SELECT 1 FROM dcab.payments WHERE method = :m AND upper(external_txn_id) = upper(:r)
                              AND status IN ('pending', 'posted')"""), {"m": db_method, "r": reference}).first()
    if used:
        raise AppError("reference_used", "This transaction ID has already been submitted.", 409)
    pid = db.execute(text("""INSERT INTO dcab.payments (invoice_id, method, amount_poisha, external_txn_id,
                                                        payer_account, submitted_by)
                             VALUES (:i, :m, :a, :r, :acc, :u) RETURNING id"""),
                     {"i": inv["id"], "m": db_method, "a": inv["total_poisha"], "r": reference, "acc": account,
                      "u": user.id}).scalar_one()
    details = {"method": db_method, "reference": reference}
    if proof is not None:
        stored = storage.save_upload(proof, f"private/payment-proofs/{pid}")
        details["proof_sha256"] = stored.sha256
    write_audit(db, "payment.manual_submitted", f"Manual payment submitted for {inv['invoice_no']}", user.id,
                user.role, ip, details=details, entity_type="payment", entity_id=pid)
    notify_finance(db, f"Manual payment to verify: {inv['invoice_no']}",
                   f"{method} transaction {reference} for {gw.poisha_to_str(inv['total_poisha'])} BDT is waiting.")
    db.commit()
    return pid


def proof_path(payment_id):
    try:
        folder = storage.path_for(f"private/payment-proofs/{payment_id}/x").parent
    except ValueError:
        return None
    if not folder.is_dir():
        return None
    files = sorted(p for p in folder.iterdir() if p.is_file() and not p.name.startswith("."))
    return files[-1] if files else None


def verify(db: Session, *, actor, payment_id, ip) -> str:
    p = get_payment(db, payment_id, lock=True)
    if not awaiting_verification(p):
        raise AppError("invalid_status", "Only a payment waiting for verification can be verified.", 409,
                       {"status": p["status"]})
    if p["invoice_status"] != "open":
        raise AppError("invoice_not_open", f"The invoice is {p['invoice_status']}; decline this payment instead.", 409)
    try:
        receipt_no = post(db, p["id"], verified_by=actor.id)
    except FulfilmentError as e:
        raise AppError("fulfilment_failed", f"The payment cannot be posted: {e}.", 409) from None
    write_audit(db, "payment.verified", f"Payment for {p['invoice_no']} verified", actor.id, actor.role, ip,
                entity_type="payment", entity_id=p["id"])
    db.commit()
    return receipt_no


def decline(db: Session, *, actor, payment_id, reason: str, ip) -> None:
    p = get_payment(db, payment_id, lock=True)
    if not awaiting_verification(p):
        raise AppError("invalid_status", "Only a payment waiting for verification can be declined.", 409,
                       {"status": p["status"]})
    _fail(db, p["id"], reason, status="rejected")
    notify(db, user_id=p["payer_id"], kind="payment", template="payment.declined",
           title=f"Your payment for {p['invoice_no']} was not accepted", body=reason)
    write_audit(db, "payment.declined", f"Payment for {p['invoice_no']} declined", actor.id, actor.role, ip,
                details={"reason": reason}, entity_type="payment", entity_id=p["id"])
    db.commit()


def record_cash(db: Session, *, actor, invoice_id, reference: str, ip) -> tuple:
    inv = db.execute(text("SELECT * FROM dcab.invoices WHERE id = :i FOR UPDATE"), {"i": str(invoice_id)}).mappings().first()
    if inv is None:
        raise AppError("not_found", "No such invoice.", 404)
    _invoice_open(inv)
    pid = db.execute(text("""INSERT INTO dcab.payments (invoice_id, method, amount_poisha, note, submitted_by)
                             VALUES (:i, 'cash', :a, :n, :u) RETURNING id"""),
                     {"i": inv["id"], "a": inv["total_poisha"], "n": f"cash: {reference}"[:500], "u": actor.id}).scalar_one()
    try:
        receipt_no = post(db, pid, verified_by=actor.id)
    except FulfilmentError as e:
        raise AppError("fulfilment_failed", f"The payment cannot be posted: {e}.", 409) from None
    write_audit(db, "payment.cash_recorded", f"Cash payment recorded for {inv['invoice_no']}", actor.id, actor.role,
                ip, details={"reference": reference}, entity_type="payment", entity_id=pid)
    db.commit()
    return pid, receipt_no


# --- refunds --------------------------------------------------------------------------------------------------------

def refunded_poisha(db: Session, payment_id) -> int:
    return db.execute(text("SELECT COALESCE(sum(amount_poisha), 0) FROM dcab.refunds WHERE payment_id = :p"),
                      {"p": payment_id}).scalar_one()


def reverse(db: Session, *, actor, payment_id, kind: str, reason: str, ip):
    p = get_payment(db, payment_id, lock=True)
    if p["status"] != "posted" or refunded_poisha(db, p["id"]) > 0:
        raise AppError("not_reversible", "Only a posted payment that has not been reversed can be reversed.", 409)
    reference = None
    if p["method"] == "sslcommerz" and kind == "refund":
        try:
            cfg = gateway_config(db)
            answer = gw.refund(cfg, bank_tran_id=p["sslcz_bank_tran_id"] or "", refund_trans_id=new_tran_id()[:30],
                               amount_poisha=p["amount_poisha"], remarks=reason)
        except (GatewayNotConfigured, gw.GatewayError):
            raise AppError("gateway_unavailable", "The gateway refund did not go through; nothing was recorded.",
                           502) from None
        reference = str(answer.get("refund_ref_id") or "")[:100] or None
    rid = db.execute(text("""INSERT INTO dcab.refunds (payment_id, amount_poisha, reason, method, reference, approved_by)
                             VALUES (:p, :a, :r, :m, :ref, :me) RETURNING id"""),
                     {"p": p["id"], "a": p["amount_poisha"], "r": f"{kind}: {reason}"[:500],
                      "m": REFUND_METHOD[p["method"]], "ref": reference, "me": actor.id}).scalar_one()
    notify(db, user_id=p["payer_id"], kind="payment", template="payment.refunded",
           title=f"Refund for {p['invoice_no']}",
           body=f"{gw.poisha_to_str(p['amount_poisha'])} BDT for {p['description']} has been refunded ({kind}).")
    write_audit(db, "payment.reversed", f"Payment for {p['invoice_no']} reversed ({kind})", actor.id, actor.role, ip,
                details={"kind": kind, "reason": reason, "refund_id": str(rid), "reference": reference},
                entity_type="payment", entity_id=p["id"])
    db.commit()
    return rid, reference


# --- jobs -----------------------------------------------------------------------------------------------------------

def cancel_stale(db: Session) -> int:
    ids = db.execute(text("""UPDATE dcab.payments SET status = 'failed', failure_reason = 'abandoned (stale)'
                             WHERE method = 'sslcommerz' AND status = 'pending' AND sslcz_val_id IS NULL
                               AND created_at < now() - interval '2 hours' RETURNING id""")).scalars().all()
    write_audit(db, "payment.stale_batch", f"{len(ids)} unfinished online payments cancelled", None, None, None,
                details={"count": len(ids)}, entity_type="payment", entity_id=None)
    db.commit()
    return len(ids)


def reconcile(db: Session) -> dict:
    counts = {"posted": 0, "pending": 0, "failed": 0}
    rows = db.execute(text("""SELECT sslcz_tran_id FROM dcab.payments
                              WHERE method = 'sslcommerz' AND status = 'pending' AND sslcz_val_id IS NULL
                                AND created_at < now() - interval '30 minutes'
                                AND created_at > now() - interval '48 hours'
                              ORDER BY created_at LIMIT 200""")).scalars().all()
    try:
        cfg = gateway_config(db)
    except GatewayNotConfigured:
        return {**counts, "pending": len(rows)}
    for tran_id in rows:
        try:
            answer = gw.query_by_tran_id(cfg, tran_id)
        except gw.GatewayError:
            counts["pending"] += 1
            continue
        elements = answer.get("element") or []
        valid = next((e for e in elements if str(e.get("status", "")).upper() in ("VALID", "VALIDATED")), None)
        if valid is None:
            failed = elements and all(str(e.get("status", "")).upper() == "FAILED" for e in elements)
            if failed:
                _fail(db, db.execute(text("SELECT id FROM dcab.payments WHERE sslcz_tran_id = :t"),
                                     {"t": tran_id}).scalar_one(), "failed at the gateway (reconcile)")
                db.commit()
                counts["failed"] += 1
            else:
                counts["pending"] += 1
            continue
        result = process(db, tran_id, valid.get("val_id"))
        counts["posted" if result == "posted" else "failed" if result in ("failed", "rejected") else "pending"] += 1
    write_audit(db, "payment.reconcile_batch", "Online payments reconciled with the gateway", None, None, None,
                details=counts, entity_type="payment", entity_id=None)
    db.commit()
    return counts


# --- reading (member and finance lists) -----------------------------------------------------------------------------

PAYMENT_ROW_SQL = """SELECT p.id, p.invoice_id, i.invoice_no, p.method, p.amount_poisha, p.status, p.note,
                            COALESCE(p.external_txn_id, p.sslcz_tran_id) AS reference, p.payer_account,
                            p.failure_reason, p.created_at, p.posted_at, r.receipt_no,
                            COALESCE((SELECT sum(f.amount_poisha) FROM dcab.refunds f WHERE f.payment_id = p.id), 0)
                              AS refunded_poisha
                     FROM dcab.payments p JOIN dcab.invoices i ON i.id = p.invoice_id
                     LEFT JOIN dcab.receipts r ON r.payment_id = p.id"""

INVOICE_ROW_SQL = """SELECT i.id, i.invoice_no, i.purpose, i.description, i.total_poisha, i.status, i.created_at,
                            i.paid_at, i.user_id, r.receipt_no,
                            EXISTS (SELECT 1 FROM dcab.payments pp JOIN dcab.refunds f ON f.payment_id = pp.id
                                    WHERE pp.invoice_id = i.id AND pp.status = 'posted') AS refunded
                     FROM dcab.invoices i
                     LEFT JOIN dcab.payments pp2 ON pp2.invoice_id = i.id AND pp2.status = 'posted'
                     LEFT JOIN dcab.receipts r ON r.payment_id = pp2.id"""


def payment_row(r) -> dict:
    d = dict(r)
    d["awaiting_verification"] = awaiting_verification(d)
    return {k: d[k] for k in ("id", "invoice_id", "invoice_no", "method", "amount_poisha", "status",
                              "awaiting_verification", "reference", "payer_account", "failure_reason", "note",
                              "refunded_poisha", "created_at", "posted_at", "receipt_no")}


def invoice_row(r) -> dict:
    from ..core.money import format_taka
    return {"id": r["id"], "invoice_no": r["invoice_no"], "purpose": r["purpose"], "description": r["description"],
            "total_poisha": r["total_poisha"], "amount_display": format_taka(r["total_poisha"]), "status": r["status"],
            "refunded": bool(r["refunded"]), "created_at": r["created_at"], "paid_at": r["paid_at"],
            "receipt_no": r["receipt_no"]}


def payments_of_invoice(db: Session, invoice_id):
    rows = db.execute(text(f"{PAYMENT_ROW_SQL} WHERE p.invoice_id = :i ORDER BY p.created_at DESC, p.id"),
                      {"i": str(invoice_id)}).mappings().all()
    return [payment_row(r) for r in rows]
