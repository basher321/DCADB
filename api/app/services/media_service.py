"""Media library and shared content helpers (specs/backend/08_website_content.md contract 2).

Files: checked by content (storage.save_upload with per-kind limits), saved as
public/media/<YYYY>/<uuid>.<ext>, never deleted (archive only). Public URLs are /v1/media/<id>;
storage keys never leave the API.
"""
import pathlib
import re

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from ..core import storage
from ..core.errors import AppError
from ..core.numbers import dhaka_today
from ..core.pagination import like_contains, offset
from .audit import write_audit

LIMITS = {"image": 5 * 1024 * 1024, "pdf": 25 * 1024 * 1024, "video": 200 * 1024 * 1024}
MEDIA_COLUMNS = "id, kind, mime_type, size_bytes, width_px, height_px, original_filename, alt_text, status, created_at"


# --- shared helpers -------------------------------------------------------------------------------------------------

def media_url(media_id) -> str | None:
    return f"/v1/media/{media_id}" if media_id else None


def ids_for_keys(db: Session, keys) -> dict:
    """storage_key -> media id (media_assets.storage_key is unique)."""
    keys = [k for k in set(keys) if k]
    if not keys:
        return {}
    rows = db.execute(text("SELECT storage_key, id FROM dcab.media_assets WHERE storage_key = ANY(CAST(:k AS text[]))"),
                      {"k": keys}).all()
    return {r.storage_key: r.id for r in rows}


def db_error(e: DBAPIError) -> AppError | None:
    orig = getattr(e, "orig", None)
    state = getattr(orig, "sqlstate", None)
    diag = getattr(orig, "diag", None)
    if state == "23514":  # check_violation (CHECK constraint or a trigger using that code)
        name = getattr(diag, "constraint_name", None)
        msg = name or getattr(diag, "message_primary", None) or "a rule"
        return AppError("validation_error", f"These values break {msg}.", 422, {"rule": msg})
    if state == "23505":
        return AppError("slug_taken", "Another item already uses this name or address.", 409)
    if state == "23503":
        return AppError("validation_error", "A linked item does not exist.", 422)
    return None


def write(db: Session, sql: str, params: dict):
    """Run a write in a savepoint and turn database rule errors into clear answers."""
    try:
        with db.begin_nested():
            return db.execute(text(sql), params)
    except DBAPIError as e:
        err = db_error(e)
        if err:
            raise err from None
        raise


def reorder(db: Session, *, table: str, where: str, ids: list, params: dict | None = None, step: int = 10) -> None:
    """Every row matching `where` must be listed exactly once; display_order becomes 10, 20, 30 ..."""
    current = {str(i) for i in db.execute(text(f"SELECT id FROM dcab.{table} WHERE {where} FOR UPDATE"),
                                          params or {}).scalars().all()}
    given = [str(i) for i in ids]
    if len(given) != len(set(given)) or set(given) != current:
        raise AppError("validation_error", "List every active item exactly once.", 422,
                       {"missing": sorted(current - set(given)), "unknown": sorted(set(given) - current)})
    for n, i in enumerate(given, start=1):
        db.execute(text(f"UPDATE dcab.{table} SET display_order = :o WHERE id = :i"), {"o": n * step, "i": i})


def audit(db: Session, actor, action: str, summary: str, entity_type: str, entity_id, details=None) -> None:
    write_audit(db, action, summary, actor.id, actor.role, None, details=details, entity_type=entity_type,
                entity_id=entity_id)


def safe_name(name: str | None) -> str:
    name = pathlib.PurePosixPath((name or "").replace("\\", "/")).name
    return (re.sub(r"[\x00-\x1f\x7f]", "", name).strip() or "upload")[:200]


# --- media library --------------------------------------------------------------------------------------------------

def upload(db: Session, *, actor, fileobj, filename: str | None, alt_text: str | None, ip) -> dict:
    stored = storage.save_upload(fileobj, f"public/media/{dhaka_today().year}", limits=LIMITS, allow_webp=True)
    kind = {"application/pdf": "pdf", "video/mp4": "video"}.get(stored.content_type, "image")
    mid = write(db, """INSERT INTO dcab.media_assets (storage_key, kind, mime_type, size_bytes, sha256, width_px,
                                                       height_px, original_filename, alt_text, uploaded_by)
                       VALUES (:k, :kind, :mime, :size, :sha, :w, :h, :name, :alt, :me) RETURNING id""",
                {"k": stored.key, "kind": kind, "mime": stored.content_type, "size": stored.size_bytes,
                 "sha": stored.sha256, "w": stored.width, "h": stored.height, "name": safe_name(filename),
                 "alt": alt_text, "me": actor.id}).scalar_one()
    write_audit(db, "content.media_uploaded", f"Media uploaded ({kind})", actor.id, actor.role, ip,
                details={"kind": kind, "sha256": stored.sha256}, entity_type="media_asset", entity_id=mid)
    db.commit()
    return get(db, mid)


def get(db: Session, media_id):
    row = db.execute(text(f"SELECT {MEDIA_COLUMNS} FROM dcab.media_assets WHERE id = :i"),
                     {"i": str(media_id)}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such media.", 404)
    return {**row, "url": media_url(row["id"])}


def admin_list(db: Session, *, kind, status, q, page, limit):
    p = {"kind": kind, "status": status, "like": like_contains(q) if q else None}
    where = """WHERE (CAST(:kind AS text) IS NULL OR kind = :kind) AND (CAST(:status AS text) IS NULL OR status = :status)
                 AND (CAST(:like AS text) IS NULL OR original_filename ILIKE :like ESCAPE '\\'
                      OR alt_text ILIKE :like ESCAPE '\\')"""
    total = db.execute(text(f"SELECT count(*) FROM dcab.media_assets {where}"), p).scalar_one()
    rows = db.execute(text(f"SELECT {MEDIA_COLUMNS} FROM dcab.media_assets {where} ORDER BY created_at DESC, id "
                           "LIMIT :l OFFSET :o"), {**p, "l": limit, "o": offset(page, limit)}).mappings().all()
    return [{**r, "url": media_url(r["id"])} for r in rows], total


def set_alt(db: Session, *, actor, media_id, alt_text, ip):
    get(db, media_id)
    db.execute(text("UPDATE dcab.media_assets SET alt_text = :a WHERE id = :i"), {"a": alt_text, "i": str(media_id)})
    write_audit(db, "content.media_updated", "Media alt text changed", actor.id, actor.role, ip,
                entity_type="media_asset", entity_id=media_id)
    db.commit()
    return get(db, media_id)


def uses(db: Session, media_id) -> list[dict]:
    m = str(media_id)
    rows = db.execute(text("""
        SELECT 'hero_slide' AS kind, id, alt_text AS title FROM dcab.hero_slides
         WHERE (media_id = :m OR poster_media_id = :m) AND is_active
        UNION ALL SELECT 'post', id, title FROM dcab.posts
         WHERE (poster_media_id = :m OR video_media_id = :m OR attachment_media_id = :m) AND status <> 'archived'
        UNION ALL SELECT 'gallery_item', id, title FROM dcab.gallery_items WHERE media_id = :m AND status <> 'archived'
        UNION ALL SELECT 'publication', id, title FROM dcab.publications
         WHERE (pdf_media_id = :m OR cover_media_id = :m) AND status <> 'archived'
        UNION ALL SELECT 'partner', id, name FROM dcab.partners WHERE logo_media_id = :m AND is_active
        UNION ALL SELECT 'partner_organization', id, name FROM dcab.partner_organizations
         WHERE image_media_id = :m AND status <> 'archived'
        UNION ALL SELECT 'page', id, title FROM dcab.pages
         WHERE strpos(body_markdown, '/v1/media/' || CAST(:m AS text)) > 0 AND status <> 'archived'
        UNION ALL SELECT 'post_body', id, title FROM dcab.posts
         WHERE strpos(body_markdown, '/v1/media/' || CAST(:m AS text)) > 0 AND status <> 'archived'
        """), {"m": m}).mappings().all()
    return [{"kind": r["kind"], "id": str(r["id"]), "title": r["title"]} for r in rows]


def archive(db: Session, *, actor, media_id, force: bool, ip):
    row = get(db, media_id)
    used = uses(db, media_id)
    if used and not force:
        raise AppError("media_in_use", "This file is still used on the website.", 409, {"uses": used})
    if row["status"] != "archived":
        db.execute(text("UPDATE dcab.media_assets SET status = 'archived' WHERE id = :i"), {"i": str(media_id)})
        write_audit(db, "content.media_archived", "Media archived", actor.id, actor.role, ip,
                    details={"forced": bool(used), "uses": len(used)}, entity_type="media_asset", entity_id=media_id)
        db.commit()
    return get(db, media_id)


def public_file(db: Session, media_id):
    """(path, mime, kind, sha256) for an active image/video, or a PDF not used by a members_only
    publication; else 404."""
    row = db.execute(text("""SELECT m.storage_key, m.mime_type, m.kind, m.sha256 FROM dcab.media_assets m
                             WHERE m.id = :i AND m.status = 'active'
                               AND NOT (m.kind = 'pdf' AND EXISTS (SELECT 1 FROM dcab.publications p
                                        WHERE p.pdf_media_id = m.id AND p.access = 'members_only'))"""),
                     {"i": str(media_id)}).mappings().first()
    not_found = AppError("not_found", "No such file.", 404)
    if row is None:
        raise not_found
    try:
        path = storage.path_for(row["storage_key"])
    except ValueError:
        raise not_found from None
    if not path.is_file():
        raise not_found
    return path, row["mime_type"], row["kind"], row["sha256"]
