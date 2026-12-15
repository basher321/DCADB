"""Members: own record, profile, photo, digital ID, admin member database
(specs/backend/05_members.md). Every member-portal query uses the caller's own member id."""
import hashlib
import io

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core import storage
from ..core.auth import PUBLIC_BASE_URL
from ..core.errors import AppError
from ..core.numbers import dhaka_today
from ..core.pagination import like_contains, offset
from ..schemas.audit import AUDIT_SELECT
from .audit import write_audit

PHOTO_MAX_BYTES = 2 * 1024 * 1024
PROFILE_COLUMNS = {"profession": "profession", "organization": "organization_name", "designation": "designation",
                   "city": "city", "division": "division", "bio": "bio", "show_in_directory": "directory_visible",
                   "full_name": "display_name"}

MEMBER_SELECT = """SELECT m.*, c.code AS category_code, c.name AS category_name, c.billing_period,
                          c.fee_poisha AS category_fee
                   FROM dcab.members m JOIN dcab.membership_categories c ON c.id = m.category_id"""


def photo_version(key: str | None) -> str | None:
    return hashlib.sha256(key.encode()).hexdigest()[:16] if key else None


def photo_url(member_id, key: str | None, base_url: str = "") -> str | None:
    if not key:
        return None
    return f"{base_url.rstrip('/')}/v1/files/member-photos/{member_id}?v={photo_version(key)}"


def own_member(db: Session, user_id, lock: bool = False):
    row = db.execute(text(f"{MEMBER_SELECT} WHERE m.user_id = :u" + (" FOR UPDATE OF m" if lock else "")),
                     {"u": user_id}).mappings().first()
    if row is None:
        raise AppError("not_a_member", "You are not a member yet.", 404)
    return row


def member_by_id(db: Session, member_id, lock: bool = False):
    row = db.execute(text(f"{MEMBER_SELECT} WHERE m.id = :id" + (" FOR UPDATE OF m" if lock else "")),
                     {"id": str(member_id)}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such member.", 404)
    return row


def profile_out(m, base_url: str = "") -> dict:
    return {"id": m["id"], "member_no": m["member_no"], "full_name": m["display_name"],
            "category_code": m["category_code"], "category_name": m["category_name"], "status": m["status"],
            "profession": m["profession"], "organization": m["organization_name"], "designation": m["designation"],
            "city": m["city"], "division": m["division"], "bio": m["bio"],
            "show_in_directory": m["directory_visible"], "joined_on": m["joined_on"],
            "valid_until": m["valid_until"], "photo_url": photo_url(m["id"], m["photo_storage_key"], base_url)}


def days_left(valid_until, today=None):
    if valid_until is None:
        return None
    return max(0, (valid_until - (today or dhaka_today())).days)


def overview(db: Session, user_id) -> dict:
    m = own_member(db, user_id)
    unread = db.execute(text("SELECT count(*) FROM dcab.notifications WHERE user_id = :u AND read_at IS NULL"),
                        {"u": user_id}).scalar_one()
    open_inv = db.execute(text("SELECT count(*) FROM dcab.invoices WHERE user_id = :u AND status = 'open'"),
                          {"u": user_id}).scalar_one()
    nxt = db.execute(text("""SELECT e.slug, e.title, e.starts_at, r.status, r.ticket_code
                             FROM dcab.event_registrations r JOIN dcab.events e ON e.id = r.event_id
                             WHERE r.user_id = :u AND r.status IN ('confirmed', 'pending_payment')
                               AND e.ends_at >= now() AND e.status = 'published'
                             ORDER BY e.starts_at LIMIT 1"""), {"u": user_id}).mappings().first()  # BE-07
    return {"member_no": m["member_no"], "full_name": m["display_name"], "category": m["category_name"],
            "status": m["status"], "joined_on": m["joined_on"], "valid_until": m["valid_until"],
            "days_left": days_left(m["valid_until"]), "unread_notifications": unread, "open_invoices": open_inv,
            "next_event": dict(nxt) if nxt else None}


def _apply_changes(db: Session, m, fields: dict) -> dict:
    """UPDATE only the columns that really change; returns {field: [old, new]}."""
    changed, sets, params = {}, [], {"id": m["id"]}
    for field, value in fields.items():
        col = PROFILE_COLUMNS[field]
        if field == "full_name" and not value:
            continue
        if field == "show_in_directory" and value is None:
            continue
        if m[col] != value:
            changed[field] = [m[col], value]
            sets.append(f"{col} = :{col}")
            params[col] = value
    if sets:
        db.execute(text(f"UPDATE dcab.members SET {', '.join(sets)} WHERE id = :id"), params)
    return changed


def update_profile(db: Session, *, user, fields: dict, ip):
    m = own_member(db, user.id, lock=True)
    changed = _apply_changes(db, m, fields)
    if changed:
        write_audit(db, "member.profile_updated", f"Member {m['member_no']} updated their profile", user.id,
                    user.role, ip, details={"changed": changed}, entity_type="member", entity_id=m["id"])
        db.commit()
    return own_member(db, user.id)


def change_photo(db: Session, *, user, fileobj, ip):
    m = own_member(db, user.id, lock=True)
    stored = storage.save_upload(fileobj, f"public/member-photos/{m['id']}", max_bytes=PHOTO_MAX_BYTES,
                                 images_only=True)
    db.execute(text("UPDATE dcab.members SET photo_storage_key = :k WHERE id = :id"), {"k": stored.key, "id": m["id"]})
    write_audit(db, "member.photo_changed", f"Member {m['member_no']} changed their photo", user.id, user.role, ip,
                details={"sha256": stored.sha256}, entity_type="member", entity_id=m["id"])
    db.commit()
    return own_member(db, user.id)


# --- digital ID ---------------------------------------------------------------------------------------------------

def _card_code(db: Session, member_id) -> str:
    code = db.execute(text("SELECT verify_code FROM dcab.member_id_cards WHERE member_id = :m AND status = 'active'"),
                      {"m": member_id}).scalar_one_or_none()
    if code is None:
        raise AppError("not_found", "Your digital ID card is not ready yet.", 404)
    return code


def verify_url(code: str) -> str:
    return f"{PUBLIC_BASE_URL or 'https://dcaban.org'}/verify/{code}"


def _qr(url: str):
    import segno
    return segno.make(url, error="m")


def digital_id(db: Session, user_id) -> dict:
    m = own_member(db, user_id)
    url = verify_url(_card_code(db, m["id"]))
    out = io.BytesIO()
    _qr(url).save(out, kind="svg", xmldecl=False, svgns=False, scale=4, nl=False)  # inline SVG: no URL at all
    return {"member_no": m["member_no"], "full_name": m["display_name"], "category_name": m["category_name"],
            "status": m["status"], "valid_until": m["valid_until"], "verify_url": url,
            "qr_svg": out.getvalue().decode()}


def digital_id_png(db: Session, user_id) -> bytes:
    m = own_member(db, user_id)
    out = io.BytesIO()
    _qr(verify_url(_card_code(db, m["id"]))).save(out, kind="png", scale=10)
    return out.getvalue()


# --- admin --------------------------------------------------------------------------------------------------------

def admin_list(db: Session, *, q, status, category, division, expiring_within_days, page, limit):
    today = dhaka_today()
    params = {"like": like_contains(q) if q else None, "status": status, "category": category, "division": division,
              "today": today, "days": expiring_within_days}
    where = """WHERE (CAST(:like AS text) IS NULL OR m.member_no ILIKE :like ESCAPE '\\'
                      OR m.display_name ILIKE :like ESCAPE '\\' OR u.email ILIKE :like ESCAPE '\\')
                 AND (CAST(:status AS text) IS NULL OR m.status = :status)
                 AND (CAST(:category AS text) IS NULL OR c.code = :category)
                 AND (CAST(:division AS text) IS NULL OR m.division = :division)
                 AND (CAST(:days AS integer) IS NULL
                      OR m.valid_until BETWEEN CAST(:today AS date) AND CAST(:today AS date) + CAST(:days AS integer))"""
    base = """FROM dcab.members m JOIN dcab.membership_categories c ON c.id = m.category_id
              JOIN dcab.users u ON u.id = m.user_id"""
    total = db.execute(text(f"SELECT count(*) {base} {where}"), params).scalar_one()
    # BE-24: the mobile number too, for the WhatsApp buttons on the admin members page
    rows = db.execute(text(f"""SELECT m.id, m.member_no, m.display_name AS full_name, u.email, u.phone,
                                      c.name AS category_name,
                                      m.status, m.division, m.valid_until, m.joined_on
                               {base} {where} ORDER BY m.member_no LIMIT :limit OFFSET :offset"""),
                      {**params, "limit": limit, "offset": offset(page, limit)}).mappings().all()
    return rows, total


def admin_detail(db: Session, member_id, base_url: str = ""):
    from . import renewal_service, upgrade_service
    from ..schemas.audit import audit_item

    m = member_by_id(db, member_id)
    user = db.execute(text("SELECT email, phone FROM dcab.users WHERE id = :u"), {"u": m["user_id"]}).mappings().one()
    invoices = db.execute(text("""SELECT i.id, i.invoice_no, i.purpose, i.total_poisha, i.status FROM dcab.invoices i
                                  WHERE i.member_id = :m
                                     OR i.membership_period_id IN (SELECT id FROM dcab.membership_periods
                                                                   WHERE member_id = :m)
                                     OR i.change_request_id IN (SELECT id FROM dcab.membership_change_requests
                                                                WHERE member_id = :m)
                                  ORDER BY i.created_at DESC, i.id"""), {"m": m["id"]}).mappings().all()
    audit = db.execute(text(f"""{AUDIT_SELECT} WHERE a.entity_type = 'member' AND a.entity_id = :m
                               ORDER BY a.occurred_at DESC, a.id DESC LIMIT 20"""), {"m": m["id"]}).mappings().all()
    return {"member": profile_out(m, base_url), "email": user["email"], "phone": user["phone"],
            "status_note": m["status_note"], "periods": renewal_service.periods(db, m["id"]),
            "invoices": [dict(i) for i in invoices],
            "change_requests": upgrade_service.requests_of(db, m["id"]),
            "recent_audit": [audit_item(r).model_dump(mode="json") for r in audit]}


def admin_update(db: Session, *, actor, member_id, fields: dict, ip):
    m = member_by_id(db, member_id, lock=True)
    changed = _apply_changes(db, m, fields)
    if changed:
        write_audit(db, "member.updated", f"Member {m['member_no']} updated by staff", actor.id, actor.role, ip,
                    details={"changed": changed}, entity_type="member", entity_id=m["id"])
        db.commit()
    return member_by_id(db, member_id)


def admin_set_status(db: Session, *, actor, member_id, action: str, reason: str, ip):
    m = member_by_id(db, member_id, lock=True)
    today = dhaka_today()
    if action == "suspend" and m["status"] in ("active", "expired"):
        new, sql = "suspended", "status = 'suspended', status_note = :r"
    elif action == "restore" and m["status"] == "suspended":
        new = "active" if m["valid_until"] is None or m["valid_until"] >= today else "expired"
        sql = "status = :new, status_note = :r"
    elif action == "archive" and m["status"] != "terminated":
        new, sql = "terminated", "status = 'terminated', terminated_at = now(), status_note = :r"
    else:
        raise AppError("invalid_status", f"This member is {m['status']}; that is not possible now.", 409,
                       {"status": m["status"]})
    db.execute(text(f"UPDATE dcab.members SET {sql} WHERE id = :id"), {"r": reason, "new": new, "id": m["id"]})
    action_name = {"suspend": "member.suspended", "restore": "member.restored", "archive": "member.archived"}[action]
    write_audit(db, action_name, f"Member {m['member_no']} {new}: {reason}", actor.id, actor.role, ip,
                details={"reason": reason, "from_status": m["status"], "to_status": new},
                entity_type="member", entity_id=m["id"])
    db.commit()
    return member_by_id(db, member_id)
