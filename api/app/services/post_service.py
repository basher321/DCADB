"""Posts: notices, announcements, news, blogs, videos and posts (specs/backend/08_website_content.md
contract 4). Public answers come from post_public_v / latest_updates_v with media turned into
/v1/media/<id> URLs (never storage keys) and no author ids."""
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..core.markdown import render
from ..core.pagination import like_contains, offset
from .media_service import audit, ids_for_keys, media_url, write

FIELDS = ("slug", "kind", "title", "summary", "body_markdown", "poster_media_id", "video_media_id", "video_url",
          "link_url", "attachment_media_id", "show_in_latest_updates")
ADMIN_COLUMNS = ("id, slug, kind, title, summary, body_markdown, poster_media_id, video_media_id, video_url, link_url, "
                 "attachment_media_id, show_in_latest_updates, is_pinned, status, published_at, updated_at")


def _admin(row) -> dict:
    out = dict(row)
    out.update(poster_url=media_url(row["poster_media_id"]), video_media_url=media_url(row["video_media_id"]),
               attachment_url=media_url(row["attachment_media_id"]))
    return out


def get(db: Session, post_id):
    row = db.execute(text(f"SELECT {ADMIN_COLUMNS} FROM dcab.posts WHERE id = :i"), {"i": str(post_id)}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such post.", 404)
    return _admin(row)


def admin_list(db: Session, *, kind, status, q, page, limit):
    p = {"kind": kind, "status": status, "like": like_contains(q) if q else None}
    where = """WHERE (CAST(:kind AS text) IS NULL OR kind = :kind) AND (CAST(:status AS text) IS NULL OR status = :status)
                 AND (CAST(:like AS text) IS NULL OR title ILIKE :like ESCAPE '\\' OR slug ILIKE :like ESCAPE '\\')"""
    total = db.execute(text(f"SELECT count(*) FROM dcab.posts {where}"), p).scalar_one()
    rows = db.execute(text(f"SELECT {ADMIN_COLUMNS} FROM dcab.posts {where} ORDER BY created_at DESC, id "
                           "LIMIT :l OFFSET :o"), {**p, "l": limit, "o": offset(page, limit)}).mappings().all()
    return [_admin(r) for r in rows], total


def create(db: Session, *, actor, fields: dict):
    fields = {k: (str(v) if k.endswith("_media_id") and v else v) for k, v in fields.items() if k in FIELDS
              and v is not None}
    cols = list(fields)
    pid = write(db, f"""INSERT INTO dcab.posts ({', '.join(cols)}, author_id)
                        VALUES ({', '.join(':' + c for c in cols)}, :me) RETURNING id""",
                {**fields, "me": actor.id}).scalar_one()
    audit(db, actor, "content.post_created", f"Post {fields.get('slug')} created", "post", pid)
    db.commit()
    return get(db, pid)


def update(db: Session, *, actor, post_id, fields: dict):
    cur = get(db, post_id)
    changed = {k: (str(v) if k.endswith("_media_id") and v else v) for k, v in fields.items()
               if k in FIELDS and str(cur[k]) != str(v)}
    if changed:
        write(db, f"UPDATE dcab.posts SET {', '.join(f'{k} = :{k}' for k in changed)} WHERE id = :id",
              {**changed, "id": cur["id"]})
        audit(db, actor, "content.post_updated", f"Post {cur['slug']} updated", "post", cur["id"],
              {"fields": sorted(changed)})
        db.commit()
    return get(db, post_id)


def publish(db: Session, *, actor, post_id, published_at: datetime | None):
    cur = get(db, post_id)
    # default: the database's now(), so the post is visible to the very next read
    write(db, "UPDATE dcab.posts SET status = 'published', published_at = COALESCE(CAST(:w AS timestamptz), now()) "
              "WHERE id = :id", {"w": published_at, "id": cur["id"]})
    audit(db, actor, "content.post_published", f"Post {cur['slug']} published", "post", cur["id"],
          {"published_at": published_at.isoformat() if published_at else "now"})
    db.commit()
    return get(db, post_id)


def set_flag(db: Session, *, actor, post_id, action: str):
    cur = get(db, post_id)
    sql = {"archive": "status = 'archived', published_at = COALESCE(published_at, now())",
           "pin": "is_pinned = true", "unpin": "is_pinned = false"}[action]
    write(db, f"UPDATE dcab.posts SET {sql} WHERE id = :id", {"id": cur["id"]})
    verb = {"archive": "archived", "pin": "pinned", "unpin": "unpinned"}[action]
    audit(db, actor, f"content.post_{verb}", f"Post {cur['slug']} {verb}", "post", cur["id"])
    db.commit()
    return get(db, post_id)


# --- public -----------------------------------------------------------------------------------------------------------

PUBLIC_SQL = """SELECT id, slug, kind, title, summary, body_markdown, poster_storage_key, poster_alt_text,
                       video_storage_key, video_url, link_url, attachment_storage_key, show_in_latest_updates,
                       is_pinned, published_at, updated_at FROM dcab.{view}"""


def _public(db: Session, rows, body: bool = False) -> list[dict]:
    ids = ids_for_keys(db, [k for r in rows for k in (r["poster_storage_key"], r["video_storage_key"],
                                                         r["attachment_storage_key"])])
    out = []
    for r in rows:
        item = {k: r[k] for k in ("slug", "kind", "title", "summary", "video_url", "link_url", "is_pinned",
                                  "published_at")}
        item.update(poster_url=media_url(ids.get(r["poster_storage_key"])), poster_alt_text=r["poster_alt_text"],
                    video_media_url=media_url(ids.get(r["video_storage_key"])),
                    attachment_url=media_url(ids.get(r["attachment_storage_key"])))
        if body:
            item["body_html"] = render(r["body_markdown"])
        out.append(item)
    return out


def public_list(db: Session, *, kind, page, limit):
    p = {"kind": kind}
    where = "WHERE (CAST(:kind AS text) IS NULL OR kind = :kind)"
    total = db.execute(text(f"SELECT count(*) FROM dcab.post_public_v {where}"), p).scalar_one()
    rows = db.execute(text(PUBLIC_SQL.format(view="post_public_v") + f" {where} ORDER BY is_pinned DESC, "
                           "published_at DESC, id LIMIT :l OFFSET :o"),
                      {**p, "l": limit, "o": offset(page, limit)}).mappings().all()
    return _public(db, rows), total


def public_one(db: Session, slug: str):
    rows = db.execute(text(PUBLIC_SQL.format(view="post_public_v") + " WHERE slug = :s"), {"s": slug}).mappings().all()
    if not rows:
        raise AppError("not_found", "No such post.", 404)
    return _public(db, rows, body=True)[0]


def latest_updates(db: Session):
    rows = db.execute(text(PUBLIC_SQL.format(view="latest_updates_v") + " ORDER BY published_at DESC, id LIMIT 4"))\
        .mappings().all()
    return _public(db, rows)


def announcements(db: Session):
    rows = db.execute(text(PUBLIC_SQL.format(view="post_public_v") + " WHERE kind IN ('notice', 'announcement') "
                           "ORDER BY is_pinned DESC, published_at DESC, id LIMIT 3")).mappings().all()
    return _public(db, rows)
