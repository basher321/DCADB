"""Partners and partner organizations (specs/backend/08_website_content.md contracts 5 and 7)."""
import json

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.errors import AppError
from .media_service import audit, ids_for_keys, media_url, reorder, write

FIELDS = ("name", "tier", "logo_media_id", "website_url", "display_order", "is_active")
COLUMNS = "id, name, tier, logo_media_id, website_url, display_order, is_active, updated_at"
ORG_FIELDS = ("name", "icon", "accent", "image_media_id", "short_text", "facts", "website_url", "status")
ORG_COLUMNS = ("id, slug, name, icon, accent, image_media_id, short_text, facts, website_url, display_order, status, "
               "published_at, updated_at")


def get(db: Session, partner_id):
    r = db.execute(text(f"SELECT {COLUMNS} FROM dcab.partners WHERE id = :i"), {"i": str(partner_id)}).mappings().first()
    if r is None:
        raise AppError("not_found", "No such partner.", 404)
    return {**r, "logo_url": media_url(r["logo_media_id"])}


def admin_list(db: Session):
    return [{**r, "logo_url": media_url(r["logo_media_id"])}
            for r in db.execute(text(f"SELECT {COLUMNS} FROM dcab.partners ORDER BY is_active DESC, display_order, name"))
            .mappings()]


def _clean(fields):
    return {k: (str(v) if k.endswith("media_id") and v else v) for k, v in fields.items() if k in FIELDS}


def create(db: Session, *, actor, fields: dict):
    f = {k: v for k, v in _clean(fields).items() if v is not None}
    pid = write(db, f"INSERT INTO dcab.partners ({', '.join(f)}) VALUES ({', '.join(':' + c for c in f)}) RETURNING id",
                f).scalar_one()
    audit(db, actor, "content.partner_created", f"Partner {f.get('name')} created", "partner", pid)
    db.commit()
    return get(db, pid)


def update(db: Session, *, actor, partner_id, fields: dict):
    cur = get(db, partner_id)
    changed = {k: v for k, v in _clean(fields).items() if str(cur[k]) != str(v)}
    if changed:
        write(db, f"UPDATE dcab.partners SET {', '.join(f'{k} = :{k}' for k in changed)} WHERE id = :id",
              {**changed, "id": cur["id"]})
        audit(db, actor, "content.partner_updated", f"Partner {cur['name']} updated", "partner", cur["id"],
              {"fields": sorted(changed)})
        db.commit()
    return get(db, partner_id)


def set_order(db: Session, *, actor, ids: list):
    reorder(db, table="partners", where="is_active", ids=ids)
    audit(db, actor, "content.partner_reordered", "Partners reordered", "partner", None, {"count": len(ids)})
    db.commit()
    return admin_list(db)


def public(db: Session):
    rows = db.execute(text("SELECT id, name, tier, logo_storage_key, website_url FROM dcab.partner_public_v "
                           "ORDER BY display_order, name")).mappings().all()
    ids = ids_for_keys(db, [r["logo_storage_key"] for r in rows])
    return [{"name": r["name"], "tier": r["tier"], "logo_url": media_url(ids.get(r["logo_storage_key"])),
             "website_url": r["website_url"]} for r in rows]


# --- partner organizations ------------------------------------------------------------------------------------------

def org_get(db: Session, org_id):
    r = db.execute(text(f"SELECT {ORG_COLUMNS} FROM dcab.partner_organizations WHERE id = :i"),
                   {"i": str(org_id)}).mappings().first()
    if r is None:
        raise AppError("not_found", "No such partner organization.", 404)
    return {**r, "image_url": media_url(r["image_media_id"])}


def org_list(db: Session):
    return [{**r, "image_url": media_url(r["image_media_id"])}
            for r in db.execute(text(f"SELECT {ORG_COLUMNS} FROM dcab.partner_organizations ORDER BY display_order"))
            .mappings()]


def org_update(db: Session, *, actor, org_id, fields: dict):
    cur = org_get(db, org_id)
    f = {k: (str(v) if k == "image_media_id" and v else v) for k, v in fields.items() if k in ORG_FIELDS}
    if "facts" in f:
        f["facts"] = json.dumps(f["facts"])
    changed = {k: v for k, v in f.items() if (json.dumps(cur[k]) if k == "facts" else str(cur[k])) != str(v)}
    sets = [f"{k} = CAST(:{k} AS jsonb)" if k == "facts" else f"{k} = :{k}" for k in changed]
    if "status" in changed:
        sets.append("published_at = COALESCE(published_at, now())")
    if sets:
        write(db, f"UPDATE dcab.partner_organizations SET {', '.join(sets)} WHERE id = :id", {**changed, "id": cur["id"]})
        audit(db, actor, "content.partner_organization_updated", f"Partner organization {cur['slug']} updated",
              "partner_organization", cur["id"], {"fields": sorted(changed)})
        db.commit()
    return org_get(db, org_id)


def org_public(db: Session, slug: str):
    r = db.execute(text("""SELECT slug, name, icon, accent, image_storage_key, short_text, facts, website_url
                           FROM dcab.partner_organization_public_v WHERE slug = :s"""), {"s": slug}).mappings().first()
    if r is None:
        raise AppError("not_found", "No such partner organization.", 404)
    ids = ids_for_keys(db, [r["image_storage_key"]])
    return {"slug": r["slug"], "name": r["name"], "icon": r["icon"], "accent": r["accent"],
            "image_url": media_url(ids.get(r["image_storage_key"])), "short_text": r["short_text"],
            "facts": r["facts"], "website_url": r["website_url"]}
