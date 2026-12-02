"""Staff management rules (specs/backend/03_staff_audit.md), plain SQL.

Every change locks the super_admin rows together with the target and the actor in one
SELECT ... ORDER BY id FOR UPDATE, so the "never zero active super_admins" check and the
change happen on current values in one transaction, and two requests never deadlock.
"""
from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, PUBLIC_BASE_URL, now
from ..core.errors import AppError
from ..core.permissions import AREAS, STAFF_ROLES, defaults, effective, split
from ..core.pagination import like_contains, offset
from ..core.security import hash_password, new_token, token_hash
from ..schemas.admin_users import USER_ADMIN_COLUMNS
from ..schemas.audit import AUDIT_SELECT
from .audit import write_audit
from .outbox import queue_email

INVITE_HOURS = 72
HIGH_ROLES = ("admin", "super_admin")

NOT_FOUND = ("not_found", "No such account.", 404)


# --- reading ----------------------------------------------------------------------------------------------------

def list_users(db: Session, *, q: str | None, role: str | None, status: str | None, page: int, limit: int):
    params = {"like": like_contains(q) if q else None, "role": role, "status": status}
    where = """WHERE (CAST(:like AS text) IS NULL OR email ILIKE :like ESCAPE '\\' OR full_name ILIKE :like ESCAPE '\\')
                 AND (CAST(:role AS text) IS NULL OR role = :role)
                 AND (CAST(:status AS text) IS NULL OR status = :status)"""
    total = db.execute(text(f"SELECT count(*) FROM dcab.users {where}"), params).scalar_one()
    rows = db.execute(text(f"""SELECT {USER_ADMIN_COLUMNS} FROM dcab.users {where}
                               ORDER BY created_at DESC, id DESC LIMIT :limit OFFSET :offset"""),
                      {**params, "limit": limit, "offset": offset(page, limit)}).mappings().all()
    return rows, total


def get_user(db: Session, user_id):
    row = db.execute(text(f"SELECT {USER_ADMIN_COLUMNS} FROM dcab.users WHERE id = :id"),
                     {"id": user_id}).mappings().first()
    if row is None:
        raise AppError(*NOT_FOUND)
    return row


def recent_audit_for_user(db: Session, user_id, limit: int = 20):
    return db.execute(text(f"""{AUDIT_SELECT}
                               WHERE a.entity_type = 'user' AND a.entity_id = :id
                               ORDER BY a.occurred_at DESC, a.id DESC LIMIT :n"""),
                      {"id": user_id, "n": limit}).mappings().all()


# --- locking and checks -----------------------------------------------------------------------------------------

def _lock_people(db: Session, target_id, actor_id):
    """Lock every super_admin row plus the target and the actor, in id order."""
    rows = db.execute(text("""SELECT id, role, status, email_verified_at FROM dcab.users
                              WHERE role = 'super_admin' OR id IN (:target, :actor)
                              ORDER BY id FOR UPDATE"""),
                      {"target": str(target_id), "actor": str(actor_id)}).mappings().all()
    by_id = {str(r["id"]): r for r in rows}
    target = by_id.get(str(target_id))
    if target is None:
        raise AppError(*NOT_FOUND)
    actor = by_id.get(str(actor_id))
    active_supers = {k for k, r in by_id.items() if r["role"] == "super_admin" and r["status"] == "active"}
    return target, actor, active_supers


def _not_self(actor: CurrentUser, target_id) -> None:
    if str(target_id) == actor.id:
        raise AppError("cannot_change_self", "You cannot change your own account here.", 400)


def _is_last_super_admin(target, active_supers) -> bool:
    return target["role"] == "super_admin" and target["status"] == "active" and active_supers == {str(target["id"])}


def _require_super_admin(actor_row) -> None:
    if actor_row is None or actor_row["role"] != "super_admin":
        raise AppError("forbidden", "Only a super admin can manage admins and super admins.", 403)


def _last_super_admin_error():
    return AppError("last_super_admin", "This is the last active super admin; it cannot be removed.", 409)


# --- invite -----------------------------------------------------------------------------------------------------

def invite_staff(db: Session, *, actor: CurrentUser, email: str, full_name: str, role: str, ip):
    actor_role = db.execute(text("SELECT role FROM dcab.users WHERE id = :id FOR SHARE"),
                            {"id": actor.id}).scalar_one()
    if role in HIGH_ROLES and actor_role != "super_admin":
        raise AppError("forbidden", "Only a super admin can invite an admin or a super admin.", 403)
    existing = db.execute(text("SELECT id, role, status FROM dcab.users WHERE lower(email) = lower(:e) FOR UPDATE"),
                          {"e": email}).mappings().first()
    resent = False
    if existing is None:
        uid = db.execute(text("""INSERT INTO dcab.users (email, full_name, password_hash, role, status)
                                 VALUES (:e, :n, :h, :r, 'pending_verification') RETURNING id"""),
                         {"e": email, "n": full_name, "h": hash_password(new_token()), "r": role}).scalar_one()
    elif existing["status"] == "pending_verification" and existing["role"] == role:
        uid, resent = existing["id"], True
        email = db.execute(text("SELECT email FROM dcab.users WHERE id = :id"), {"id": uid}).scalar_one()
    else:
        raise AppError("email_exists", "An account with this email already exists.", 409)

    token = new_token()
    db.execute(text("""INSERT INTO dcab.auth_tokens (user_id, purpose, token_hash, expires_at)
                       VALUES (:u, 'reset_password', :h, :exp)"""),
               {"u": uid, "h": token_hash(token), "exp": now() + timedelta(hours=INVITE_HOURS)})
    queue_email(db, user_id=uid, to=email, template="auth.staff_invite",
                subject="You are invited to the DCAB staff portal",
                body=(f"Hello {full_name},\n\nYou have been invited to the DCAB staff portal. Choose your "
                      f"password here to activate your account:\n{{link}}\n\nThis link works once, for "
                      f"{INVITE_HOURS} hours. If you were not expecting this, you can ignore this email."),
                link=f"{PUBLIC_BASE_URL or 'https://dcaban.org'}/set-password?token={token}", mandatory=True)
    details = {"role": role, "resent": True} if resent else {"role": role}
    write_audit(db, "staff.invited", f"Staff invite sent ({role})" + (" again" if resent else ""),
                actor.id, actor_role, ip, details=details, entity_id=uid)
    db.commit()
    return get_user(db, uid)


# --- role -------------------------------------------------------------------------------------------------------

def change_role(db: Session, *, actor: CurrentUser, target_id, role: str, ip):
    _not_self(actor, target_id)
    target, actor_row, active_supers = _lock_people(db, target_id, actor.id)
    if target["role"] == role:
        # nothing changes and no audit row; the request's session ends (and releases the locks)
        return get_user(db, target_id)
    if target["role"] == "super_admin" and _is_last_super_admin(target, active_supers):
        raise _last_super_admin_error()
    if target["role"] in HIGH_ROLES or role in HIGH_ROLES:
        _require_super_admin(actor_row)
    db.execute(text("UPDATE dcab.users SET role = :r WHERE id = :id"), {"r": role, "id": target_id})
    # BE-18: a role change resets the person's permission list to the new role's defaults
    reset = db.execute(text("""UPDATE dcab.staff_permissions SET grants = '{}', denies = '{}', updated_by = :a
                               WHERE user_id = :id AND (grants <> '{}' OR denies <> '{}')"""),
                       {"a": actor.id, "id": target_id}).rowcount
    details = {"from": target["role"], "to": role}
    if reset:
        details["permissions_reset"] = True
    write_audit(db, "user.role_changed", f"Role changed from {target['role']} to {role}", actor.id,
                actor_row["role"] if actor_row else actor.role, ip, details=details, entity_id=target_id)
    db.commit()
    return get_user(db, target_id)


# --- permissions (BE-18, specs/backend/18_staff_permissions.md) --------------------------------------------------

def _permissions_out(user_id, role: str, grants, denies) -> dict:
    base, have = defaults(role), set(effective(role, grants, denies))
    return {"user_id": user_id, "role": role, "editable": role in STAFF_ROLES,
            "items": [{"key": k, "label": label, "default": k in base, "allowed": k in have}
                      for k, (label, _) in AREAS.items()]}


def get_permissions(db: Session, user_id) -> dict:
    row = db.execute(text("""SELECT u.id, u.role, sp.grants, sp.denies FROM dcab.users u
                             LEFT JOIN dcab.staff_permissions sp ON sp.user_id = u.id WHERE u.id = :id"""),
                     {"id": user_id}).mappings().first()
    if row is None:
        raise AppError(*NOT_FOUND)
    return _permissions_out(row["id"], row["role"], row["grants"], row["denies"])


def set_permissions(db: Session, *, actor: CurrentUser, target_id, wanted, ip) -> dict:
    """Super admin only (the route checks it; checked again on the locked actor row). Writes the person's
    grants/denies so the effective list equals `wanted`, with one audit row, in one transaction."""
    _not_self(actor, target_id)
    target, actor_row, _ = _lock_people(db, target_id, actor.id)
    _require_super_admin(actor_row)
    if target["role"] not in STAFF_ROLES:
        raise AppError("not_staff", "Permissions can be set only for content editors, finance staff and admins.",
                       409, {"role": target["role"]})
    old = db.execute(text("SELECT grants, denies FROM dcab.staff_permissions WHERE user_id = :id FOR UPDATE"),
                     {"id": target_id}).mappings().first()
    before = set(effective(target["role"], old and old["grants"], old and old["denies"]))
    after = set(wanted)
    grants, denies = split(target["role"], after)
    if before == after:
        return _permissions_out(target["id"], target["role"], grants, denies)
    db.execute(text("""INSERT INTO dcab.staff_permissions (user_id, grants, denies, updated_by)
                       VALUES (:id, CAST(:g AS text[]), CAST(:d AS text[]), :a)
                       ON CONFLICT (user_id) DO UPDATE SET grants = EXCLUDED.grants, denies = EXCLUDED.denies,
                                                           updated_by = EXCLUDED.updated_by"""),
               {"id": target_id, "g": grants, "d": denies, "a": actor.id})
    added, removed = sorted(after - before), sorted(before - after)
    parts = ([f"added {', '.join(added)}"] if added else []) + ([f"removed {', '.join(removed)}"] if removed else [])
    write_audit(db, "user.permissions_changed", "Permissions changed: " + "; ".join(parts), actor.id,
                actor_row["role"], ip, details={"added": added, "removed": removed, "role": target["role"]},
                entity_id=target_id)
    db.commit()
    return _permissions_out(target["id"], target["role"], grants, denies)


# --- suspend / restore / archive / unlock --------------------------------------------------------------------------

_ACTIONS = {
    "suspend": ("user.suspended", ("active",)),
    "restore": ("user.restored", ("suspended",)),
    "archive": ("user.archived", ("active", "suspended")),
}


def set_status(db: Session, *, actor: CurrentUser, target_id, action: str, reason: str, ip):
    audit_action, allowed_from = _ACTIONS[action]
    _not_self(actor, target_id)
    target, actor_row, active_supers = _lock_people(db, target_id, actor.id)
    # last-super_admin first: the losing side of a race answers 409, as the spec says
    if action in ("suspend", "archive") and _is_last_super_admin(target, active_supers):
        raise _last_super_admin_error()
    if target["role"] in HIGH_ROLES:
        _require_super_admin(actor_row)
    if target["status"] not in allowed_from:
        raise AppError("invalid_status", f"This account is {target['status']}; it cannot be {action}d.", 409,
                       {"status": target["status"]})

    if action == "suspend":
        db.execute(text("UPDATE dcab.users SET status = 'suspended' WHERE id = :id"), {"id": target_id})
    elif action == "archive":
        db.execute(text("UPDATE dcab.users SET status = 'archived', archived_at = now() WHERE id = :id"),
                   {"id": target_id})
    else:
        db.execute(text("""UPDATE dcab.users
                           SET status = CASE WHEN email_verified_at IS NULL THEN 'pending_verification'
                                             ELSE 'active' END,
                               failed_login_count = 0, locked_until = NULL
                           WHERE id = :id"""), {"id": target_id})
    if action in ("suspend", "archive"):
        db.execute(text("UPDATE dcab.user_sessions SET revoked_at = now() WHERE user_id = :id AND revoked_at IS NULL"),
                   {"id": target_id})
    write_audit(db, audit_action, f"Account {action}d: {reason}", actor.id, actor_row["role"], ip,
                details={"reason": reason, "from_status": target["status"]}, entity_id=target_id)
    db.commit()
    return get_user(db, target_id)


def unlock(db: Session, *, actor: CurrentUser, target_id, ip):
    target, actor_row, _ = _lock_people(db, target_id, actor.id)
    if target["role"] in HIGH_ROLES and str(target_id) != actor.id:
        _require_super_admin(actor_row)
    db.execute(text("UPDATE dcab.users SET locked_until = NULL, failed_login_count = 0 WHERE id = :id"),
               {"id": target_id})
    write_audit(db, "user.unlocked", "Account unlocked", actor.id, actor_row["role"], ip, entity_id=target_id)
    db.commit()
    return get_user(db, target_id)
