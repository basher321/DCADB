"""Admin broadcasts, contact inbox and outbox (specs/backend/09_notifications_messages.md contracts 4,
5 and 5b). Broadcasts and outbox: admin. Contact inbox: admin and content editors."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, client_ip, require_permission
from ..core.errors import AppError
from ..core.pagination import like_contains, offset
from ..db import get_db
from ..schemas.contact import ContactOut, ContactPage, ContactPatch, ReplyIn
from ..schemas.notifications import AudienceIn, BroadcastIn, BroadcastOut, CountOut, OutboxPage, OutboxRow
from ..services import broadcast_service, contact_service
from ..services.audit import write_audit
from ..services.outbox_sender import mask_email
from ..integrations.sms import mask_phone

router = APIRouter(prefix="/v1/admin", tags=["admin messages"])
admin = require_permission("broadcasts")
staff = require_permission("messages")


# --- broadcasts -----------------------------------------------------------------------------------------------------

@router.post("/broadcasts/preview", response_model=CountOut, dependencies=[Depends(admin)])
def preview(body: AudienceIn, db: Session = Depends(get_db)):
    return {"count": broadcast_service.count(db, body.audience)}


@router.post("/broadcasts", status_code=201, response_model=BroadcastOut)
def broadcast(body: BroadcastIn, request: Request, user: CurrentUser = Depends(admin), db: Session = Depends(get_db)):
    return broadcast_service.send(db, actor=user, audience=body.audience, title=body.title, body=body.body,
                                  link_url=body.link_url, also_email=body.also_email,
                                  confirm_count=body.confirm_count, ip=client_ip(request))


# --- contact inbox --------------------------------------------------------------------------------------------------

@router.get("/contact-messages", response_model=ContactPage, dependencies=[Depends(staff)])
def inbox(status: Literal["new", "in_progress", "replied", "closed", "spam"] | None = None,
          q: str | None = Query(None, max_length=100), page: int = Query(1, ge=1, le=100000),
          limit: int = Query(25, ge=1, le=100), db: Session = Depends(get_db)):
    items, total = contact_service.inbox(db, status=status, q=q or None, page=page, limit=limit)
    return {"items": items, "page": page, "limit": limit, "total": total}


@router.get("/contact-messages/{message_id}", response_model=ContactOut, dependencies=[Depends(staff)])
def message(message_id: UUID, db: Session = Depends(get_db)):
    return contact_service.get(db, message_id)


@router.patch("/contact-messages/{message_id}", response_model=ContactOut)
def update(message_id: UUID, body: ContactPatch, request: Request, user: CurrentUser = Depends(staff),
           db: Session = Depends(get_db)):
    return contact_service.update(db, actor=user, message_id=message_id, fields=body.model_dump(exclude_unset=True),
                                  ip=client_ip(request))


@router.post("/contact-messages/{message_id}/reply", response_model=ContactOut)
def reply(message_id: UUID, body: ReplyIn, request: Request, user: CurrentUser = Depends(staff),
          db: Session = Depends(get_db)):
    return contact_service.reply(db, actor=user, message_id=message_id, message=body.message, ip=client_ip(request))


# --- outbox ---------------------------------------------------------------------------------------------------------

OUTBOX_COLUMNS = ("id, channel, to_address, template, subject, status, attempts, next_attempt_at, sent_at, last_error, "
                  "is_mandatory, payload - 'link_enc' AS payload, created_at")


def _outbox_row(r) -> dict:
    d = dict(r)
    d["to_address"] = mask_email(d["to_address"]) if d["channel"] == "email" else mask_phone(d["to_address"])
    return d


@router.get("/outbox", response_model=OutboxPage, dependencies=[Depends(admin)])
def outbox(status: Literal["queued", "sending", "sent", "failed", "cancelled"] | None = None,
           channel: Literal["email", "sms"] | None = None, q: str | None = Query(None, max_length=100),
           page: int = Query(1, ge=1, le=100000), limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    p = {"s": status, "c": channel, "like": like_contains(q) if q else None}
    where = """WHERE (CAST(:s AS text) IS NULL OR status = :s) AND (CAST(:c AS text) IS NULL OR channel = :c)
                 AND (CAST(:like AS text) IS NULL OR to_address ILIKE :like ESCAPE '\\' OR template ILIKE :like ESCAPE '\\'
                      OR subject ILIKE :like ESCAPE '\\')"""
    total = db.execute(text(f"SELECT count(*) FROM dcab.outbound_messages {where}"), p).scalar_one()
    rows = db.execute(text(f"SELECT {OUTBOX_COLUMNS} FROM dcab.outbound_messages {where} "
                           "ORDER BY created_at DESC, id LIMIT :l OFFSET :o"),
                      {**p, "l": limit, "o": offset(page, limit)}).mappings().all()
    return {"items": [_outbox_row(r) for r in rows], "page": page, "limit": limit, "total": total}


def _outbox_change(db: Session, message_id, sql: str, allowed: tuple, action: str, user, ip):
    row = db.execute(text("SELECT status FROM dcab.outbound_messages WHERE id = :i FOR UPDATE"),
                     {"i": str(message_id)}).scalar_one_or_none()
    if row is None:
        raise AppError("not_found", "No such message.", 404)
    if row not in allowed:
        raise AppError("invalid_status", f"This message is {row}.", 409, {"status": row})
    db.execute(text(f"UPDATE dcab.outbound_messages SET {sql} WHERE id = :i"), {"i": str(message_id)})
    write_audit(db, action, f"Outbound message {action.split('.')[1]}", user.id, user.role, ip,
                entity_type="outbound_message", entity_id=message_id)
    db.commit()
    r = db.execute(text(f"SELECT {OUTBOX_COLUMNS} FROM dcab.outbound_messages WHERE id = :i"),
                   {"i": str(message_id)}).mappings().one()
    return _outbox_row(r)


@router.post("/outbox/{message_id}/retry", response_model=OutboxRow)
def retry(message_id: UUID, request: Request, user: CurrentUser = Depends(admin), db: Session = Depends(get_db)):
    return _outbox_change(db, message_id, "status = 'queued', attempts = 0, next_attempt_at = now()", ("failed",),
                          "outbox.retried", user, client_ip(request))


@router.post("/outbox/{message_id}/cancel", response_model=OutboxRow)
def cancel(message_id: UUID, request: Request, user: CurrentUser = Depends(admin), db: Session = Depends(get_db)):
    return _outbox_change(db, message_id, "status = 'cancelled', last_error = COALESCE(last_error, 'cancelled by staff')",
                          ("queued", "failed"), "outbox.cancelled", user, client_ip(request))
