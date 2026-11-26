"""Bodies for media, pages, posts, slides, gallery, publications and partners
(specs/backend/08_website_content.md). Extra fields refused; fixed sets use the DB-07 CHECK values.
Public models never contain storage keys or author / uploader / created_by ids."""
from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

PostKind = Literal["notice", "announcement", "news", "blog", "video", "post"]
Status = Literal["draft", "published", "archived"]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- media ----------------------------------------------------------------------------------------------------------

class MediaOut(_Out):
    id: UUID
    kind: str
    mime_type: str
    size_bytes: int
    width_px: int | None
    height_px: int | None
    original_filename: str
    alt_text: str | None
    status: str
    created_at: datetime
    url: str


class MediaPage(_Out):
    items: list[MediaOut]
    page: int
    limit: int
    total: int


class AltIn(_In):
    alt_text: str | None = Field(None, max_length=300)


# --- pages ----------------------------------------------------------------------------------------------------------

class PageFields(_In):
    slug: str | None = Field(None, pattern=r"^[a-z0-9-]{2,100}$")
    title: str | None = Field(None, min_length=2, max_length=160)
    summary: str | None = Field(None, max_length=300)
    body_markdown: str | None = Field(None, max_length=100000)
    seo_title: str | None = Field(None, max_length=70)
    seo_description: str | None = Field(None, max_length=160)


class PageCreate(PageFields):
    slug: str = Field(pattern=r"^[a-z0-9-]{2,100}$")
    title: str = Field(min_length=2, max_length=160)


class PageAdmin(_Out):
    id: UUID
    slug: str
    title: str
    summary: str | None
    body_markdown: str
    body_html: str | None = None
    seo_title: str | None
    seo_description: str | None
    status: Status
    published_at: datetime | None
    updated_at: datetime


class PagePublic(_Out):
    slug: str
    title: str
    summary: str | None
    seo_title: str | None
    seo_description: str | None
    published_at: datetime | None
    updated_at: datetime
    body_html: str


class RevisionRow(_Out):
    revision_no: int
    title: str
    status: str
    changed_by: str | None
    created_at: datetime


class RevisionOut(RevisionRow):
    summary: str | None
    body_markdown: str
    body_html: str


# --- posts ----------------------------------------------------------------------------------------------------------

class PostFields(_In):
    slug: str | None = Field(None, pattern=r"^[a-z0-9-]{2,100}$")
    kind: PostKind | None = None
    title: str | None = Field(None, min_length=3, max_length=200)
    summary: str | None = Field(None, max_length=400)
    body_markdown: str | None = Field(None, max_length=100000)
    poster_media_id: UUID | None = None
    video_media_id: UUID | None = None
    video_url: str | None = Field(None, max_length=500, pattern=r"^https://")
    link_url: str | None = Field(None, max_length=500, pattern=r"^(https://|/)")
    attachment_media_id: UUID | None = None
    show_in_latest_updates: bool | None = None


class PostCreate(PostFields):
    slug: str = Field(pattern=r"^[a-z0-9-]{2,100}$")
    kind: PostKind
    title: str = Field(min_length=3, max_length=200)


class PublishIn(_In):
    published_at: datetime | None = None


class PostAdmin(_Out):
    id: UUID
    slug: str
    kind: PostKind
    title: str
    summary: str | None
    body_markdown: str
    poster_media_id: UUID | None
    video_media_id: UUID | None
    video_url: str | None
    link_url: str | None
    attachment_media_id: UUID | None
    show_in_latest_updates: bool
    is_pinned: bool
    status: Status
    published_at: datetime | None
    updated_at: datetime
    poster_url: str | None
    video_media_url: str | None
    attachment_url: str | None


class PostPage(_Out):
    items: list[PostAdmin]
    page: int
    limit: int
    total: int


class PostPublic(_Out):
    slug: str
    kind: str
    title: str
    summary: str | None
    video_url: str | None
    link_url: str | None
    is_pinned: bool
    published_at: datetime
    poster_url: str | None
    poster_alt_text: str | None
    video_media_url: str | None
    attachment_url: str | None
    body_html: str | None = None


class PostPublicPage(_Out):
    items: list[PostPublic]
    page: int
    limit: int
    total: int


# --- slides, gallery, partners ----------------------------------------------------------------------------------------

class SlideFields(_In):
    media_id: UUID | None = None
    poster_media_id: UUID | None = None
    link_url: str | None = Field(None, max_length=500, pattern=r"^(https://|/)")
    alt_text: str | None = Field(None, min_length=2, max_length=200)
    display_order: int | None = Field(None, ge=1, le=100000)
    is_active: bool | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None


class SlideCreate(SlideFields):
    media_id: UUID
    alt_text: str = Field(min_length=2, max_length=200)


class SlideAdmin(_Out):
    id: UUID
    media_id: UUID
    poster_media_id: UUID | None
    link_url: str | None
    alt_text: str
    display_order: int
    is_active: bool
    starts_at: datetime | None
    ends_at: datetime | None
    updated_at: datetime
    media_url: str | None
    poster_url: str | None


class SlidePublic(_Out):
    kind: str
    media_url: str | None
    poster_url: str | None
    link_url: str | None
    alt_text: str


class OrderIn(_In):
    ids: list[UUID] = Field(max_length=500)


class GalleryFields(_In):
    category: Literal["photos", "videos", "media"] | None = None
    title: str | None = Field(None, min_length=2, max_length=160)
    media_id: UUID | None = None
    taken_on: date | None = None
    display_order: int | None = Field(None, ge=1, le=100000)
    status: Status | None = None


class GalleryCreate(GalleryFields):
    category: Literal["photos", "videos", "media"]
    title: str = Field(min_length=2, max_length=160)
    media_id: UUID
    publish: bool = False


class GalleryAdmin(_Out):
    id: UUID
    category: str
    title: str
    media_id: UUID
    taken_on: date | None
    display_order: int
    status: Status
    published_at: datetime | None
    updated_at: datetime
    media_url: str | None


class GalleryPublic(_Out):
    id: UUID
    category: str
    title: str
    kind: str
    media_url: str | None
    alt_text: str | None
    taken_on: date | None


class PartnerFields(_In):
    name: str | None = Field(None, min_length=2, max_length=120)
    tier: Literal["sponsor", "institutional", "media", "other"] | None = None
    logo_media_id: UUID | None = None
    website_url: str | None = Field(None, max_length=500, pattern=r"^https://")
    display_order: int | None = Field(None, ge=1, le=100000)
    is_active: bool | None = None


class PartnerCreate(PartnerFields):
    name: str = Field(min_length=2, max_length=120)
    tier: Literal["sponsor", "institutional", "media", "other"]


class PartnerAdmin(_Out):
    id: UUID
    name: str
    tier: str
    logo_media_id: UUID | None
    website_url: str | None
    display_order: int
    is_active: bool
    updated_at: datetime
    logo_url: str | None


class PartnerPublic(_Out):
    name: str
    tier: str
    logo_url: str | None
    website_url: str | None


class Fact(_In):
    label: str = Field(min_length=1, max_length=80)
    value: str = Field(min_length=1, max_length=200)


class PartnerOrgPatch(_In):
    name: str | None = Field(None, min_length=2, max_length=160)
    icon: str | None = Field(None, max_length=8)
    accent: Literal["navy", "teal"] | None = None
    image_media_id: UUID | None = None
    short_text: str | None = Field(None, min_length=10, max_length=1500)
    facts: list[Fact] | None = Field(None, max_length=12)
    website_url: str | None = Field(None, max_length=500, pattern=r"^https://")
    status: Status | None = None

    @field_validator("facts")
    @classmethod
    def _facts(cls, v):
        return None if v is None else [f.model_dump() for f in v]


class PartnerOrgAdmin(_Out):
    id: UUID
    slug: str
    name: str
    icon: str | None
    accent: str
    image_media_id: UUID | None
    short_text: str
    facts: list[Any]
    website_url: str | None
    display_order: int
    status: Status
    published_at: datetime | None
    updated_at: datetime
    image_url: str | None


class PartnerOrgPublic(_Out):
    slug: str
    name: str
    icon: str | None
    accent: str
    image_url: str | None
    short_text: str
    facts: list[Any]
    website_url: str | None


# --- publications -----------------------------------------------------------------------------------------------------

class PublicationFields(_In):
    slug: str | None = Field(None, pattern=r"^[a-z0-9-]{2,100}$")
    kind: Literal["journal", "magazine", "report", "other"] | None = None
    title: str | None = Field(None, min_length=2, max_length=200)
    issue_label: str | None = Field(None, max_length=80)
    published_on: date | None = None
    cover_media_id: UUID | None = None
    pdf_media_id: UUID | None = None
    access: Literal["public", "members_only"] | None = None


class PublicationCreate(PublicationFields):
    slug: str = Field(pattern=r"^[a-z0-9-]{2,100}$")
    kind: Literal["journal", "magazine", "report", "other"]
    title: str = Field(min_length=2, max_length=200)
    pdf_media_id: UUID


class PublicationAdmin(_Out):
    id: UUID
    slug: str
    kind: str
    title: str
    issue_label: str | None
    published_on: date | None
    cover_media_id: UUID | None
    pdf_media_id: UUID
    access: str
    status: Status
    published_at: datetime | None
    updated_at: datetime
    cover_url: str | None


class PublicationPublic(_Out):
    slug: str
    kind: str
    title: str
    issue_label: str | None
    published_on: date | None
    cover_url: str | None
    access: str
    pdf_url: str
