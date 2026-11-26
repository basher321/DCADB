"""Pages with undo (specs/backend/08_website_content.md contract 3). Every change of title, summary,
body or status keeps the previous text as a page_revisions row (DB-07 trigger)."""
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..core.markdown import render
from .media_service import audit, write

FIELDS = ("slug", "title", "summary", "body_markdown", "seo_title", "seo_description")
ADMIN_COLUMNS = "id, slug, title, summary, body_markdown, seo_title, seo_description, status, published_at, updated_at"


def get(db: Session, page_id):
    row = db.execute(text(f"SELECT {ADMIN_COLUMNS} FROM dcab.pages WHERE id = :i"), {"i": str(page_id)}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such page.", 404)
    return {**row, "body_html": render(row["body_markdown"])}


def admin_list(db: Session):
    return db.execute(text(f"SELECT {ADMIN_COLUMNS} FROM dcab.pages ORDER BY slug")).mappings().all()


def create(db: Session, *, actor, fields: dict):
    fields = {k: v for k, v in fields.items() if k in FIELDS and v is not None}
    cols = list(fields)
    pid = write(db, f"""INSERT INTO dcab.pages ({', '.join(cols)}, updated_by)
                        VALUES ({', '.join(':' + c for c in cols)}, :me) RETURNING id""",
                {**fields, "me": actor.id}).scalar_one()
    audit(db, actor, "content.page_created", f"Page {fields.get('slug')} created", "page", pid)
    db.commit()
    return get(db, pid)


def update(db: Session, *, actor, page_id, fields: dict):
    cur = get(db, page_id)
    changed = {k: v for k, v in fields.items() if k in FIELDS and cur[k] != v}
    if changed:
        write(db, f"UPDATE dcab.pages SET {', '.join(f'{k} = :{k}' for k in changed)}, updated_by = :me WHERE id = :id",
              {**changed, "me": actor.id, "id": cur["id"]})
        audit(db, actor, "content.page_updated", f"Page {cur['slug']} updated", "page", cur["id"],
              {"fields": sorted(changed)})
        db.commit()
    return get(db, page_id)


def set_status(db: Session, *, actor, page_id, status: str):
    cur = get(db, page_id)
    if cur["status"] == status:
        return cur
    write(db, """UPDATE dcab.pages SET status = :s, published_at = COALESCE(published_at, now()), updated_by = :me
                 WHERE id = :id""", {"s": status, "me": actor.id, "id": cur["id"]})
    audit(db, actor, f"content.page_{'published' if status == 'published' else 'archived'}",
          f"Page {cur['slug']} {status}", "page", cur["id"])
    db.commit()
    return get(db, page_id)


def revisions(db: Session, page_id):
    get(db, page_id)
    return db.execute(text("""SELECT r.revision_no, r.title, r.status, u.full_name AS changed_by, r.created_at
                              FROM dcab.page_revisions r LEFT JOIN dcab.users u ON u.id = r.changed_by
                              WHERE r.page_id = :p ORDER BY r.revision_no DESC"""), {"p": str(page_id)}).mappings().all()


def revision(db: Session, page_id, revision_no: int):
    row = db.execute(text("""SELECT r.revision_no, r.title, r.summary, r.body_markdown, r.status,
                                    u.full_name AS changed_by, r.created_at
                             FROM dcab.page_revisions r LEFT JOIN dcab.users u ON u.id = r.changed_by
                             WHERE r.page_id = :p AND r.revision_no = :n"""),
                     {"p": str(page_id), "n": revision_no}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such revision.", 404)
    return {**row, "body_html": render(row["body_markdown"])}


def restore(db: Session, *, actor, page_id, revision_no: int):
    cur = get(db, page_id)
    r = revision(db, page_id, revision_no)
    write(db, """UPDATE dcab.pages SET title = :t, summary = :s, body_markdown = :b, status = :st,
                 published_at = CASE WHEN :st = 'draft' THEN published_at ELSE COALESCE(published_at, now()) END,
                 updated_by = :me WHERE id = :id""",
          {"t": r["title"], "s": r["summary"], "b": r["body_markdown"], "st": r["status"], "me": actor.id,
           "id": cur["id"]})
    audit(db, actor, "content.page_restored", f"Page {cur['slug']} restored to revision {revision_no}", "page",
          cur["id"], {"revision_no": revision_no})
    db.commit()
    return get(db, page_id)


def public(db: Session, slug: str):
    row = db.execute(text("SELECT slug, title, summary, body_markdown, seo_title, seo_description, published_at, "
                          "updated_at FROM dcab.page_public_v WHERE slug = :s"), {"s": slug}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such page.", 404)
    out = {k: row[k] for k in ("slug", "title", "summary", "seo_title", "seo_description", "published_at",
                               "updated_at")}
    out["body_html"] = render(row["body_markdown"])
    return out
