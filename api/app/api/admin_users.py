"""Routes /v1/admin/users and /v1/admin/staff (specs/backend/03_staff_audit.md; host adaptation of
/api/v1/admin). Every route needs require_permission("users"); super_admin always passes."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, client_ip, require_permission, require_roles
from ..db import get_db
from ..schemas.admin_users import (InviteIn, PermissionsIn, PermissionsOut, ReasonIn, RoleIn, UserAdminOut,
                                   UserDetail, UserList, user_admin_out)
from ..schemas.audit import audit_item
from ..schemas.auth import Role, Status
from ..services import staff_service

router = APIRouter(prefix="/v1/admin", tags=["admin users"], dependencies=[Depends(require_permission("users"))])
admin = require_permission("users")


@router.get("/users", response_model=UserList)
def list_users(q: str | None = Query(None, max_length=100), role: Role | None = None, status: Status | None = None,
               page: int = Query(1, ge=1, le=100000), limit: int = Query(25, ge=1, le=100),
               db: Session = Depends(get_db)):
    rows, total = staff_service.list_users(db, q=q or None, role=role, status=status, page=page, limit=limit)
    return {"items": [user_admin_out(r) for r in rows], "page": page, "limit": limit, "total": total}


@router.get("/users/{user_id}", response_model=UserDetail)
def get_user(user_id: UUID, db: Session = Depends(get_db)):
    row = staff_service.get_user(db, user_id)
    audit = [audit_item(r) for r in staff_service.recent_audit_for_user(db, user_id)]
    return UserDetail(**user_admin_out(row).model_dump(), recent_audit=audit)


@router.post("/staff/invite", status_code=201, response_model=UserAdminOut)
def invite(body: InviteIn, request: Request, user: CurrentUser = Depends(admin), db: Session = Depends(get_db)):
    return user_admin_out(staff_service.invite_staff(db, actor=user, email=body.email, full_name=body.full_name,
                                                     role=body.role, ip=client_ip(request)))


@router.patch("/users/{user_id}/role", response_model=UserAdminOut)
def change_role(user_id: UUID, body: RoleIn, request: Request, user: CurrentUser = Depends(admin),
                db: Session = Depends(get_db)):
    return user_admin_out(staff_service.change_role(db, actor=user, target_id=user_id, role=body.role,
                                                    ip=client_ip(request)))


super_admin = require_roles()  # require_roles() with no roles = super admin only


@router.get("/users/{user_id}/permissions", response_model=PermissionsOut, dependencies=[Depends(super_admin)])
def get_permissions(user_id: UUID, db: Session = Depends(get_db)):
    """BE-18: one person's permission areas (role defaults and the effective list)."""
    return staff_service.get_permissions(db, user_id)


@router.put("/users/{user_id}/permissions", response_model=PermissionsOut)
def set_permissions(user_id: UUID, body: PermissionsIn, request: Request, user: CurrentUser = Depends(super_admin),
                    db: Session = Depends(get_db)):
    return staff_service.set_permissions(db, actor=user, target_id=user_id, wanted=body.permissions,
                                         ip=client_ip(request))


def _status_route(action: Literal["suspend", "restore", "archive"]):
    def handler(user_id: UUID, body: ReasonIn, request: Request, user: CurrentUser = Depends(admin),
                db: Session = Depends(get_db)):
        return user_admin_out(staff_service.set_status(db, actor=user, target_id=user_id, action=action,
                                                       reason=body.reason, ip=client_ip(request)))
    handler.__name__ = f"{action}_user"
    return handler


for _action in ("suspend", "restore", "archive"):
    router.add_api_route(f"/users/{{user_id}}/{_action}", _status_route(_action), methods=["POST"],
                         response_model=UserAdminOut)


@router.post("/users/{user_id}/unlock", response_model=UserAdminOut)
def unlock(user_id: UUID, request: Request, user: CurrentUser = Depends(admin), db: Session = Depends(get_db)):
    return user_admin_out(staff_service.unlock(db, actor=user, target_id=user_id, ip=client_ip(request)))
