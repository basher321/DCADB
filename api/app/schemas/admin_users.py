"""Bodies for /v1/admin users and staff (specs/backend/03_staff_audit.md). Extra fields refused."""
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator

from ..core.security import normalise_email
from .audit import AuditItem
from .auth import Role, Status

InviteRole = Literal["content_editor", "finance", "admin", "super_admin"]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class InviteIn(_In):
    email: str
    full_name: str
    role: InviteRole

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return normalise_email(v)

    @field_validator("full_name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not 2 <= len(v) <= 120:
            raise ValueError("enter the full name (2 to 120 characters)")
        return v


class RoleIn(_In):
    role: Role


PermissionKey = Literal["applications", "members_view", "members_edit", "categories", "finance", "finance_reverse",
                        "content", "events", "committees", "messages", "broadcasts", "assistant", "reports",
                        "audit", "site_settings", "users"]


class PermissionsIn(_In):
    """BE-18: the full wanted list of areas for one staff person."""
    permissions: list[PermissionKey]


class PermissionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: PermissionKey
    label: str
    default: bool
    allowed: bool


class PermissionsOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID
    role: Role
    editable: bool
    items: list[PermissionItem]


class ReasonIn(_In):
    reason: str

    @field_validator("reason")
    @classmethod
    def _reason(cls, v: str) -> str:
        v = " ".join(v.split())
        if not 5 <= len(v) <= 300:
            raise ValueError("give a reason of 5 to 300 characters")
        return v


class UserAdminOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    email: str
    full_name: str
    phone: str | None
    role: Role
    status: Status
    email_verified_at: datetime | None
    last_login_at: datetime | None
    locked_until: datetime | None
    created_at: datetime
    archived_at: datetime | None


USER_ADMIN_COLUMNS = ", ".join(UserAdminOut.model_fields)


def user_admin_out(row) -> UserAdminOut:
    return UserAdminOut(**{k: row[k] for k in UserAdminOut.model_fields})


class UserList(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[UserAdminOut]
    page: int
    limit: int
    total: int


class UserDetail(UserAdminOut):
    recent_audit: list[AuditItem]
