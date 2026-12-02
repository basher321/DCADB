"""Admin routes /v1/admin/applications (specs/backend/04_applications.md). require_permission("applications")."""
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, client_ip, require_permission
from ..db import get_db
from ..schemas.applications import (AdminApplicationOut, AppStatus, ApproveIn, ApproveOut, NoteIn, QueuePage,
                                    ReviewIn)
from ..services import application_service, approval_service as svc

router = APIRouter(prefix="/v1/admin/applications", tags=["admin applications"],
                   dependencies=[Depends(require_permission("applications"))])
admin = require_permission("applications")


def _detail(db, application_id):
    return application_service.application_out(db, svc.get_application(db, application_id), admin=True)


@router.get("", response_model=QueuePage)
def queue(status: list[AppStatus] | None = Query(None), q: str | None = Query(None, max_length=100),
          page: int = Query(1, ge=1, le=100000), limit: int = Query(25, ge=1, le=100), db: Session = Depends(get_db)):
    items, total = svc.queue(db, statuses=status, q=q or None, page=page, limit=limit)
    return {"items": items, "page": page, "limit": limit, "total": total}


@router.get("/{application_id}", response_model=AdminApplicationOut)
def detail(application_id: UUID, db: Session = Depends(get_db)):
    return _detail(db, application_id)


@router.post("/{application_id}/documents/{doc_id}/review", response_model=AdminApplicationOut)
def review(application_id: UUID, doc_id: UUID, body: ReviewIn, request: Request, user: CurrentUser = Depends(admin),
           db: Session = Depends(get_db)):
    svc.review_document(db, actor=user, application_id=application_id, doc_id=doc_id, status=body.status,
                        note=body.note, ip=client_ip(request))
    return _detail(db, application_id)


@router.post("/{application_id}/request-correction", response_model=AdminApplicationOut)
def request_correction(application_id: UUID, body: NoteIn, request: Request, user: CurrentUser = Depends(admin),
                       db: Session = Depends(get_db)):
    svc.request_correction(db, actor=user, application_id=application_id, note=body.note, ip=client_ip(request))
    return _detail(db, application_id)


@router.post("/{application_id}/reject", response_model=AdminApplicationOut)
def reject(application_id: UUID, body: NoteIn, request: Request, user: CurrentUser = Depends(admin),
           db: Session = Depends(get_db)):
    svc.reject(db, actor=user, application_id=application_id, note=body.note, ip=client_ip(request))
    return _detail(db, application_id)


@router.post("/{application_id}/approve", response_model=ApproveOut)
def approve(application_id: UUID, body: ApproveIn, request: Request, user: CurrentUser = Depends(admin),
            db: Session = Depends(get_db)):
    member_id, member_no = svc.approve(db, actor=user, application_id=application_id, note=body.note,
                                       ip=client_ip(request), waive_fee=body.waive_fee)
    return {"application": _detail(db, application_id), "member": {"id": member_id, "member_no": member_no}}
