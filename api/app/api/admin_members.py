"""Admin member database and upgrade decisions (specs/backend/05_members.md contract 4).
GET routes: "members_view"; changes: "members_edit" (BE-18 permission areas; super_admin always passes)."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from ..core.auth import api_base, CurrentUser, client_ip, require_permission
from ..db import get_db
from ..schemas.applications import Division
from ..schemas.members import (AdminChangeRequest, AdminMemberDetail, AdminMemberPage, AdminMemberPatch,
                               MemberProfile, MemberStatus, NoteIn, ReasonIn, RequestStatus)
from ..services import member_service as members, upgrade_service

router = APIRouter(prefix="/v1/admin", tags=["admin members"])
reader = require_permission("members_view")
admin = require_permission("members_edit")


def _base(request: Request) -> str:
    return api_base(request)


@router.get("/members", response_model=AdminMemberPage, dependencies=[Depends(reader)])
def list_members(q: str | None = Query(None, max_length=100), status: MemberStatus | None = None,
                 category: str | None = Query(None, max_length=40, pattern=r"^[a-z_]+$"),
                 division: Division | None = None, expiring_within_days: int | None = Query(None, ge=0, le=3650),
                 page: int = Query(1, ge=1, le=100000), limit: int = Query(25, ge=1, le=100),
                 db: Session = Depends(get_db)):
    rows, total = members.admin_list(db, q=q or None, status=status, category=category, division=division,
                                     expiring_within_days=expiring_within_days, page=page, limit=limit)
    return {"items": rows, "page": page, "limit": limit, "total": total}


@router.get("/members/{member_id}", response_model=AdminMemberDetail, dependencies=[Depends(reader)])
def member_detail(member_id: UUID, request: Request, db: Session = Depends(get_db)):
    return members.admin_detail(db, member_id, _base(request))


@router.patch("/members/{member_id}", response_model=MemberProfile)
def update_member(member_id: UUID, body: AdminMemberPatch, request: Request, user: CurrentUser = Depends(admin),
                  db: Session = Depends(get_db)):
    m = members.admin_update(db, actor=user, member_id=member_id, fields=body.model_dump(exclude_unset=True),
                             ip=client_ip(request))
    return members.profile_out(m, _base(request))


def _status_route(action: Literal["suspend", "restore", "archive"]):
    def handler(member_id: UUID, body: ReasonIn, request: Request, user: CurrentUser = Depends(admin),
                db: Session = Depends(get_db)):
        m = members.admin_set_status(db, actor=user, member_id=member_id, action=action, reason=body.reason,
                                     ip=client_ip(request))
        return members.profile_out(m, _base(request))
    handler.__name__ = f"{action}_member"
    return handler


for _action in ("suspend", "restore", "archive"):
    router.add_api_route(f"/members/{{member_id}}/{_action}", _status_route(_action), methods=["POST"],
                         response_model=MemberProfile)


@router.get("/change-requests", response_model=list[AdminChangeRequest], dependencies=[Depends(reader)])
def change_requests(status: RequestStatus | None = "requested", db: Session = Depends(get_db)):
    return upgrade_service.admin_list(db, status)


@router.post("/change-requests/{request_id}/approve", response_model=AdminChangeRequest)
def approve_request(request_id: UUID, request: Request, user: CurrentUser = Depends(admin),
                    db: Session = Depends(get_db)):
    upgrade_service.approve(db, actor=user, request_id=request_id, ip=client_ip(request))
    return upgrade_service.get(db, request_id)


@router.post("/change-requests/{request_id}/reject", response_model=AdminChangeRequest)
def reject_request(request_id: UUID, body: NoteIn, request: Request, user: CurrentUser = Depends(admin),
                   db: Session = Depends(get_db)):
    upgrade_service.reject(db, actor=user, request_id=request_id, note=body.note, ip=client_ip(request))
    return upgrade_service.get(db, request_id)
