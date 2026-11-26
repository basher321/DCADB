"""Hero slides (specs/backend/08_website_content.md contract 5). Public slides come from
hero_slide_public_v and additionally need their media to be active (an archived file hides the
slide)."""
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.errors import AppError
from .media_service import audit, ids_for_keys, media_url, reorder, write

FIELDS = ("media_id", "poster_media_id", "link_url", "alt_text", "display_order", "is_active", "starts_at", "ends_at")
COLUMNS = "id, media_id, poster_media_id, link_url, alt_text, display_order, is_active, starts_at, ends_at, updated_at"


def _out(r) -> dict:
    return {**r, "media_url": media_url(r["media_id"]), "poster_url": media_url(r["poster_media_id"])}


def get(db: Session, slide_id):
    r = db.execute(text(f"SELECT {COLUMNS} FROM dcab.hero_slides WHERE id = :i"), {"i": str(slide_id)}).mappings().first()
    if r is None:
        raise AppError("not_found", "No such slide.", 404)
    return _out(r)


def admin_list(db: Session):
    return [_out(r) for r in db.execute(text(f"SELECT {COLUMNS} FROM dcab.hero_slides ORDER BY is_active DESC, "
                                             "display_order, created_at")).mappings()]


def _clean(fields: dict) -> dict:
    return {k: (str(v) if k.endswith("media_id") and v else v) for k, v in fields.items() if k in FIELDS}


def create(db: Session, *, actor, fields: dict):
    f = {k: v for k, v in _clean(fields).items() if v is not None}
    sid = write(db, f"""INSERT INTO dcab.hero_slides ({', '.join(f)}, updated_by)
                        VALUES ({', '.join(':' + c for c in f)}, :me) RETURNING id""", {**f, "me": actor.id}).scalar_one()
    audit(db, actor, "content.slide_created", "Hero slide created", "hero_slide", sid)
    db.commit()
    return get(db, sid)


def update(db: Session, *, actor, slide_id, fields: dict):
    cur = get(db, slide_id)
    changed = {k: v for k, v in _clean(fields).items() if str(cur[k]) != str(v)}
    if changed:
        write(db, f"UPDATE dcab.hero_slides SET {', '.join(f'{k} = :{k}' for k in changed)}, updated_by = :me "
                  "WHERE id = :id", {**changed, "me": actor.id, "id": cur["id"]})
        audit(db, actor, "content.slide_updated", "Hero slide updated", "hero_slide", cur["id"],
              {"fields": sorted(changed)})
        db.commit()
    return get(db, slide_id)


def set_order(db: Session, *, actor, ids: list):
    reorder(db, table="hero_slides", where="is_active", ids=ids)
    audit(db, actor, "content.slide_reordered", "Hero slides reordered", "hero_slide", None, {"count": len(ids)})
    db.commit()
    return admin_list(db)


def public(db: Session):
    rows = db.execute(text("""SELECT v.id, v.media_storage_key, v.media_kind, v.poster_storage_key, v.link_url,
                                     v.alt_text, v.display_order
                              FROM dcab.hero_slide_public_v v
                              JOIN dcab.media_assets m ON m.storage_key = v.media_storage_key AND m.status = 'active'
                              ORDER BY v.display_order, v.id""")).mappings().all()
    ids = ids_for_keys(db, [k for r in rows for k in (r["media_storage_key"], r["poster_storage_key"])])
    return [{"kind": r["media_kind"], "media_url": media_url(ids.get(r["media_storage_key"])),
             "poster_url": media_url(ids.get(r["poster_storage_key"])), "link_url": r["link_url"],
             "alt_text": r["alt_text"]} for r in rows]
