"""Committees and leadership (specs/backend/08_website_content.md contract 8), mapped onto DB-04:
serial_no -> position_order, term_start -> joined_on, ended_on -> left_on, dissolve -> is_active
false with term_end. Public answers come from leadership_v / committee_public_v only."""
import hashlib

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core import storage
from ..core.errors import AppError
from .media_service import audit, write

COMMITTEE_FIELDS = ("slug", "name", "kind", "division", "description", "term_start", "term_end", "display_order")
COMMITTEE_COLUMNS = ("id, slug, name, kind, division, description, term_start, term_end, is_active, display_order, "
                     "updated_at")
PERSON_COLUMNS = ("p.id, p.committee_id, p.member_id, p.full_name, p.position, p.position_order, p.designation, p.bio, "
                  "p.photo_storage_key, p.public_email, p.public_phone, p.status, p.joined_on, p.left_on, "
                  "m.member_no")
PHOTO_MAX = 2 * 1024 * 1024


def photo_url(person_id, key: str | None) -> str | None:
    if not key:
        return None
    return f"/v1/files/committee-photos/{person_id}?v={hashlib.sha256(key.encode()).hexdigest()[:12]}"


def initials(name: str) -> str:
    parts = [p for p in (name or "").replace(".", " ").split() if p[:1].isalpha()]
    return "".join(p[0].upper() for p in (parts[:1] + parts[-1:] if len(parts) > 1 else parts))[:2]


def person_out(p) -> dict:
    out = {k: p[k] for k in ("id", "committee_id", "full_name", "position", "position_order", "designation", "bio",
                             "public_email", "public_phone", "status", "joined_on", "left_on", "member_no")}
    out.update(serial_no=p["position_order"], photo_url=photo_url(p["id"], p["photo_storage_key"]))
    return out


# --- committees -----------------------------------------------------------------------------------------------------

def get(db: Session, committee_id, with_members: bool = False):
    c = db.execute(text(f"SELECT {COMMITTEE_COLUMNS} FROM dcab.committees WHERE id = :i"),
                   {"i": str(committee_id)}).mappings().first()
    if c is None:
        raise AppError("not_found", "No such committee.", 404)
    out = dict(c)
    if with_members:
        rows = db.execute(text(f"""SELECT {PERSON_COLUMNS} FROM dcab.committee_members p
                                   LEFT JOIN dcab.members m ON m.id = p.member_id WHERE p.committee_id = :c
                                   ORDER BY p.status, dcab.committee_position_rank(p.position), p.position_order,
                                            p.full_name"""), {"c": c["id"]}).mappings().all()
        out["members"] = [person_out(r) for r in rows]
    return out


def admin_list(db: Session, *, active: bool | None, kind: str | None):
    return db.execute(text(f"""SELECT {COMMITTEE_COLUMNS} FROM dcab.committees
                               WHERE (CAST(:a AS boolean) IS NULL OR is_active = :a)
                                 AND (CAST(:k AS text) IS NULL OR kind = :k)
                               ORDER BY is_active DESC, display_order, name"""), {"a": active, "k": kind}).mappings().all()


def _slug(db: Session, name: str) -> str:
    from .event_service import slugify
    return slugify(db, name, "committees")


def create(db: Session, *, actor, fields: dict):
    f = {k: v for k, v in fields.items() if k in COMMITTEE_FIELDS and v is not None}
    f["slug"] = f.get("slug") or _slug(db, f["name"])
    db.execute(text("LOCK TABLE dcab.committees IN SHARE ROW EXCLUSIVE MODE"))
    if f.get("kind") == "divisional" and db.execute(text(
            "SELECT 1 FROM dcab.committees WHERE kind = 'divisional' AND division = :d AND is_active"),
            {"d": f.get("division")}).first():
        raise AppError("committee_exists", "There is already an active committee for this division.", 409)
    try:
        cid = write(db, f"""INSERT INTO dcab.committees ({', '.join(f)}, created_by, updated_by)
                            VALUES ({', '.join(':' + c for c in f)}, :me, :me) RETURNING id""",
                    {**f, "me": actor.id}).scalar_one()
    except AppError as e:
        if e.code == "slug_taken" and f.get("kind") == "central":
            raise AppError("committee_exists", "There is already an active central committee.", 409) from None
        raise
    audit(db, actor, "committee.created", f"Committee {f['name']} created", "committee", cid)
    db.commit()
    return get(db, cid)


def update(db: Session, *, actor, committee_id, fields: dict):
    cur = get(db, committee_id)
    changed = {k: v for k, v in fields.items() if k in COMMITTEE_FIELDS and str(cur[k]) != str(v)}
    if changed:
        write(db, f"UPDATE dcab.committees SET {', '.join(f'{k} = :{k}' for k in changed)}, updated_by = :me "
                  "WHERE id = :id", {**changed, "me": actor.id, "id": cur["id"]})
        audit(db, actor, "committee.updated", f"Committee {cur['name']} updated", "committee", cur["id"],
              {"fields": sorted(changed)})
        db.commit()
    return get(db, committee_id)


def dissolve(db: Session, *, actor, committee_id, dissolved_on):
    cur = get(db, committee_id)
    if not cur["is_active"]:
        raise AppError("invalid_status", "This committee is already dissolved.", 409)
    write(db, "UPDATE dcab.committees SET is_active = false, term_end = :d, updated_by = :me WHERE id = :id",
          {"d": dissolved_on, "me": actor.id, "id": cur["id"]})
    audit(db, actor, "committee.dissolved", f"Committee {cur['name']} dissolved", "committee", cur["id"],
          {"dissolved_on": str(dissolved_on)})
    db.commit()
    return get(db, committee_id)


# --- people -----------------------------------------------------------------------------------------------------------

def person(db: Session, person_id, lock: bool = False):
    p = db.execute(text(f"""SELECT {PERSON_COLUMNS} FROM dcab.committee_members p
                            LEFT JOIN dcab.members m ON m.id = p.member_id WHERE p.id = :i"""
                        + (" FOR UPDATE OF p" if lock else "")), {"i": str(person_id)}).mappings().first()
    if p is None:
        raise AppError("not_found", "No such committee member.", 404)
    return p


def _person_fields(fields: dict) -> dict:
    mapping = {"serial_no": "position_order", "term_start": "joined_on"}
    allowed = ("full_name", "position", "serial_no", "designation", "bio", "public_email", "public_phone", "term_start")
    return {mapping.get(k, k): v for k, v in fields.items() if k in allowed}


def add_person(db: Session, *, actor, committee_id, fields: dict):
    c = get(db, committee_id)
    db.execute(text("SELECT 1 FROM dcab.committees WHERE id = :i FOR UPDATE"), {"i": c["id"]})
    f = {k: v for k, v in _person_fields(fields).items() if v is not None}
    member_no = fields.get("member_no")
    if member_no:
        m = db.execute(text("SELECT id, display_name FROM dcab.members WHERE member_no = :n"),
                       {"n": member_no}).mappings().first()
        if m is None:
            raise AppError("validation_error", "No member has this member number.", 422,
                           {"fields": [{"field": "member_no", "message": "unknown member number"}]})
        if db.execute(text("""SELECT 1 FROM dcab.committee_members WHERE committee_id = :c AND member_id = :m
                              AND status = 'active'"""), {"c": c["id"], "m": m["id"]}).first():
            raise AppError("already_on_committee", "This member already has a seat on this committee.", 409)
        f["member_id"] = str(m["id"])
        f.setdefault("full_name", m["display_name"])
    if not f.get("full_name"):
        raise AppError("validation_error", "Enter the person's full name.", 422)
    pid = write(db, f"""INSERT INTO dcab.committee_members (committee_id, {', '.join(f)}, created_by, updated_by)
                        VALUES (:c, {', '.join(':' + k for k in f)}, :me, :me) RETURNING id""",
                {**f, "c": c["id"], "me": actor.id}).scalar_one()
    audit(db, actor, "committee.member_added", f"{f['full_name']} added to {c['name']}", "committee_member", pid,
          {"position": f.get("position")})
    db.commit()
    return person_out(person(db, pid))


def update_person(db: Session, *, actor, person_id, fields: dict):
    cur = person(db, person_id, lock=True)
    changed = {k: v for k, v in _person_fields(fields).items() if str(cur[k]) != str(v)}
    if changed:
        write(db, f"UPDATE dcab.committee_members SET {', '.join(f'{k} = :{k}' for k in changed)}, updated_by = :me "
                  "WHERE id = :id", {**changed, "me": actor.id, "id": cur["id"]})
        audit(db, actor, "committee.member_updated", f"{cur['full_name']} updated", "committee_member", cur["id"],
              {"fields": sorted(changed)})
        db.commit()
    return person_out(person(db, person_id))


def set_photo(db: Session, *, actor, person_id, fileobj):
    cur = person(db, person_id, lock=True)
    stored = storage.save_upload(fileobj, f"public/committee-photos/{cur['id']}", max_bytes=PHOTO_MAX, images_only=True,
                                 allow_webp=True, square=800)
    db.execute(text("UPDATE dcab.committee_members SET photo_storage_key = :k, updated_by = :me WHERE id = :id"),
               {"k": stored.key, "me": actor.id, "id": cur["id"]})
    audit(db, actor, "committee.photo_changed", f"Photo of {cur['full_name']} changed", "committee_member", cur["id"],
          {"sha256": stored.sha256})
    db.commit()
    return person_out(person(db, person_id))


def end_person(db: Session, *, actor, person_id, ended_on):
    cur = person(db, person_id, lock=True)
    if cur["status"] != "active":
        raise AppError("invalid_status", "This person is already a former member.", 409)
    write(db, "UPDATE dcab.committee_members SET status = 'former', left_on = :d, updated_by = :me WHERE id = :id",
          {"d": ended_on, "me": actor.id, "id": cur["id"]})
    audit(db, actor, "committee.member_ended", f"{cur['full_name']} moved to former", "committee_member", cur["id"],
          {"ended_on": str(ended_on)})
    db.commit()
    return person_out(person(db, person_id))


def order(db: Session, *, actor, committee_id, position: str, ids: list):
    c = get(db, committee_id)
    current = {str(i) for i in db.execute(text("""SELECT id FROM dcab.committee_members WHERE committee_id = :c
                                                  AND position = :p AND status = 'active' FOR UPDATE"""),
                                          {"c": c["id"], "p": position}).scalars().all()}
    given = [str(i) for i in ids]
    if len(given) != len(set(given)) or set(given) != current:
        raise AppError("validation_error", "List every current person of this position exactly once.", 422)
    for n, i in enumerate(given, start=1):
        db.execute(text("UPDATE dcab.committee_members SET position_order = :n, updated_by = :me WHERE id = :i"),
                   {"n": n, "me": actor.id, "i": i})
    audit(db, actor, "committee.reordered", f"{position} order changed in {c['name']}", "committee", c["id"],
          {"position": position, "count": len(given)})
    db.commit()
    return get(db, committee_id, with_members=True)


# --- public -----------------------------------------------------------------------------------------------------------

def _public_person(r) -> dict:
    return {"id": r["person_id"], "full_name": r["full_name"], "position": r["position"],
            "position_label": r["position_label"], "designation": r["designation"], "bio": r["bio"],
            "public_email": r["public_email"], "public_phone": r["public_phone"],
            "photo_url": photo_url(r["person_id"], r["photo_storage_key"]), "initials": initials(r["full_name"])}


def leadership(db: Session):
    rows = db.execute(text("""SELECT person_id, full_name, position, position_label, designation, bio,
                                     photo_storage_key, public_email, public_phone
                              FROM dcab.leadership_v""")).mappings().all()
    return [_public_person(r) for r in rows]


def public_committees(db: Session):
    return db.execute(text("""SELECT slug, name, kind, division, description, term_start, term_end
                              FROM dcab.committees WHERE is_active ORDER BY display_order, name""")).mappings().all()


def public_committee(db: Session, slug: str):
    c = db.execute(text("""SELECT slug, name, kind, division, description, term_start, term_end
                           FROM dcab.committees WHERE slug = :s AND is_active"""), {"s": slug}).mappings().first()
    if c is None:
        raise AppError("not_found", "No such committee.", 404)
    rows = db.execute(text("""SELECT person_id, full_name, position, position_label, designation, bio, photo_storage_key,
                                     public_email, public_phone FROM dcab.committee_public_v WHERE committee_slug = :s
                              ORDER BY position_rank, position_order, full_name"""), {"s": slug}).mappings().all()
    return {**c, "members": [_public_person(r) for r in rows]}


def public_photo_key(db: Session, person_id) -> str | None:
    return db.execute(text("SELECT photo_storage_key FROM dcab.committee_public_v WHERE person_id = :i"),
                      {"i": str(person_id)}).scalar_one_or_none()
