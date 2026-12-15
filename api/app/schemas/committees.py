"""Bodies for committees and leadership (specs/backend/08_website_content.md contract 8)."""
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .applications import Division

Position = Literal["founder_president", "sr_vice_president", "vice_president",
                   "vice_president_general_secretary", "director", "head_regulatory_compliance", "adviser",
                   "general_secretary", "joint_secretary", "treasurer", "executive_member", "founding_member", "digital_marketing",
                   "lifetime_general_member", "convener", "member"]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlaceholderPositions(_In):
    """BE-13: positions whose empty card the Leadership page shows."""
    positions: list[Position] = Field(max_length=14)


class CommitteeFields(_In):
    slug: str | None = Field(None, pattern=r"^[a-z0-9-]{3,80}$")
    name: str | None = Field(None, min_length=3, max_length=160)
    kind: Literal["central", "sub", "divisional"] | None = None
    division: Division | None = None
    description: str | None = Field(None, max_length=2000)
    term_start: date | None = None
    term_end: date | None = None
    display_order: int | None = Field(None, ge=0, le=100000)


class CommitteeCreate(CommitteeFields):
    name: str = Field(min_length=3, max_length=160)
    kind: Literal["central", "sub", "divisional"]


class DissolveIn(_In):
    dissolved_on: date


class PersonFields(_In):
    full_name: str | None = Field(None, min_length=2, max_length=120)
    position: Position | None = None
    serial_no: int | None = Field(None, ge=0, le=10000)
    member_no: str | None = Field(None, pattern=r"^DCAB-[0-9]{4}-[0-9]{4,}$")
    designation: str | None = Field(None, max_length=160)
    bio: str | None = Field(None, max_length=2000)
    public_email: str | None = Field(None, max_length=254)
    public_phone: str | None = None
    term_start: date | None = None

    @field_validator("public_email")
    @classmethod
    def _email(cls, v):
        from ..core.security import normalise_email
        return normalise_email(v) if v else None

    @field_validator("public_phone")
    @classmethod
    def _phone(cls, v):
        from ..core.security import normalise_phone
        return normalise_phone(v)


class PersonCreate(PersonFields):
    position: Position


class EndIn(_In):
    ended_on: date


class CommitteeOrderIn(_In):
    position: Position
    ids: list[UUID] = Field(max_length=500)


class PersonAdmin(_Out):
    id: UUID
    committee_id: UUID
    full_name: str
    position: str
    position_order: int
    serial_no: int
    designation: str | None
    bio: str | None
    public_email: str | None
    public_phone: str | None
    status: str
    joined_on: date | None
    left_on: date | None
    member_no: str | None
    photo_url: str | None


class CommitteeAdmin(_Out):
    id: UUID
    slug: str
    name: str
    kind: str
    division: str | None
    description: str | None
    term_start: date | None
    term_end: date | None
    is_active: bool
    display_order: int
    updated_at: datetime
    members: list[PersonAdmin] | None = None


class LeaderPublic(_Out):
    id: UUID
    full_name: str
    position: str
    position_label: str
    designation: str | None
    bio: str | None
    public_email: str | None
    public_phone: str | None
    photo_url: str | None
    initials: str


class CommitteePublic(_Out):
    slug: str
    name: str
    kind: str
    division: str | None
    description: str | None
    term_start: date | None
    term_end: date | None


class CommitteePublicDetail(CommitteePublic):
    members: list[LeaderPublic]
