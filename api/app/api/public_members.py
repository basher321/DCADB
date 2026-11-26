"""Public member routes (specs/backend/05_members.md contract 2): statistics, directory, member
photos and QR verification. No login; rate limited per IP. The directory, photos and QR check read
only member_directory_v and member_verification_v."""
import re
import threading
import time
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core import ratelimit, storage
from ..core.auth import client_ip
from ..core.errors import AppError
from ..core.pagination import like_contains, offset
from ..db import get_db
from ..schemas.applications import Division
from ..schemas.members import DirectoryPage, Stats, VerifyOut
from ..services.member_service import photo_url, photo_version

router = APIRouter(prefix="/v1", tags=["public members"])
VERIFY_RE = re.compile(r"^[A-Z0-9]{22,64}$")  # host adaptation of ^[A-Z2-7]{16}$ (see plan section 0)
STATS_SECONDS = 300
_stats_cache: dict = {}
_stats_lock = threading.Lock()


def reset_stats_cache() -> None:
    with _stats_lock:
        _stats_cache.clear()


def _limit(request: Request, bucket: str = "public", per_minute: int = 60) -> None:
    ratelimit.hit(bucket, client_ip(request), per_minute, 60)


def _base(request: Request) -> str:
    return str(request.base_url).rstrip("/")


@router.get("/membership/stats", response_model=Stats)
def stats(request: Request, db: Session = Depends(get_db)):
    _limit(request)
    with _stats_lock:
        cached = _stats_cache.get("stats")
        if cached and cached[0] > time.monotonic():
            return cached[1]
    # counts only (no personal column): the views cannot give totals per category of all active members
    rows = db.execute(text("""SELECT c.code, c.name, count(m.id) AS n
                              FROM dcab.membership_categories c
                              LEFT JOIN dcab.members m ON m.category_id = c.id AND m.status = 'active'
                              WHERE c.is_active OR m.id IS NOT NULL
                              GROUP BY c.code, c.name, c.sort_order ORDER BY c.sort_order, c.name""")).mappings().all()
    total = sum(r["n"] for r in rows)
    data = {"total": total, "by_category": [{"code": r["code"], "name": r["name"], "count": r["n"],
                                             "percent": round(r["n"] * 100 / total, 1) if total else 0.0}
                                            for r in rows]}
    with _stats_lock:
        _stats_cache["stats"] = (time.monotonic() + STATS_SECONDS, data)
    return data


@router.get("/directory", response_model=DirectoryPage)
def directory(request: Request, q: str | None = Query(None, max_length=60), division: Division | None = None,
              category: str | None = Query(None, max_length=40, pattern=r"^[a-z_]+$"),
              page: int = Query(1, ge=1, le=10000), limit: int = Query(20, ge=1, le=50),
              db: Session = Depends(get_db)):
    _limit(request)
    params = {"like": like_contains(q.strip()) if q and q.strip() else None, "division": division,
              "category": category}
    where = """WHERE (CAST(:like AS text) IS NULL OR v.full_name ILIKE :like ESCAPE '\\'
                      OR v.profession ILIKE :like ESCAPE '\\' OR v.organization ILIKE :like ESCAPE '\\'
                      OR v.city ILIKE :like ESCAPE '\\')
                 AND (CAST(:division AS text) IS NULL OR v.division = :division)
                 AND (CAST(:category AS text) IS NULL OR v.category_name =
                      (SELECT name FROM dcab.membership_categories WHERE code = :category))"""
    total = db.execute(text(f"SELECT count(*) FROM dcab.member_directory_v v {where}"), params).scalar_one()
    rows = db.execute(text(f"""SELECT v.id, v.full_name, v.profession, v.organization, v.designation, v.city,
                                      v.division, v.category_name, v.photo_storage_key
                               FROM dcab.member_directory_v v {where}
                               ORDER BY v.full_name, v.id LIMIT :limit OFFSET :offset"""),
                      {**params, "limit": limit, "offset": offset(page, limit)}).mappings().all()
    base = _base(request)
    items = [{**{k: r[k] for k in ("id", "full_name", "profession", "organization", "designation", "city",
                                   "division", "category_name")},
              "photo_url": photo_url(r["id"], r["photo_storage_key"], base)} for r in rows]
    return {"items": items, "page": page, "limit": limit, "total": total}


@router.get("/files/member-photos/{member_id}")
def member_photo(member_id: UUID, request: Request, db: Session = Depends(get_db)):
    _limit(request)
    key = db.execute(text("SELECT photo_storage_key FROM dcab.member_directory_v WHERE id = :id"),
                     {"id": str(member_id)}).scalar_one_or_none()
    not_found = AppError("not_found", "No such photo.", 404)
    if not key:
        raise not_found
    etag = f'"{photo_version(key)}"'
    headers = {"Cache-Control": "public, max-age=86400", "ETag": etag, "X-Content-Type-Options": "nosniff"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    try:
        path = storage.path_for(key)
    except ValueError:
        raise not_found from None
    if not path.is_file():
        raise not_found
    media = "image/png" if key.endswith(".png") else "image/jpeg"
    return FileResponse(path, media_type=media, headers=headers)


@router.get("/verify/{verify_code}", response_model=VerifyOut)
def verify(verify_code: str, request: Request, db: Session = Depends(get_db)):
    not_found = AppError("not_found", "This ID could not be verified.", 404)
    if not VERIFY_RE.fullmatch(verify_code):
        raise not_found  # no database query for a malformed code
    _limit(request, "verify", 30)
    row = db.execute(text("""SELECT member_no, full_name, category_name, status, valid_until, is_valid
                             FROM dcab.member_verification_v WHERE verify_code = :c"""),
                     {"c": verify_code}).mappings().first()
    if row is None:
        raise not_found
    return {**row, "checked_at": datetime.now(timezone.utc)}
