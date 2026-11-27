"""Bodies for the contact form and inbox (specs/backend/09_notifications_messages.md contract 5)."""
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ContactIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    email: str = Field(max_length=254)
    phone: str | None = None
    subject: str | None = Field(None, max_length=200)
    message: str = Field(min_length=2, max_length=5000)
    website: str | None = Field(None, max_length=500)  # hidden trap field: people leave it empty

    @field_validator("name", "message", "subject", mode="before")
    @classmethod
    def _trim(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("subject")
    @classmethod
    def _subject(cls, v):
        return v if v and len(v) >= 2 else None

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        from ..core.security import normalise_email
        return normalise_email(v)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        from ..core.security import normalise_phone
        return normalise_phone(v)


Status = Literal["new", "in_progress", "replied", "closed", "spam"]


class ContactPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["new", "in_progress", "closed", "spam"] | None = None
    assigned_to: UUID | None = None
    staff_note: str | None = Field(None, max_length=2000)


class ReplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=5, max_length=5000)


class ContactOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    name: str
    email: str
    phone: str | None
    subject: str
    message: str
    status: Status
    assigned_to: UUID | None
    assigned_name: str | None
    staff_note: str | None
    replied_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ContactPage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ContactOut]
    page: int
    limit: int
    total: int
