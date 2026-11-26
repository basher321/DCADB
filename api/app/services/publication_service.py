"""Publications (specs/backend/08_website_content.md contract 6). members_only PDFs are served only to
active members and staff; the public media route never serves them."""
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core import storage
from ..core.errors import AppError
from .media_service import audit, ids_for_keys, media_url, write

FIELDS = ("slug", "kind", "title", "issue_label", "published_on", "cover_media_id", "pdf_media_id", "access")
COLUMNS = ("id, slug, kind, title, issue_label, published_on, cover_media_id, pdf_media_id, access, status, "
           "published_at, updated_at")
STAFF_ROLES = ("content_editor", "finance", "admin", "super_admin")


def get(db: Session, pub_id):
    r = db.execute(text(f"SELECT {COLUMNS} FROM dcab.publications WHERE id = :i"), {"i": str(pub_id)}).mappings().first()
    if r is None:
        raise AppError("not_found", "No such publication.", 404)
    return {**r, "cover_url": media_url(r["cover_media_id"])}


def admin_list(db: Session):
    return [{**r, "cover_url": media_url(r["cover_media_id"])}
            for r in db.execute(text(f"SELECT {COLUMNS} FROM dcab.publications ORDER BY published_on DESC NULLS FIRST, "
                                     "created_at DESC LIMIT 500")).mappings()]


def _clean(fields):
    return {k: (str(v) if k.endswith("media_id") and v else v) for k, v in fields.items() if k in FIELDS}


def create(db: Session, *, actor, fields: dict):
    f = {k: v for k, v in _clean(fields).items() if v is not None}
    pid = write(db, f"""INSERT INTO dcab.publications ({', '.join(f)}, created_by)
                        VALUES ({', '.join(':' + c for c in f)}, :me) RETURNING id""", {**f, "me": actor.id}).scalar_one()
    audit(db, actor, "content.publication_created", f"Publication {f.get('slug')} created", "publication", pid)
    db.commit()
    return get(db, pid)


def update(db: Session, *, actor, pub_id, fields: dict):
    cur = get(db, pub_id)
    changed = {k: v for k, v in _clean(fields).items() if str(cur[k]) != str(v)}
    if changed:
        write(db, f"UPDATE dcab.publications SET {', '.join(f'{k} = :{k}' for k in changed)} WHERE id = :id",
              {**changed, "id": cur["id"]})
        audit(db, actor, "content.publication_updated", f"Publication {cur['slug']} updated", "publication", cur["id"],
              {"fields": sorted(changed)})
        db.commit()
    return get(db, pub_id)


def set_status(db: Session, *, actor, pub_id, status: str):
    cur = get(db, pub_id)
    if cur["status"] != status:
        write(db, "UPDATE dcab.publications SET status = :s, published_at = COALESCE(published_at, now()) WHERE id = :id",
              {"s": status, "id": cur["id"]})
        audit(db, actor, f"content.publication_{'published' if status == 'published' else 'archived'}",
              f"Publication {cur['slug']} {status}", "publication", cur["id"])
        db.commit()
    return get(db, pub_id)


def public_list(db: Session):
    rows = db.execute(text("""SELECT slug, kind, title, issue_label, published_on, cover_storage_key, access, published_at
                              FROM dcab.publication_public_v ORDER BY published_on DESC NULLS LAST, published_at DESC
                              LIMIT 500""")).mappings().all()
    ids = ids_for_keys(db, [r["cover_storage_key"] for r in rows])
    return [{"slug": r["slug"], "kind": r["kind"], "title": r["title"], "issue_label": r["issue_label"],
             "published_on": r["published_on"], "cover_url": media_url(ids.get(r["cover_storage_key"])),
             "access": r["access"], "pdf_url": f"/v1/publications/{r['slug']}/pdf"} for r in rows]


def pdf_for(db: Session, slug: str, user):
    """(path, access) after the access check; 401 sign_in_required / 403 members_only / 404."""
    row = db.execute(text("""SELECT v.access, m.storage_key FROM dcab.publication_public_v v
                             JOIN dcab.publications p ON p.id = v.id
                             JOIN dcab.media_assets m ON m.id = p.pdf_media_id
                             WHERE v.slug = :s"""), {"s": slug}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such publication.", 404)
    if row["access"] == "members_only":
        if user is None:
            raise AppError("sign_in_required", "Please sign in to read this publication.", 401)
        member = db.execute(text("SELECT 1 FROM dcab.members WHERE user_id = :u AND status = 'active'"),
                            {"u": user.id}).first()
        if not member and user.role not in STAFF_ROLES:
            raise AppError("members_only", "This publication is for DCAB members only.", 403)
    try:
        path = storage.path_for(row["storage_key"])
    except ValueError:
        raise AppError("not_found", "No such publication.", 404) from None
    if not path.is_file():
        raise AppError("not_found", "No such publication.", 404)
    return path, row["access"]
