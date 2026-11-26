"""Admin events: CRUD, covers, publish/complete/cancel, registrations, CSV, promote, check-in and
attendance certificates (specs/backend/07_events_training.md contracts 5 and 6). Event staff =
require_roles("admin", "content_editor"); super_admin always passes."""
import csv
import io
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.auth import api_base, CurrentUser, client_ip, require_roles
from ..core.pagination import like_contains, offset
from ..db import get_db
from ..schemas.certificates import IssueOut
from ..schemas.events import (AdminEvent, AdminEventPage, AdminRegistrationPage, CancelEventIn, CheckInIn, CheckInOut,
                              EventCreate, EventFields, EventStatus, RegStatus)
from ..services import certificate_service, checkin_service, event_service, registration_service
from ..services.audit import write_audit

router = APIRouter(prefix="/v1/admin", tags=["admin events"])
staff = require_roles("admin", "content_editor")


def _base(request: Request) -> str:
    return api_base(request)


def _one(db, event_id, request):
    return event_service.admin_out(event_service.get_admin(db, event_id), _base(request))


@router.post("/events", status_code=201, response_model=AdminEvent)
def create_event(body: EventCreate, request: Request, user: CurrentUser = Depends(staff), db: Session = Depends(get_db)):
    eid = event_service.create(db, actor=user, fields=body.model_dump(exclude_unset=True), ip=client_ip(request))
    return _one(db, eid, request)


@router.patch("/events/{event_id}", response_model=AdminEvent)
def update_event(event_id: UUID, body: EventFields, request: Request, user: CurrentUser = Depends(staff),
                 db: Session = Depends(get_db)):
    event_service.update(db, actor=user, event_id=event_id, fields=body.model_dump(exclude_unset=True),
                         ip=client_ip(request))
    return _one(db, event_id, request)


@router.post("/events/{event_id}/cover", response_model=AdminEvent)
def event_cover(event_id: UUID, request: Request, file: UploadFile = File(...), user: CurrentUser = Depends(staff),
                db: Session = Depends(get_db)):
    event_service.set_cover(db, actor=user, event_id=event_id, fileobj=file.file, ip=client_ip(request))
    return _one(db, event_id, request)


def _status_route(action: Literal["publish", "complete"]):
    def handler(event_id: UUID, request: Request, user: CurrentUser = Depends(staff), db: Session = Depends(get_db)):
        event_service.set_status(db, actor=user, event_id=event_id, action=action, ip=client_ip(request))
        return _one(db, event_id, request)
    handler.__name__ = f"{action}_event"
    return handler


for _a in ("publish", "complete"):
    router.add_api_route(f"/events/{{event_id}}/{_a}", _status_route(_a), methods=["POST"], response_model=AdminEvent)


@router.post("/events/{event_id}/cancel", response_model=AdminEvent)
def cancel_event(event_id: UUID, body: CancelEventIn, request: Request, user: CurrentUser = Depends(staff),
                 db: Session = Depends(get_db)):
    event_service.cancel(db, actor=user, event_id=event_id, reason=" ".join(body.reason.split()), ip=client_ip(request))
    return _one(db, event_id, request)


@router.get("/events", response_model=AdminEventPage, dependencies=[Depends(staff)])
def list_events(request: Request, status: EventStatus | None = None, when: Literal["upcoming", "past"] | None = None,
                q: str | None = Query(None, max_length=100), page: int = Query(1, ge=1, le=100000),
                limit: int = Query(25, ge=1, le=100), db: Session = Depends(get_db)):
    rows, total = event_service.admin_list(db, status=status, when=when, q=q or None, page=page, limit=limit)
    return {"items": [event_service.admin_out(r, _base(request)) for r in rows], "page": page, "limit": limit,
            "total": total}


REG_SQL = """SELECT r.id, COALESCE(m.display_name, u.full_name, r.guest_name) AS name,
                    COALESCE(u.email, r.guest_email) AS email, COALESCE(u.phone, r.guest_phone) AS phone,
                    (r.user_id IS NULL) AS is_guest, r.status, r.ticket_code, r.fee_poisha, r.created_at,
                    a.checked_in_at
             FROM dcab.event_registrations r LEFT JOIN dcab.users u ON u.id = r.user_id
             LEFT JOIN dcab.members m ON m.id = r.member_id
             LEFT JOIN dcab.event_attendance a ON a.registration_id = r.id"""


def _reg_where(event_id, status, q):
    params = {"e": str(event_id), "s": status, "like": like_contains(q) if q else None}
    where = """WHERE r.event_id = :e AND (CAST(:s AS text) IS NULL OR r.status = :s)
                 AND (CAST(:like AS text) IS NULL OR COALESCE(m.display_name, u.full_name, r.guest_name) ILIKE :like
                      ESCAPE '\\' OR COALESCE(u.email, r.guest_email) ILIKE :like ESCAPE '\\'
                      OR r.ticket_code ILIKE :like ESCAPE '\\')"""
    return where, params


@router.get("/events/{event_id}/registrations", response_model=AdminRegistrationPage, dependencies=[Depends(staff)])
def registrations(event_id: UUID, status: RegStatus | None = None, q: str | None = Query(None, max_length=100),
                  page: int = Query(1, ge=1, le=100000), limit: int = Query(50, ge=1, le=200),
                  db: Session = Depends(get_db)):
    event_service.get_admin(db, event_id)
    where, params = _reg_where(event_id, status, q)
    total = db.execute(text(f"""SELECT count(*) FROM dcab.event_registrations r LEFT JOIN dcab.users u ON u.id = r.user_id
                                LEFT JOIN dcab.members m ON m.id = r.member_id {where}"""), params).scalar_one()
    rows = db.execute(text(f"{REG_SQL} {where} ORDER BY r.created_at, r.id LIMIT :l OFFSET :o"),
                      {**params, "l": limit, "o": offset(page, limit)}).mappings().all()
    return {"items": [dict(r) for r in rows], "page": page, "limit": limit, "total": total}


@router.get("/events/{event_id}/registrations.csv")
def registrations_csv(event_id: UUID, request: Request, user: CurrentUser = Depends(staff),
                      db: Session = Depends(get_db)):
    e = event_service.get_admin(db, event_id)
    where, params = _reg_where(event_id, None, None)
    rows = db.execute(text(f"{REG_SQL} {where} ORDER BY r.created_at, r.id"), params).mappings().all()
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["name", "email", "phone", "status", "ticket_code", "checked_in_at"])
    for r in rows:
        w.writerow([r["name"], r["email"], r["phone"] or "", r["status"], r["ticket_code"],
                    r["checked_in_at"].isoformat() if r["checked_in_at"] else ""])
    write_audit(db, "event.exported", f"Registrations of {e['title']} exported", user.id, user.role,
                client_ip(request), details={"rows": len(rows)}, entity_type="event", entity_id=e["id"])
    db.commit()
    return Response(out.getvalue().encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{e["slug"]}-registrations.csv"',
                             "Cache-Control": "no-store"})


@router.post("/registrations/{registration_id}/promote")
def promote(registration_id: UUID, request: Request, user: CurrentUser = Depends(staff), db: Session = Depends(get_db)):
    return registration_service.promote(db, actor=user, registration_id=registration_id, ip=client_ip(request))


@router.post("/events/{event_id}/check-in", response_model=CheckInOut, response_model_exclude_none=True)
def check_in(event_id: UUID, body: CheckInIn, request: Request, user: CurrentUser = Depends(staff),
             db: Session = Depends(get_db)):
    return checkin_service.check_in(db, actor=user, event_id=event_id, ticket_code=body.ticket_code,
                                    registration_id=body.registration_id, method=body.method, ip=client_ip(request))


@router.post("/events/{event_id}/certificates/issue", response_model=IssueOut)
def issue_certificates(event_id: UUID, request: Request, user: CurrentUser = Depends(staff),
                       db: Session = Depends(get_db)):
    return certificate_service.issue_for_event(db, actor=user, event_id=event_id, ip=client_ip(request))
