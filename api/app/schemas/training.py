"""Bodies for training courses and enrolments (specs/backend/07_events_training.md)."""
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .events import InvoiceRef, Mode


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


EnrolStatus = Literal["pending_payment", "enrolled", "completed", "withdrawn", "failed"]


class CourseFields(_In):
    slug: str | None = Field(None, pattern=r"^[a-z0-9-]{3,80}$")
    title: str | None = Field(None, min_length=3, max_length=160)
    summary: str | None = Field(None, max_length=300)
    description: str | None = Field(None, max_length=10000)
    cpd_points: int | None = Field(None, ge=0, le=100)
    duration_text: str | None = Field(None, max_length=40)
    mode: Mode | None = None
    starts_on: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    ends_on: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    capacity: int | None = Field(None, gt=0, le=100000)
    fee_member_poisha: int | None = Field(None, ge=0, le=100_000_000)
    fee_public_poisha: int | None = Field(None, ge=0, le=100_000_000)


class CourseCreate(CourseFields):
    title: str = Field(min_length=3, max_length=160)
    mode: Mode


class CompleteIn(_In):
    cpd_points_awarded: int | None = Field(None, ge=0, le=100)


class NoteIn(_In):
    note: str = Field(min_length=1, max_length=300)




class CourseOut(_Out):
    id: UUID
    slug: str
    title: str
    summary: str | None
    cpd_points: int
    duration_text: str | None
    mode: str
    starts_on: date | None
    ends_on: date | None
    fee_member_poisha: int
    fee_public_poisha: int | None
    fee_display: str
    seats_left: int | None
    cover_url: str | None
    status: str
    members_only: bool


class CourseDetail(CourseOut):
    description: str | None
    capacity: int | None


class CoursePage(_Out):
    items: list[CourseOut]
    page: int
    limit: int
    total: int


class AdminCourse(CourseDetail):
    enrolments: int


class EnrolOut(_Out):
    enrolment_id: UUID
    status: EnrolStatus
    fee_poisha: int
    invoice_id: UUID | None


class MyEnrolment(_Out):
    id: UUID
    status: EnrolStatus
    fee_poisha: int
    enrolled_at: datetime | None
    completed_at: datetime | None
    cpd_points_awarded: int
    invoice: InvoiceRef | None
    course: CourseOut


class AdminEnrolment(_Out):
    id: UUID
    name: str
    email: str
    status: EnrolStatus
    fee_poisha: int
    enrolled_at: datetime | None
    completed_at: datetime | None
    cpd_points_awarded: int


class CpdYear(_Out):
    year: int
    courses_completed: int
    cpd_points: int


class CpdOut(_Out):
    years: list[CpdYear]
    total_points: int
