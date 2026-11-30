"""Bodies for membership categories, applications and the admin queue
(specs/backend/04_applications.md). Extra fields are refused; fixed sets use the SQL CHECK values."""
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Division = Literal["dhaka", "chattogram", "rajshahi", "khulna", "barishal", "sylhet", "rangpur", "mymensingh"]
DocKind = Literal["photo", "national_id", "passport", "student_id", "employment_proof", "academic_certificate",
                  "trade_license", "recommendation_letter", "other"]
AppStatus = Literal["draft", "submitted", "correction_requested", "eligibility_failed", "payment_pending",
                    "under_review", "approved", "rejected", "withdrawn"]
OPEN_STATUSES = ("draft", "submitted", "correction_requested", "eligibility_failed", "payment_pending", "under_review")
EDITABLE_STATUSES = ("draft", "correction_requested", "eligibility_failed")


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _clean(v: str | None) -> str | None:
    if v is None:
        return None
    v = " ".join(v.split())
    return v or None


class CategoryOut(_Out):
    code: str
    name: str
    description: str | None
    eligibility_note: str | None
    billing: Literal["yearly", "one_time"]
    fee_poisha: int
    fee_display: str
    benefits: list[Any]
    has_voting_rights: bool
    required_document_kinds: list[str]


class EligibilityOut(_Out):
    missing: list[str]
    required_documents: list[str]


class _ApplicationFields(_In):
    full_name: str | None = Field(None, min_length=2, max_length=120)
    profession: str | None = Field(None, max_length=120)
    organization: str | None = Field(None, min_length=2, max_length=200)
    designation: str | None = Field(None, max_length=120)
    city: str | None = Field(None, max_length=80)
    division: Division | None = None
    experience_years: int | None = Field(None, ge=0, le=70)
    education: str | None = Field(None, max_length=300)

    @field_validator("full_name", "profession", "organization", "designation", "city", "education", mode="before")
    @classmethod
    def _trim(cls, v):
        return _clean(v) if isinstance(v, str) else v


class ApplicationIn(_ApplicationFields):
    category_code: str = Field(max_length=40)
    full_name: str = Field(min_length=2, max_length=120)


class ApplicationPatch(_ApplicationFields):
    category_code: str | None = Field(None, max_length=40)


class DocumentOut(_Out):
    id: UUID
    kind: str
    original_filename: str
    content_type: str
    size_bytes: int
    status: str
    review_note: str | None
    created_at: datetime


class InvoiceSummary(_Out):
    invoice_no: str
    total_poisha: int
    status: str


class ApplicationOut(_Out):
    id: UUID
    application_no: str
    status: AppStatus
    category_code: str
    category_name: str
    full_name: str
    profession: str | None
    organization: str | None
    designation: str | None
    city: str | None
    division: str | None
    experience_years: int | None
    education: str | None
    fee_poisha: int
    fee_display: str
    submitted_at: datetime | None
    eligibility_result: str | None
    correction_note: str | None
    decision_note: str | None
    documents: list[DocumentOut]
    invoice: InvoiceSummary | None
    created_at: datetime


class AdminApplicationOut(ApplicationOut):
    applicant_user_id: UUID
    applicant_email: str
    reviewed_at: datetime | None


class QueueRow(_Out):
    id: UUID
    application_no: str
    full_name: str
    category_name: str
    status: AppStatus
    submitted_at: datetime | None
    documents: str
    payment: str


class QueuePage(_Out):
    items: list[QueueRow]
    page: int
    limit: int
    total: int


class ReviewIn(_In):
    status: Literal["accepted", "rejected"]
    note: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def _note_when_rejected(self):
        self.note = _clean(self.note)
        if self.status == "rejected" and not self.note:
            raise ValueError("a note is required when a document is rejected")
        return self


class NoteIn(_In):
    note: str = Field(min_length=1, max_length=1000)

    @field_validator("note")
    @classmethod
    def _note(cls, v: str) -> str:
        v = _clean(v)
        if not v:
            raise ValueError("enter a note")
        return v


class ApproveIn(_In):
    note: str | None = Field(None, max_length=1000)
    waive_fee: bool = False  # DB-20: approve without payment


class MemberRef(_Out):
    id: UUID
    member_no: str


class ApproveOut(_Out):
    application: AdminApplicationOut
    member: MemberRef
