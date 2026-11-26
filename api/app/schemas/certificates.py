"""Bodies for certificates (specs/backend/07_events_training.md)."""
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator


class CertificateOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    certificate_no: str
    kind: Literal["membership", "training", "event_attendance"]
    title: str
    recipient_name: str
    issued_on: date
    status: Literal["valid", "revoked"]
    verify_url: str
    pdf_url: str


class CertificateVerifyOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    certificate_no: str
    kind: str
    title: str
    recipient_name: str
    issued_on: date
    status: str
    is_valid: bool
    checked_at: datetime


class IssueOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    issued: int
    already_had: int
    not_eligible: int


class RevokeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str

    @field_validator("reason")
    @classmethod
    def _r(cls, v: str) -> str:
        v = " ".join(v.split())
        if not 5 <= len(v) <= 300:
            raise ValueError("give a reason of 5 to 300 characters")
        return v
