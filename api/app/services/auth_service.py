"""Account rules (specs/backend/02_auth.md), plain SQL through the request's Session.

Each change and its audit_logs row are committed together. Raw tokens and passwords are only
ever in memory: the database gets sha256 hashes, argon2id hashes and encrypted links.
"""
from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.auth import PUBLIC_BASE_URL, SESSION_DAYS, now
from ..core.errors import AppError
from ..core.security import (check_password_length, check_password_rules, hash_password, looks_like_token,
                             needs_rehash, new_token, password_ok, token_hash)
from .audit import write_audit
from .outbox import queue_email

MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15
VERIFY_HOURS = 24
RESET_MINUTES = 60
RESEND_MINUTES = 10

INVALID_TOKEN = ("invalid_token", "This link is invalid or has expired.", 400)
_DUMMY_HASH = hash_password(new_token())  # unknown emails cost the same verify time as real ones

_USER_COLS = """id, email, full_name, phone, role, status, email_verified_at, password_hash,
                failed_login_count, locked_until"""


def _site_url() -> str:
    return PUBLIC_BASE_URL or "https://dcaban.org"


# --- one-time tokens ------------------------------------------------------------------------------------------

def _create_token(db: Session, user_id, purpose: str, lifetime: timedelta) -> str:
    token = new_token()
    db.execute(text("""INSERT INTO dcab.auth_tokens (user_id, purpose, token_hash, expires_at)
                       VALUES (:uid, :purpose, :h, :exp)"""),
               {"uid": user_id, "purpose": purpose, "h": token_hash(token), "exp": now() + lifetime})
    return token


def _use_token(db: Session, token: str, purpose: str):
    """Mark a valid, unused, unexpired token used and return its user id, else invalid_token."""
    if not looks_like_token(token):
        raise AppError(*INVALID_TOKEN)
    uid = db.execute(text("""UPDATE dcab.auth_tokens SET used_at = now()
                             WHERE token_hash = :h AND purpose = :p AND used_at IS NULL AND expires_at > now()
                             RETURNING user_id"""), {"h": token_hash(token), "p": purpose}).scalar_one_or_none()
    if uid is None:
        raise AppError(*INVALID_TOKEN)
    return uid


def _token_sent_recently(db: Session, user_id, purpose: str) -> bool:
    return db.execute(text("""SELECT EXISTS (SELECT 1 FROM dcab.auth_tokens
                                             WHERE user_id = :u AND purpose = :p
                                               AND created_at > now() - make_interval(mins => :m))"""),
                      {"u": user_id, "p": purpose, "m": RESEND_MINUTES}).scalar_one()


def _queue_verify_email(db: Session, user_id, email: str, name: str) -> None:
    token = _create_token(db, user_id, "verify_email", timedelta(hours=VERIFY_HOURS))
    queue_email(db, user_id=user_id, to=email, template="auth.verify_email",
                subject="Confirm your DCAB account",
                body=(f"Hello {name},\n\nPlease confirm your email address to finish creating your DCAB "
                      f"account:\n{{link}}\n\nThis link works once, for {VERIFY_HOURS} hours. If you did not "
                      "create an account, you can ignore this email."),
                link=f"{_site_url()}/verify-email?token={token}", mandatory=True)


# --- register / verify ------------------------------------------------------------------------------------------

def register(db: Session, *, email: str, full_name: str, password: str, phone: str | None, ip) -> bool:
    """Returns True when an email was queued. The caller answers the same way in every case."""
    check_password_rules(password, email)
    password_hash = hash_password(password)  # always, so known and unknown emails take the same time
    if phone and db.execute(text("SELECT 1 FROM dcab.users WHERE phone = :p"), {"p": phone}).first():
        raise AppError("phone_taken", "This mobile number is already used by another account.", 409)
    existing = db.execute(text("SELECT id, status, full_name FROM dcab.users WHERE lower(email) = lower(:e)"),
                          {"e": email}).mappings().first()
    if existing is None:
        uid = db.execute(text("""INSERT INTO dcab.users (email, phone, full_name, password_hash)
                                 VALUES (:e, :p, :n, :h) RETURNING id"""),
                         {"e": email, "p": phone, "n": full_name, "h": password_hash}).scalar_one()
        _queue_verify_email(db, uid, email, full_name)
        write_audit(db, "user.registered", "Account registered", uid, "member", ip)
        db.commit()
        return True
    if existing["status"] == "pending_verification" and not _token_sent_recently(db, existing["id"], "verify_email"):
        _queue_verify_email(db, existing["id"], email, existing["full_name"])
        write_audit(db, "user.verification_resent", "Confirmation email sent again", existing["id"], "member", ip)
        db.commit()
        return True
    return False


def verify_email(db: Session, *, token: str, ip) -> None:
    uid = _use_token(db, token, "verify_email")
    role = db.execute(text("""UPDATE dcab.users
                              SET email_verified_at = COALESCE(email_verified_at, now()),
                                  status = CASE WHEN status = 'pending_verification' THEN 'active' ELSE status END
                              WHERE id = :id RETURNING role"""), {"id": uid}).scalar_one()
    write_audit(db, "user.email_verified", "Email address confirmed", uid, role, ip)
    db.commit()


# --- login / logout ---------------------------------------------------------------------------------------------

def _raise_if_locked(u) -> None:
    if u["locked_until"] and u["locked_until"] > now():
        minutes = max(1, -(-int((u["locked_until"] - now()).total_seconds()) // 60))
        raise AppError("account_locked", f"Too many wrong passwords. Try again in {minutes} minutes.", 423,
                       {"minutes_left": minutes})


def _count_wrong_password(db: Session, u, ip) -> None:
    """u was read FOR UPDATE, so failed_login_count is the row's current value."""
    fails = u["failed_login_count"] + 1
    if fails >= MAX_FAILED_LOGINS:
        db.execute(text("""UPDATE dcab.users SET failed_login_count = 0,
                           locked_until = now() + make_interval(mins => :m) WHERE id = :id"""),
                   {"m": LOCK_MINUTES, "id": u["id"]})
        write_audit(db, "user.locked", f"Locked for {LOCK_MINUTES} minutes after {MAX_FAILED_LOGINS} wrong passwords",
                    u["id"], u["role"], ip)
    else:
        db.execute(text("UPDATE dcab.users SET failed_login_count = :f WHERE id = :id"), {"f": fails, "id": u["id"]})
        write_audit(db, "user.login_failed", "Wrong password", u["id"], u["role"], ip)
    db.commit()


def _make_first_super_admin(db: Session, u, ip):
    """While no super admin exists, the first account to sign in with its correct password becomes the
    super admin (active, email confirmed). The table lock makes two first sign-ins at once give one."""
    if db.execute(text("SELECT 1 FROM dcab.users WHERE role = 'super_admin' LIMIT 1")).first():
        return u
    if u["status"] not in ("pending_verification", "active"):
        return u
    db.execute(text("LOCK TABLE dcab.users IN SHARE ROW EXCLUSIVE MODE"))
    if db.execute(text("SELECT 1 FROM dcab.users WHERE role = 'super_admin' LIMIT 1")).first():
        return u
    db.execute(text("""UPDATE dcab.users SET role = 'super_admin', status = 'active',
                       email_verified_at = COALESCE(email_verified_at, now()) WHERE id = :id"""), {"id": u["id"]})
    write_audit(db, "user.super_admin_created", "First sign-in made this account the first super admin",
                u["id"], "super_admin", ip, details={"from_role": u["role"], "from_status": u["status"]},
                entity_id=u["id"])
    return {**u, "role": "super_admin", "status": "active", "email_verified_at": u["email_verified_at"] or now()}


def setup_needed(db: Session) -> bool:
    return db.execute(text("SELECT 1 FROM dcab.users WHERE role = 'super_admin' LIMIT 1")).first() is None


def setup_first_super_admin(db: Session, *, email: str, password: str, ip) -> None:
    """Staff page, while no super admin exists: create the super admin from a user name (email) and a
    password, or make an existing account with this password the super admin. The table lock makes two
    setups at once give one super admin; the second answers setup_done."""
    check_password_rules(password, email)
    db.execute(text("LOCK TABLE dcab.users IN SHARE ROW EXCLUSIVE MODE"))
    if not setup_needed(db):
        raise AppError("setup_done", "The website is already set up. Sign in with your user name and password.", 409)
    u = db.execute(text("SELECT id, role, status, password_hash FROM dcab.users WHERE lower(email) = lower(:e)"),
                   {"e": email}).mappings().first()
    if u is None:
        uid = db.execute(text("""INSERT INTO dcab.users (email, full_name, password_hash, role, status, email_verified_at)
                                 VALUES (:e, 'Super admin', :h, 'super_admin', 'active', now()) RETURNING id"""),
                         {"e": email, "h": hash_password(password)}).scalar_one()
        details = {"from_role": None, "from_status": None}
    else:
        if not password_ok(u["password_hash"], password):
            raise AppError("invalid_credentials", "This user name already has an account with another password.", 401)
        if u["status"] not in ("pending_verification", "active"):
            raise AppError("account_disabled", "This account is not active. Please contact DCAB.", 403)
        uid = u["id"]
        db.execute(text("""UPDATE dcab.users SET role = 'super_admin', status = 'active',
                           email_verified_at = COALESCE(email_verified_at, now()) WHERE id = :id"""), {"id": uid})
        details = {"from_role": u["role"], "from_status": u["status"]}
    write_audit(db, "user.super_admin_created", "First super admin set up on the staff page", uid, "super_admin", ip,
                details=details, entity_id=uid)
    db.commit()


def login(db: Session, *, email: str, password: str, ip, user_agent: str | None):
    """Returns (user row, session token). Raises the spec's errors."""
    bad = AppError("invalid_credentials", "Email or password is incorrect.", 401)
    if len(password) > 128:
        raise AppError("weak_password", "Use at most 128 characters.", 422)
    u = db.execute(text(f"SELECT {_USER_COLS} FROM dcab.users WHERE lower(email) = lower(:e) FOR UPDATE"),
                   {"e": email}).mappings().first()
    if u is None:
        password_ok(_DUMMY_HASH, password)
        raise bad
    _raise_if_locked(u)
    if not password_ok(u["password_hash"], password):
        _count_wrong_password(db, u, ip)
        raise bad
    u = _make_first_super_admin(db, u, ip)
    if u["status"] == "pending_verification":
        raise AppError("email_not_verified", "Please confirm your email address first.", 403)
    if u["status"] != "active":
        raise AppError("account_disabled", "This account is not active. Please contact DCAB.", 403)
    if needs_rehash(u["password_hash"]):
        db.execute(text("UPDATE dcab.users SET password_hash = :h WHERE id = :id"),
                   {"h": hash_password(password), "id": u["id"]})
    token = new_token()
    db.execute(text("""INSERT INTO dcab.user_sessions (user_id, token_hash, expires_at, last_seen_at, ip, user_agent)
                       VALUES (:uid, :h, now() + make_interval(days => :d), now(), CAST(:ip AS inet), :ua)"""),
               {"uid": u["id"], "h": token_hash(token), "d": SESSION_DAYS, "ip": ip,
                "ua": (user_agent or "")[:500] or None})
    db.execute(text("""UPDATE dcab.users SET failed_login_count = 0, locked_until = NULL, last_login_at = now()
                       WHERE id = :id"""), {"id": u["id"]})
    write_audit(db, "user.login", "Signed in", u["id"], u["role"], ip)
    db.commit()
    return u, token


def logout(db: Session, *, user, ip) -> None:
    db.execute(text("UPDATE dcab.user_sessions SET revoked_at = now() WHERE id = :id AND revoked_at IS NULL"),
               {"id": user.session_id})
    write_audit(db, "user.logout", "Signed out", user.id, user.role, ip)
    db.commit()


# --- passwords --------------------------------------------------------------------------------------------------

def forgot_password(db: Session, *, email: str, ip) -> bool:
    u = db.execute(text("""SELECT id, email, full_name, role FROM dcab.users
                           WHERE lower(email) = lower(:e) AND status = 'active'"""), {"e": email}).mappings().first()
    if u is None or _token_sent_recently(db, u["id"], "reset_password"):
        return False
    token = _create_token(db, u["id"], "reset_password", timedelta(minutes=RESET_MINUTES))
    queue_email(db, user_id=u["id"], to=u["email"], template="auth.reset_password",
                subject="Reset your DCAB password",
                body=(f"Hello {u['full_name']},\n\nUse this link to choose a new password:\n{{link}}\n\n"
                      f"This link works once, for {RESET_MINUTES} minutes. If you did not ask for this, you can "
                      "ignore this email; your password stays the same."),
                link=f"{_site_url()}/reset-password?token={token}", mandatory=True)
    write_audit(db, "user.password_reset_requested", "Password reset requested", u["id"], u["role"], ip)
    db.commit()
    return True


def reset_password(db: Session, *, token: str, new_password: str, ip) -> None:
    if not looks_like_token(token):
        raise AppError(*INVALID_TOKEN)
    check_password_length(new_password)
    email = db.execute(text("""SELECT u.email FROM dcab.auth_tokens t JOIN dcab.users u ON u.id = t.user_id
                               WHERE t.token_hash = :h"""), {"h": token_hash(token)}).scalar_one_or_none()
    check_password_rules(new_password, email)
    uid = _use_token(db, token, "reset_password")
    # BE-03: an invited staff member sets the first password through this route, which also
    # confirms the email address the invite was sent to.
    role = db.execute(text("""UPDATE dcab.users SET password_hash = :h, password_changed_at = now(),
                              failed_login_count = 0, locked_until = NULL,
                              email_verified_at = CASE WHEN status = 'pending_verification'
                                                       THEN COALESCE(email_verified_at, now())
                                                       ELSE email_verified_at END,
                              status = CASE WHEN status = 'pending_verification' THEN 'active'
                                            ELSE status END
                              WHERE id = :id RETURNING role"""),
                      {"h": hash_password(new_password), "id": uid}).scalar_one()
    db.execute(text("UPDATE dcab.user_sessions SET revoked_at = now() WHERE user_id = :id AND revoked_at IS NULL"),
               {"id": uid})
    write_audit(db, "user.password_reset", "Password reset with an emailed link; signed out everywhere",
                uid, role, ip)
    db.commit()


def change_password(db: Session, *, user, current_password: str, new_password: str, ip) -> None:
    if len(current_password) > 128:
        raise AppError("wrong_password", "Your current password is not correct.", 400)
    u = db.execute(text(f"SELECT {_USER_COLS} FROM dcab.users WHERE id = :id FOR UPDATE"),
                   {"id": user.id}).mappings().one()
    _raise_if_locked(u)
    if not password_ok(u["password_hash"], current_password):
        _count_wrong_password(db, u, ip)
        raise AppError("wrong_password", "Your current password is not correct.", 400)
    check_password_rules(new_password, user.email)
    db.execute(text("UPDATE dcab.users SET password_hash = :h, password_changed_at = now() WHERE id = :id"),
               {"h": hash_password(new_password), "id": user.id})
    db.execute(text("""UPDATE dcab.user_sessions SET revoked_at = now()
                       WHERE user_id = :id AND revoked_at IS NULL AND id <> :sid"""),
               {"id": user.id, "sid": user.session_id})
    write_audit(db, "user.password_changed", "Password changed; other sessions signed out", user.id, user.role, ip)
    db.commit()
