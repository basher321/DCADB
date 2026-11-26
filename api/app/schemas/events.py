"""Bodies for events, registrations and check-in (specs/backend/07_events_training.md).
Extra fields are refused; fixed sets use the DB-06 CHECK values."""
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .applications import Division

EventKind = Literal["agm", "conference", "workshop", "seminar", "networking", "webinar", "meeting", "other"]
Audience = Literal["members_only", "public"]
Mode = Literal["in_person", "online", "hybrid"]
EventStatus = Literal["draft", "published", "cancelled", "completed"]
RegStatus = Literal["pending_payment", "confirmed", "waitlisted", "cancelled"]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterIn(_In):
    join_waitlist: bool = False
    guest_name: str | None = Field(None, min_length=2, max_length=120)
    guest_email: str | None = None
    guest_phone: str | None = None

    @field_validator("guest_email")
    @classmethod
    def _email(cls, v):
        from ..core.security import normalise_email
        return normalise_email(v) if v is not None else None

    @field_validator("guest_phone")
    @classmethod
    def _phone(cls, v):
        from ..core.security import normalise_phone
        return normalise_phone(v)


class EventFields(_In):
    slug: str | None = Field(None, pattern=r"^[a-z0-9-]{3,80}$")
    title: str | None = Field(None, min_length=3, max_length=160)
    summary: str | None = Field(None, max_length=300)
    description: str | None = Field(None, max_length=10000)
    kind: EventKind | None = None
    audience: Audience | None = None
    mode: Mode | None = None
    venue_name: str | None = Field(None, max_length=160)
    venue_address: str | None = Field(None, max_length=300)
    city: str | None = Field(None, max_length=80)
    division: Division | None = None
    online_url: str | None = Field(None, max_length=500, pattern=r"^https://")
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    registration_opens_at: datetime | None = None
    registration_closes_at: datetime | None = None
    capacity: int | None = Field(None, gt=0, le=100000)
    fee_member_poisha: int | None = Field(None, ge=0, le=100_000_000)
    fee_public_poisha: int | None = Field(None, ge=0, le=100_000_000)
    is_featured: bool | None = None


class EventCreate(EventFields):
    title: str = Field(min_length=3, max_length=160)
    kind: EventKind
    mode: Mode
    starts_at: datetime
    ends_at: datetime


class CheckInIn(_In):
    ticket_code: str | None = Field(None, max_length=40)
    registration_id: UUID | None = None
    method: Literal["qr_scan", "manual"] = "qr_scan"


class CancelEventIn(_In):
    reason: str = Field(min_length=5, max_length=300)


class EventOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    slug: str
    title: str
    summary: str | None
    kind: str
    audience: str
    mode: str
    city: str | None
    venue_name: str | None
    starts_at: datetime
    ends_at: datetime
    fee_member_poisha: int
    fee_public_poisha: int | None
    fee_display: str
    seats_left: int | None
    cover_url: str | None
    is_featured: bool
    status: str
    registration_open: bool
    registration_reason: str | None


class EventDetail(EventOut):
    description: str | None
    venue_address: str | None
    division: str | None
    capacity: int | None


class EventPage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[EventOut]
    page: int
    limit: int
    total: int


class AdminEvent(EventDetail):
    online_url: str | None
    registration_opens_at: datetime | None
    registration_closes_at: datetime | None
    cancel_reason: str | None
    registrations: int


class AdminEventPage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AdminEvent]
    page: int
    limit: int
    total: int


class RegisterOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    registration_id: UUID
    status: RegStatus
    ticket_code: str
    fee_poisha: int
    invoice_id: UUID | None


class InvoiceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    invoice_no: str
    total_poisha: int
    status: str


class MyRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    status: RegStatus
    ticket_code: str
    ticket_qr_svg: str | None
    fee_poisha: int
    checked_in_at: datetime | None
    online_url: str | None
    invoice: InvoiceRef | None
    event: EventOut


class AdminRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    name: str
    email: str
    phone: str | None
    is_guest: bool
    status: RegStatus
    ticket_code: str
    fee_poisha: int
    created_at: datetime
    checked_in_at: datetime | None


class AdminRegistrationPage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AdminRegistration]
    page: int
    limit: int
    total: int


class CheckInOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    result: Literal["checked_in", "already_checked_in", "not_confirmed", "wrong_event", "not_found"]
    name: str | None = None
    ticket_code: str | None = None
    at: datetime | None = None
    by: str | None = None
    status: str | None = None
    event_title: str | None = None
