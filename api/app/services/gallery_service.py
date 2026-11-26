"""Gallery (specs/backend/08_website_content.md contract 5); public items from gallery_public_v."""
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.errors import AppError
from .media_service import audit, ids_for_keys, media_url, write

FIELDS = ("category", "title", "media_id", "taken_on", "display_order")
COLUMNS = "id, category, title, media_id, taken_on, display_order, status, published_at, updated_at"


def get(db: Session, item_id):
    r = db.execute(text(f"SELECT {COLUMNS} FROM dcab.gallery_items WHERE id = :i"), {"i": str(item_id)}).mappings().first()
    if r is None:
        raise AppError("not_found", "No such gallery item.", 404)
    return {**r, "media_url": media_url(r["media_id"])}


def admin_list(db: Session, category: str | None):
    rows = db.execute(text(f"SELECT {COLUMNS} FROM dcab.gallery_items WHERE (CAST(:c AS text) IS NULL OR category = :c) "
                           "ORDER BY display_order, created_at DESC LIMIT 500"), {"c": category}).mappings()
    return [{**r, "media_url": media_url(r["media_id"])} for r in rows]


def create(db: Session, *, actor, fields: dict, publish: bool):
    f = {k: (str(v) if k == "media_id" else v) for k, v in fields.items() if k in FIELDS and v is not None}
    if publish:
        f.update(status="published")
    cols = list(f)
    gid = write(db, f"""INSERT INTO dcab.gallery_items ({', '.join(cols)}, created_by{', published_at' if publish else ''})
                        VALUES ({', '.join(':' + c for c in cols)}, :me{', now()' if publish else ''}) RETURNING id""",
                {**f, "me": actor.id}).scalar_one()
    audit(db, actor, "content.gallery_created", f"Gallery item {f.get('title')} created", "gallery_item", gid)
    db.commit()
    return get(db, gid)


def update(db: Session, *, actor, item_id, fields: dict):
    cur = get(db, item_id)
    status = fields.pop("status", None)
    changed = {k: (str(v) if k == "media_id" else v) for k, v in fields.items() if k in FIELDS and str(cur[k]) != str(v)}
    sets = [f"{k} = :{k}" for k in changed]
    if status and status != cur["status"]:
        sets += ["status = :status", "published_at = COALESCE(published_at, now())"]
        changed["status"] = status
    if sets:
        write(db, f"UPDATE dcab.gallery_items SET {', '.join(sets)} WHERE id = :id", {**changed, "id": cur["id"]})
        audit(db, actor, "content.gallery_updated", f"Gallery item {cur['title']} updated", "gallery_item", cur["id"],
              {"fields": sorted(changed)})
        db.commit()
    return get(db, item_id)


def public(db: Session, category: str | None):
    rows = db.execute(text("""SELECT id, category, title, media_storage_key, media_kind, alt_text, taken_on
                              FROM dcab.gallery_public_v WHERE (CAST(:c AS text) IS NULL OR category = :c)
                              ORDER BY display_order, published_at DESC, id LIMIT 500"""), {"c": category}).mappings().all()
    ids = ids_for_keys(db, [r["media_storage_key"] for r in rows])
    return [{"id": r["id"], "category": r["category"], "title": r["title"], "kind": r["media_kind"],
             "media_url": media_url(ids.get(r["media_storage_key"])), "alt_text": r["alt_text"],
             "taken_on": r["taken_on"]} for r in rows]
