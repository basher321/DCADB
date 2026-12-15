"""Bodies for members, directory, QR check, renewals and upgrades (specs/backend/05_members.md).
Extra fields are refused; fixed sets use the SQL CHECK values."""
from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .applications import Division

MemberStatus = Literal["active", "expired", "suspended", "terminated"]
RequestStatus = Literal["requested", "approved", "rejected", "cancelled"]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _clean(v):
    if not isinstance(v, str):
        return v
    v = " ".join(v.split())
    return v or None


# --- public -------------------------------------------------------------------------------------------------------

class CategoryCount(_Out):
    code: str
    name: str
    count: int
    percent: float


class Stats(_Out):
    total: int
    by_category: list[CategoryCount]


class DirectoryItem(_Out):
    id: UUID
    full_name: str
    profession: str | None
    organization: str | None
    designation: str | None
    city: str | None
    division: str | None
    category_name: str
    photo_url: str | None


class DirectoryPage(_Out):
    items: list[DirectoryItem]
    page: int
    limit: int
    total: int


class VerifyOut(_Out):
    member_no: str
    full_name: str
    category_name: str
    status: str
    valid_until: date | None
    is_valid: bool
    checked_at: datetime


# --- member portal ------------------------------------------------------------------------------------------------

class NextEvent(_Out):
    slug: str
    title: str
    starts_at: datetime
    status: str
    ticket_code: str


class Overview(_Out):
    member_no: str
    full_name: str
    category: str
    status: MemberStatus
    joined_on: date
    valid_until: date | None
    days_left: int | None
    unread_notifications: int
    open_invoices: int
    next_event: NextEvent | None = None


class _ProfileFields(_In):
    profession: str | None = Field(None, max_length=120)
    organization: str | None = Field(None, min_length=2, max_length=200)
    designation: str | None = Field(None, max_length=120)
    city: str | None = Field(None, max_length=80)
    division: Division | None = None
    bio: str | None = Field(None, max_length=1000)
    show_in_directory: bool | None = None

    @field_validator("profession", "organization", "designation", "city", "bio", mode="before")
    @classmethod
    def _trim(cls, v):
        return _clean(v)


class ProfileIn(_ProfileFields):
    pass


class AdminMemberPatch(_ProfileFields):
    full_name: str | None = Field(None, min_length=2, max_length=120)

    @field_validator("full_name", mode="before")
    @classmethod
    def _name(cls, v):
        return _clean(v)


class MemberProfile(_Out):
    id: UUID
    member_no: str
    full_name: str
    category_code: str
    category_name: str
    status: MemberStatus
    profession: str | None
    organization: str | None
    designation: str | None
    city: str | None
    division: str | None
    bio: str | None
    show_in_directory: bool
    joined_on: date
    valid_until: date | None
    photo_url: str | None


class InvoiceRef(_Out):
    id: UUID
    invoice_no: str
    purpose: str
    total_poisha: int
    status: str


class PeriodOut(_Out):
    id: UUID
    category_name: str
    period_start: date
    period_end: date | None
    fee_poisha: int
    source: str
    status: str


class RenewalState(_Out):
    allowed: bool
    reason: str | None
    next_period_start: date | None
    next_period_end: date | None
    fee_poisha: int | None
    open_invoice: InvoiceRef | None


class UpgradeOption(_Out):
    code: str
    name: str
    fee_poisha: int
    fee_display: str


class ChangeRequestOut(_Out):
    id: UUID
    from_category: str
    to_category: str
    to_category_code: str
    status: RequestStatus
    note: str | None
    decided_at: datetime | None
    created_at: datetime
    invoice: InvoiceRef | None


class UpgradeState(_Out):
    open_request: ChangeRequestOut | None
    options: list[UpgradeOption]


class MembershipOut(_Out):
    category: str
    status: MemberStatus
    valid_until: date | None
    periods: list[PeriodOut]
    renewal: RenewalState
    upgrade: UpgradeState


class RenewalOut(_Out):
    period: PeriodOut
    invoice: InvoiceRef


class UpgradeIn(_In):
    to_category_code: str = Field(max_length=40)
    note: str | None = Field(None, max_length=500)

    @field_validator("note", mode="before")
    @classmethod
    def _note(cls, v):
        return _clean(v)


class DigitalId(_Out):
    member_no: str
    full_name: str
    category_name: str
    status: MemberStatus
    valid_until: date | None
    verify_url: str
    qr_svg: str


# --- admin --------------------------------------------------------------------------------------------------------

class AdminMemberRow(_Out):
    id: UUID
    member_no: str
    full_name: str
    email: str
    phone: str | None = None  # BE-24: for WhatsApp on the admin members page
    category_name: str
    status: MemberStatus
    division: str | None
    valid_until: date | None
    joined_on: date


class AdminMemberPage(_Out):
    items: list[AdminMemberRow]
    page: int
    limit: int
    total: int


class AdminMemberDetail(_Out):
    member: MemberProfile
    email: str
    phone: str | None
    status_note: str | None
    periods: list[PeriodOut]
    invoices: list[InvoiceRef]
    change_requests: list[ChangeRequestOut]
    recent_audit: list[Any]


class ReasonIn(_In):
    reason: str

    @field_validator("reason")
    @classmethod
    def _reason(cls, v: str) -> str:
        v = " ".join(v.split())
        if not 5 <= len(v) <= 300:
            raise ValueError("give a reason of 5 to 300 characters")
        return v


class NoteIn(_In):
    note: str = Field(min_length=1, max_length=500)

    @field_validator("note")
    @classmethod
    def _note(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("enter a note")
        return v


class AdminChangeRequest(ChangeRequestOut):
    member_id: UUID
    member_no: str
    member_name: str
    fee_poisha: int
