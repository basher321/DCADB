"""Bodies for notifications, preferences, broadcasts and the outbox (specs/backend/09_notifications_messages.md)."""
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NotificationOut(_Out):
    id: UUID
    kind: str
    title: str
    body: str | None
    link_url: str | None
    read_at: datetime | None
    created_at: datetime


class NotificationPage(_Out):
    items: list[NotificationOut]
    next_cursor: str | None


class UnreadCount(_Out):
    unread: int


class Preferences(_In):
    email_optional_enabled: bool
    sms_optional_enabled: bool


class AudienceIn(_In):
    audience: str = Field(max_length=60)


class CountOut(_Out):
    count: int


class BroadcastIn(_In):
    audience: str = Field(max_length=60)
    title: str = Field(min_length=1, max_length=200)
    body: str | None = Field(None, max_length=2000)
    link_url: str | None = Field(None, max_length=500, pattern=r"^(https://|/)")
    also_email: bool = False
    confirm_count: int = Field(ge=0)


class BroadcastOut(_Out):
    count: int
    broadcast_id: UUID


class OutboxRow(_Out):
    id: UUID
    channel: str
    to_address: str
    template: str | None
    subject: str | None
    status: str
    attempts: int
    next_attempt_at: datetime
    sent_at: datetime | None
    last_error: str | None
    is_mandatory: bool
    payload: dict[str, Any]
    created_at: datetime


class OutboxPage(_Out):
    items: list[OutboxRow]
    page: int
    limit: int
    total: int
