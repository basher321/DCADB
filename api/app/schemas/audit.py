"""Audit log items (specs/backend/03_staff_audit.md)."""
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AuditActor(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    full_name: str
    email: str
    role: str


class AuditItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    occurred_at: datetime
    action: str
    entity_type: str | None
    entity_id: UUID | None
    summary: str
    details: dict[str, Any]
    actor: AuditActor | None
    ip: str | None


class AuditPage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AuditItem]
    next_cursor: str | None


AUDIT_SELECT = """SELECT a.id, a.occurred_at, a.action, a.entity_type, a.entity_id, a.summary, a.details,
                         host(a.ip) AS ip, u.id AS actor_id, u.full_name AS actor_name, u.email AS actor_email,
                         u.role AS actor_role
                  FROM dcab.audit_logs a LEFT JOIN dcab.users u ON u.id = a.actor_user_id"""


def audit_item(row) -> AuditItem:
    actor = None
    if row["actor_id"] is not None:
        actor = AuditActor(id=row["actor_id"], full_name=row["actor_name"], email=row["actor_email"],
                           role=row["actor_role"])
    return AuditItem(id=row["id"], occurred_at=row["occurred_at"], action=row["action"],
                     entity_type=row["entity_type"], entity_id=row["entity_id"], summary=row["summary"],
                     details=row["details"] or {}, actor=actor, ip=row["ip"])
