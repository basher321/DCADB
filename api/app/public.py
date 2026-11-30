"""BE-01 public read API (specs/api/01_public_api.md).

Reads only the public views and tables meant for the website; never exposes email, phone,
user ids or who wrote something. All money is integer poisha.
"""
import os
import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from .db import get_db

router = APIRouter(prefix="/v1/public", tags=["public"])

MEDIA_BASE_URL = os.environ.get("MEDIA_BASE_URL", "https://dcaban.org/media").rstrip("/")
KEY_COLUMNS = re.compile(r"(^|_)storage_key$")
SLUG = r"^[a-z0-9-]{2,100}$"


def media_url(key: str | None) -> str | None:
    return f"{MEDIA_BASE_URL}/{key}" if key else None


def rows(db: Session, sql: str, **params: Any) -> list[dict]:
    """Run a query and return dicts; every *storage_key column also gets a matching *_url."""
    out = []
    for r in db.execute(text(sql), params).mappings():
        d = dict(r)
        for k in list(d):
            if KEY_COLUMNS.search(k):
                d[k.removesuffix("storage_key") + "url" if k != "storage_key" else "url"] = media_url(d[k])
        out.append(d)
    return out


def one(db: Session, sql: str, **params: Any) -> dict:
    r = rows(db, sql, **params)
    if not r:
        raise HTTPException(404, "not found")
    return r[0]


def like(q: str) -> str:
    """ILIKE pattern for a user search term, with %, _ and backslash escaped."""
    return "%" + re.sub(r"([\\%_])", r"\\\1", q.strip()) + "%"


# --- site-wide -------------------------------------------------------------------------------

@router.get("/settings")
def settings(db: Session = Depends(get_db)):
    return {r["key"]: r["value"] for r in rows(db, "SELECT key, value FROM dcab.site_settings_public_v")}


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    by_cat = rows(db, """
        SELECT c.code, c.name, count(m.id) AS members
        FROM dcab.membership_categories c
        LEFT JOIN dcab.members m ON m.category_id = c.id AND m.status = 'active'
        WHERE c.is_active GROUP BY c.code, c.name, c.sort_order ORDER BY c.sort_order""")
    return {"active_members": sum(r["members"] for r in by_cat), "by_category": by_cat}


@router.get("/home")
def home(db: Session = Depends(get_db)):
    return {
        "slides": rows(db, "SELECT * FROM dcab.hero_slide_public_v"),
        "latest_updates": rows(db, "SELECT * FROM dcab.latest_updates_v LIMIT 4"),
        "notices": rows(db, "SELECT id, slug, title, summary, published_at, is_pinned, attachment_storage_key "
                            "FROM dcab.post_public_v WHERE kind IN ('notice', 'announcement', 'news') LIMIT 5"),
        "upcoming_events": rows(db, "SELECT * FROM dcab.event_public_v WHERE status = 'published' "
                                    "AND starts_at > now() ORDER BY starts_at LIMIT 3"),
        "featured_events": rows(db, "SELECT * FROM dcab.event_public_v WHERE status = 'published' AND is_featured "
                                    "AND starts_at > now() ORDER BY starts_at LIMIT 6"),
        "stats": stats(db),
        "settings": settings(db),
    }


# --- membership --------------------------------------------------------------------------------

@router.get("/categories")
def categories(db: Session = Depends(get_db)):
    return rows(db, """
        SELECT code, name, description, eligibility_note, applicant_type,
               CASE WHEN payment_required THEN fee_poisha ELSE 0 END AS fee_poisha, billing_period,
               validity_months, required_document_kinds, benefits, has_voting_rights, committee_eligible, sort_order
        FROM dcab.membership_categories WHERE is_active ORDER BY sort_order, name""")


@router.get("/directory")
def directory(db: Session = Depends(get_db),
              q: str | None = Query(None, max_length=80),
              division: str | None = Query(None, pattern=r"^[a-z]+$"),
              category: str | None = Query(None, max_length=80),
              limit: int = Query(24, ge=1, le=100), offset: int = Query(0, ge=0, le=100000)):
    where, p = ["TRUE"], {"limit": limit, "offset": offset}
    if q and q.strip():
        where.append("(full_name ILIKE :q OR profession ILIKE :q OR organization ILIKE :q OR city ILIKE :q "
                     "OR designation ILIKE :q)")
        p["q"] = like(q)
    if division:
        where.append("division = :division")
        p["division"] = division
    if category:
        where.append("category_name = :category")
        p["category"] = category
    w = " AND ".join(where)
    total = db.execute(text(f"SELECT count(*) FROM dcab.member_directory_v WHERE {w}"), p).scalar_one()
    items = rows(db, f"SELECT * FROM dcab.member_directory_v WHERE {w} "
                     "ORDER BY full_name, id LIMIT :limit OFFSET :offset", **p)
    return {"total": total, "items": items}


@router.get("/verify/member/{code}")
def verify_member(code: str, db: Session = Depends(get_db)):
    if not re.fullmatch(r"[A-Za-z0-9_-]{22,64}", code):
        raise HTTPException(404, "not found")
    return one(db, "SELECT * FROM dcab.member_verification_v WHERE verify_code = :c", c=code)


@router.get("/verify/certificate/{code}")
def verify_certificate(code: str, db: Session = Depends(get_db)):
    if not re.fullmatch(r"[A-Z2-7]{16}", code):
        raise HTTPException(404, "not found")
    return one(db, "SELECT * FROM dcab.certificate_verification_v WHERE verify_code = :c", c=code)


# --- leadership and committees -------------------------------------------------------------------

@router.get("/leadership")
def leadership(db: Session = Depends(get_db)):
    return rows(db, "SELECT * FROM dcab.leadership_v")


@router.get("/committees")
def committees(db: Session = Depends(get_db)):
    people = rows(db, """SELECT * FROM dcab.committee_public_v
                         ORDER BY committee_order, committee_name, position_rank, position_order, full_name""")
    out: dict[str, dict] = {}
    for p in people:
        c = out.setdefault(p["committee_slug"], {
            "slug": p["committee_slug"], "name": p["committee_name"], "kind": p["committee_kind"],
            "division": p["division"], "people": []})
        c["people"].append({k: p[k] for k in ("person_id", "full_name", "position", "position_label",
                                               "designation", "bio", "photo_storage_key", "photo_url",
                                               "public_email", "public_phone")})
    return list(out.values())


# --- content -------------------------------------------------------------------------------------

@router.get("/pages/{slug}")
def page(slug: str = Path(pattern=SLUG), db: Session = Depends(get_db)):
    return one(db, "SELECT * FROM dcab.page_public_v WHERE slug = :s", s=slug)


POST_KINDS = r"^(notice|announcement|news|blog|video|post)$"


@router.get("/posts")
def posts(db: Session = Depends(get_db), kind: str | None = Query(None, pattern=POST_KINDS),
          limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0, le=100000)):
    w, p = ("kind = :kind", {"kind": kind}) if kind else ("TRUE", {})
    total = db.execute(text(f"SELECT count(*) FROM dcab.post_public_v WHERE {w}"), p).scalar_one()
    items = rows(db, f"SELECT id, slug, kind, title, summary, poster_storage_key, poster_alt_text, video_url, "
                     f"link_url, attachment_storage_key, is_pinned, published_at FROM dcab.post_public_v "
                     f"WHERE {w} LIMIT :limit OFFSET :offset", limit=limit, offset=offset, **p)
    return {"total": total, "items": items}


@router.get("/posts/{slug}")
def post(slug: str = Path(pattern=SLUG), db: Session = Depends(get_db)):
    return one(db, "SELECT * FROM dcab.post_public_v WHERE slug = :s", s=slug)


@router.get("/events")
def events(db: Session = Depends(get_db), when: str = Query("upcoming", pattern=r"^(upcoming|past|all)$"),
           limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0, le=100000)):
    cond = {"upcoming": "ends_at > now() AND status = 'published'", "past": "ends_at <= now()", "all": "TRUE"}[when]
    order = "starts_at" if when == "upcoming" else "starts_at DESC"
    total = db.execute(text(f"SELECT count(*) FROM dcab.event_public_v WHERE {cond}")).scalar_one()
    items = rows(db, f"SELECT * FROM dcab.event_public_v WHERE {cond} ORDER BY {order} LIMIT :limit OFFSET :offset",
                 limit=limit, offset=offset)
    return {"total": total, "items": items}


@router.get("/events/{slug}")
def event(slug: str = Path(pattern=SLUG), db: Session = Depends(get_db)):
    return one(db, "SELECT * FROM dcab.event_public_v WHERE slug = :s", s=slug)


@router.get("/courses")
def courses(db: Session = Depends(get_db), limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
    return rows(db, "SELECT * FROM dcab.course_public_v ORDER BY starts_on DESC NULLS LAST, title "
                    "LIMIT :limit OFFSET :offset", limit=limit, offset=offset)


@router.get("/courses/{slug}")
def course(slug: str = Path(pattern=SLUG), db: Session = Depends(get_db)):
    return one(db, "SELECT * FROM dcab.course_public_v WHERE slug = :s", s=slug)


@router.get("/gallery")
def gallery(db: Session = Depends(get_db), category: str | None = Query(None, pattern=r"^(photos|videos|media)$"),
            limit: int = Query(60, ge=1, le=200), offset: int = Query(0, ge=0)):
    w, p = ("category = :c", {"c": category}) if category else ("TRUE", {})
    return rows(db, f"SELECT * FROM dcab.gallery_public_v WHERE {w} ORDER BY display_order, published_at DESC "
                    f"LIMIT :limit OFFSET :offset", limit=limit, offset=offset, **p)


@router.get("/publications")
def publications(db: Session = Depends(get_db), kind: str | None = Query(None, pattern=r"^(journal|magazine|report|other)$")):
    w, p = ("kind = :k", {"k": kind}) if kind else ("TRUE", {})
    return rows(db, f"SELECT * FROM dcab.publication_public_v WHERE {w} ORDER BY published_on DESC NULLS LAST", **p)


@router.get("/partners")
def partners(db: Session = Depends(get_db)):
    return rows(db, "SELECT * FROM dcab.partner_public_v ORDER BY display_order, name")


@router.get("/partner-organizations")
def partner_organizations(db: Session = Depends(get_db)):
    return rows(db, "SELECT * FROM dcab.partner_organization_public_v ORDER BY display_order, name")


@router.get("/partner-organizations/{slug}")
def partner_organization(slug: str = Path(pattern=SLUG), db: Session = Depends(get_db)):
    return one(db, "SELECT * FROM dcab.partner_organization_public_v WHERE slug = :s", s=slug)


# --- contact form ------------------------------------------------------------------------------------

class ContactIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str | None = Field(None, max_length=20)
    subject: str = Field(min_length=2, max_length=200)
    message: str = Field(min_length=2, max_length=5000)
    website: str | None = Field(None, max_length=200)  # honeypot: real visitors leave it empty

    @field_validator("phone")
    @classmethod
    def normalise_phone(cls, v: str | None) -> str | None:
        if not v or not v.strip():
            return None
        digits = re.sub(r"[\s-]", "", v)
        if re.fullmatch(r"01[3-9][0-9]{8}", digits):
            digits = "+88" + digits
        elif re.fullmatch(r"8801[3-9][0-9]{8}", digits):
            digits = "+" + digits
        if not re.fullmatch(r"\+8801[3-9][0-9]{8}", digits):
            raise ValueError("enter a Bangladesh mobile number such as 01712345678")
        return digits


CONTACT_LIMIT_PER_HOUR = 5


@router.post("/contact", status_code=201)
def contact(body: ContactIn, request: Request, db: Session = Depends(get_db)):
    # LiteSpeed passes the real client address as REMOTE_ADDR; forwarded headers are not trusted.
    ip = request.client.host if request.client else None
    ip = ip if ip and re.fullmatch(r"[0-9a-fA-F:.]{2,45}", ip) else None
    if body.website:  # bot: pretend success, store nothing
        return {"ok": True}
    if ip:
        recent = db.execute(text("SELECT count(*) FROM dcab.contact_messages WHERE ip = CAST(:ip AS inet) "
                                 "AND created_at > now() - interval '1 hour'"), {"ip": ip}).scalar_one()
        if recent >= CONTACT_LIMIT_PER_HOUR:
            raise HTTPException(429, "too many messages; please try again later")
    db.execute(text("""INSERT INTO dcab.contact_messages (name, email, phone, subject, message, ip, user_agent)
                       VALUES (:name, :email, :phone, :subject, :message, CAST(:ip AS inet), :ua)"""),
               {"name": body.name.strip(), "email": str(body.email), "phone": body.phone,
                "subject": body.subject.strip(), "message": body.message.strip(), "ip": ip,
                "ua": (request.headers.get("user-agent") or "")[:500] or None})
    db.commit()
    return {"ok": True}
