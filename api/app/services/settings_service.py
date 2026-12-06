"""Site settings with shapes and history (specs/backend/09_notifications_messages.md contract 6).
Only known keys; each has a Pydantic shape. The database refuses secret-like values (DB-12 check
site_settings_no_secret) - that becomes 422 secret_not_allowed. History is kept by the DB-12 trigger."""
import json
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, field_validator
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from ..core.errors import AppError
from .audit import write_audit

HTTPS = r"^https://[^\s]{3,490}$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Benefit(_Strict):
    icon: str = Field("", max_length=16)
    title: str = Field(min_length=1, max_length=80)
    text: str = Field("", max_length=200)


class PortalCard(_Strict):
    icon: str = Field("", max_length=16)
    title: str = Field(min_length=1, max_length=80)
    subtitle: str = Field("", max_length=120)
    text: str = Field("", max_length=300)
    button: str = Field("", max_length=40)
    href: str = Field("", max_length=300, pattern=r"^(|/[^\s]*|https://[^\s]+)$")


class ContactBlock(_Strict):
    address: str | None = Field(None, max_length=300)
    email: str | None = Field(None, max_length=254)
    phone: str | None = Field(None, max_length=20)

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        from ..core.security import normalise_email
        return normalise_email(v) if v else None

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        from ..core.security import normalise_phone
        return normalise_phone(v) if v else None


class SampleIdCard(_Strict):
    """BE-20: the example digital ID card on the home page for signed-out visitors."""
    show: bool = True
    name: str = Field("", max_length=80)
    member_no: str = Field("", max_length=40)
    category: str = Field("", max_length=80)
    status: str = Field("", max_length=40)


def _check_text(v: Any, lo: int, hi: int):
    if not isinstance(v, str) or not lo <= len(v.strip()) <= hi:
        raise ValueError(f"enter text of {lo} to {hi} characters")
    return v.strip()


def _https_or_empty(v: Any, allow_empty: bool = True):
    if allow_empty and v == "":
        return ""
    if not isinstance(v, str) or not re.fullmatch(HTTPS, v):
        raise ValueError("enter an https:// address")
    return v


def _email_or_empty(v: Any):
    from ..core.security import normalise_email
    if v == "":
        return ""
    if not isinstance(v, str):
        raise ValueError("enter an email address")
    return normalise_email(v)


def _phone_or_empty(v: Any):
    from ..core.security import normalise_phone
    if v == "":
        return ""
    if not isinstance(v, str):
        raise ValueError("enter a phone number")
    return normalise_phone(v)


def _media_or_url(v: Any):
    """Brand images (BE-12): an uploaded media file (/v1/media/<id>), an https address, or ""."""
    if v == "":
        return ""
    if isinstance(v, str) and (re.fullmatch(r"/v1/media/[0-9a-f-]{36}", v) or re.fullmatch(HTTPS, v)):
        return v
    raise ValueError("choose an uploaded image (/v1/media/<id>) or an https:// address")


def _colour(v: Any):
    if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v):
        return v.lower()
    raise ValueError("enter a colour like #f47b20")


def _list_of(model, limit: int):
    adapter = TypeAdapter(list[model])

    def check(v):
        items = adapter.validate_python(v)
        if len(items) > limit:
            raise ValueError(f"at most {limit} items")
        return [i.model_dump() for i in items]
    return check


def _str_list(limit: int, each: int):
    def check(v):
        if not isinstance(v, list) or len(v) > limit or not all(isinstance(s, str) and 0 < len(s) <= each for s in v):
            raise ValueError(f"enter up to {limit} lines of at most {each} characters")
        return v
    return check


def _positions(v):
    """BE-13: committee position codes whose empty card the Leadership page shows."""
    from typing import get_args
    from ..schemas.committees import Position
    allowed = get_args(Position)
    if not isinstance(v, list) or len(v) > len(allowed) or not all(isinstance(p, str) and p in allowed for p in v):
        raise ValueError("choose committee positions")
    if len(set(v)) != len(v):
        raise ValueError("each position only once")
    return v


def _social(v):
    if not isinstance(v, dict) or len(v) > 12:
        raise ValueError("enter up to 12 links")
    return {str(k)[:30]: _https_or_empty(u) for k, u in v.items()}


SHAPES = {
    "site.name": lambda v: _check_text(v, 1, 200),
    "site.short_name": lambda v: _check_text(v, 1, 200),
    "site.tagline": lambda v: _check_text(v, 1, 200),
    "contact.email": _email_or_empty,
    "contact.phone": _phone_or_empty,
    "contact.address": lambda v: "" if v == "" else _check_text(v, 1, 300),
    "contact.office_hours": lambda v: "" if v == "" else _check_text(v, 1, 300),
    "contact.map_url": _https_or_empty,
    "home.member_benefits": _list_of(Benefit, 12),
    "home.portal_cards": _list_of(PortalCard, 6),
    # keys loaded by DB-08 that the website already reads
    "home.portals": _list_of(PortalCard, 6),
    "home.member_benefits_badge": _str_list(4, 60),
    "contact": lambda v: ContactBlock.model_validate(v).model_dump(),
    "social": _social,
    # BE-12 brand (public): logos, favicon, share image, colours
    "brand.logo_url": _media_or_url,
    "brand.logo_white_url": _media_or_url,
    "brand.favicon_url": _media_or_url,
    "brand.share_image_url": _media_or_url,
    # partner organization logos on /cab and /bitpfc (public)
    "brand.cab_logo_url": _media_or_url,
    "brand.bitpfc_logo_url": _media_or_url,
    "brand.primary_color": _colour,
    "brand.accent_color": _colour,
    # BE-13 leadership empty position cards (public)
    "leadership.placeholder_positions": _positions,
    # BE-20 home page pictures ("" = no picture) and the sample ID card (public)
    "home.member_benefits_image": _media_or_url,
    "home.portal_image": _media_or_url,
    "home.sample_id_card": lambda v: SampleIdCard.model_validate(v).model_dump(),
    # member numbers bar pictures ("" = the built-in figures show) (public)
    "home.stats_total_image": _media_or_url,
    "home.stats_total_image_2": _media_or_url,
    "home.stats_student_image": _media_or_url,
    "home.stats_professional_image": _media_or_url,
    "home.stats_student_image_2": _media_or_url,
    "home.stats_professional_image_2": _media_or_url,
}
SOCIAL_KEY = re.compile(r"^social\.[a-z][a-z0-9_]{1,30}_url$")


def shape_for(key: str):
    if key in SHAPES:
        return SHAPES[key]
    if SOCIAL_KEY.fullmatch(key):
        return lambda v: _https_or_empty(v)
    return None


def public(db: Session) -> dict:
    return {r.key: r.value for r in db.execute(text("SELECT key, value FROM dcab.site_settings_public_v ORDER BY key"))}


def all_settings(db: Session):
    return db.execute(text("""SELECT s.key, s.value, s.description, s.is_public, s.updated_at, u.full_name AS updated_by
                              FROM dcab.site_settings s LEFT JOIN dcab.users u ON u.id = s.updated_by
                              ORDER BY s.key""")).mappings().all()


def put(db: Session, *, actor, key: str, value: Any, ip):
    shape = shape_for(key)
    if shape is None:
        raise AppError("not_found", "No such setting.", 404)
    try:
        clean = shape(value)
    except (ValidationError, ValueError, TypeError) as e:
        msg = e.errors()[0]["msg"] if isinstance(e, ValidationError) else str(e)
        raise AppError("validation_error", f"value: {msg}".removeprefix("value: Value error, "), 422,
                       {"fields": [{"field": "value", "message": msg}]}) from None
    raw = json.dumps(clean, ensure_ascii=False)
    old = db.execute(text("SELECT value FROM dcab.site_settings WHERE key = :k"), {"k": key}).scalar_one_or_none()
    try:
        with db.begin_nested():
            db.execute(text("""INSERT INTO dcab.site_settings (key, value, is_public, updated_by)
                               VALUES (:k, CAST(:v AS jsonb), true, :u)
                               ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_by = EXCLUDED.updated_by"""),
                       {"k": key, "v": raw, "u": actor.id})
    except DBAPIError as e:
        diag = getattr(getattr(e, "orig", None), "diag", None)
        if getattr(diag, "constraint_name", None) == "site_settings_no_secret":
            raise AppError("secret_not_allowed", "Settings cannot contain words like password or secret. "
                                                 "Please reword the value.", 422) from None
        raise
    write_audit(db, "settings.changed", f"Website setting {key} changed", actor.id, actor.role, ip,
                details={"key": key, "created": old is None}, entity_type="site_setting", entity_id=None)
    db.commit()
    return {"key": key, "value": clean}


def revisions(db: Session, key: str):
    sid = db.execute(text("SELECT id FROM dcab.site_settings WHERE key = :k"), {"k": key}).scalar_one_or_none()
    if sid is None:
        raise AppError("not_found", "No such setting.", 404)
    return db.execute(text("""SELECT r.value, u.full_name AS changed_by, r.created_at FROM dcab.site_setting_revisions r
                              LEFT JOIN dcab.users u ON u.id = r.changed_by WHERE r.site_setting_id = :s
                              ORDER BY r.created_at DESC, r.id DESC"""), {"s": sid}).mappings().all()
