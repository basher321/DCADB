"""BE-02 accounts: registration, email verification, login sessions, password reset
(specs/api/02_auth.md).

Sessions: a random 32-byte token in an HttpOnly, Secure, SameSite=Lax cookie; only its
sha256 is stored (dcab.user_sessions). One-time links (verify email, reset password) work
the same way with dcab.auth_tokens. Passwords are argon2id. Emails are queued in
dcab.outbound_messages and sent by the mail sender (later step).
"""
import hashlib
import os
import re
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from .db import get_db


def send_queued_background():
    from .mailer import send_queued_background as run
    run()

router = APIRouter(prefix="/v1/auth", tags=["auth"])

COOKIE = "dcab_session"
COOKIE_DOMAIN = os.environ.get("SESSION_COOKIE_DOMAIN") or None
COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "1") == "1"
SESSION_DAYS = int(os.environ.get("SESSION_DAYS", "7"))
SITE_URL = os.environ.get("SITE_URL", "https://dcaban.org").rstrip("/")
MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15
VERIFY_HOURS = 48
RESET_MINUTES = 60

hasher = PasswordHasher()  # argon2id, t=3, m=64 MiB, p=4
# Spent on unknown emails too, so response time does not reveal whether an account exists.
_DUMMY_HASH = hasher.hash(secrets.token_urlsafe(32))


def now() -> datetime:
    return datetime.now(timezone.utc)


def sha256(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def normalise_phone(v: str | None) -> str | None:
    if not v or not v.strip():
        return None
    digits = re.sub(r"[\s-]", "", v)
    if re.fullmatch(r"01[3-9][0-9]{8}", digits):
        digits = "+88" + digits
    elif re.fullmatch(r"8801[3-9][0-9]{8}", digits):
        digits = "+" + digits
    if not re.fullmatch(r"\+8801[3-9][0-9]{8}", digits):
        raise ValueError("enter a Bangladesh mobile number such as 01712345678")
    return digits


def client_ip(request: Request) -> str | None:
    ip = request.client.host if request.client else None
    return ip if ip and re.fullmatch(r"[0-9a-fA-F:.]{2,45}", ip) else None


def audit(db: Session, action: str, summary: str, user_id=None, role=None, ip=None, details: str = "{}"):
    db.execute(text("""INSERT INTO dcab.audit_logs (actor_user_id, actor_role, action, entity_type, entity_id,
                                                     summary, details, ip)
                       VALUES (:uid, :role, :action, 'user', :uid, :summary, CAST(:details AS jsonb),
                               CAST(:ip AS inet))"""),
               {"uid": user_id, "role": role, "action": action, "summary": summary[:500], "details": details,
                "ip": ip})


def queue_email(db: Session, user_id, to: str, template: str, subject: str, body: str):
    db.execute(text("""INSERT INTO dcab.outbound_messages (channel, to_address, user_id, template, subject, body)
                       VALUES ('email', :to, :uid, :tpl, :subject, :body)"""),
               {"to": to, "uid": user_id, "tpl": template, "subject": subject, "body": body})


def new_token(db: Session, user_id, purpose: str, lifetime: timedelta) -> str:
    token = secrets.token_urlsafe(32)
    db.execute(text("""INSERT INTO dcab.auth_tokens (user_id, purpose, token_hash, expires_at)
                       VALUES (:uid, :purpose, :h, :exp)"""),
               {"uid": user_id, "purpose": purpose, "h": sha256(token), "exp": now() + lifetime})
    return token


def use_token(db: Session, token: str, purpose: str):
    """Mark a valid one-time token used and return its user id, or raise 400."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,100}", token or ""):
        raise HTTPException(400, "this link is invalid or has expired")
    uid = db.execute(text("""UPDATE dcab.auth_tokens SET used_at = now()
                             WHERE token_hash = :h AND purpose = :p AND used_at IS NULL AND expires_at > now()
                             RETURNING user_id"""), {"h": sha256(token), "p": purpose}).scalar_one_or_none()
    if uid is None:
        raise HTTPException(400, "this link is invalid or has expired")
    return uid


# --- current user -----------------------------------------------------------------------------------

class CurrentUser(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    status: str
    session_id: str


def current_user(request: Request, db: Session = Depends(get_db),
                 dcab_session: str | None = Cookie(None), authorization: str | None = Header(None)) -> CurrentUser:
    token = dcab_session
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not token or not re.fullmatch(r"[A-Za-z0-9_-]{20,100}", token):
        raise HTTPException(401, "please sign in")
    row = db.execute(text("""SELECT s.id AS session_id, s.last_seen_at, u.id, u.email, u.full_name, u.role, u.status
                             FROM dcab.user_sessions s JOIN dcab.users u ON u.id = s.user_id
                             WHERE s.token_hash = :h AND s.revoked_at IS NULL AND s.expires_at > now()"""),
                     {"h": sha256(token)}).mappings().first()
    if row is None or row["status"] != "active":
        raise HTTPException(401, "please sign in")
    if row["last_seen_at"] is None or row["last_seen_at"] < now() - timedelta(minutes=5):
        db.execute(text("UPDATE dcab.user_sessions SET last_seen_at = now() WHERE id = :id"), {"id": row["session_id"]})
        db.commit()
    return CurrentUser(id=str(row["id"]), email=row["email"], full_name=row["full_name"], role=row["role"],
                       status=row["status"], session_id=str(row["session_id"]))


def require_roles(*roles: str):
    """Dependency: the signed-in user must have one of these roles (super_admin always passes)."""
    def check(user: CurrentUser = Depends(current_user)) -> CurrentUser:
        if user.role != "super_admin" and user.role not in roles:
            raise HTTPException(403, "you do not have access to this")
        return user
    return check


# --- request bodies ---------------------------------------------------------------------------------

Password = Field(min_length=10, max_length=128)


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str | None = Field(None, max_length=20)
    password: str = Password

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        return normalise_phone(v)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenIn(BaseModel):
    token: str = Field(min_length=20, max_length=100)


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=20, max_length=100)
    password: str = Password


class ChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Password


# --- endpoints -----------------------------------------------------------------------------------------

@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Create an account and email a verification link. The reply is the same whether or not the
    email is already registered, so the form cannot be used to discover accounts."""
    email = str(body.email).strip()
    exists = db.execute(text("SELECT id FROM dcab.users WHERE lower(email) = lower(:e)"), {"e": email}).first()
    if exists is None:
        if body.phone and db.execute(text("SELECT 1 FROM dcab.users WHERE phone = :p"), {"p": body.phone}).first():
            raise HTTPException(409, "this mobile number is already used by another account")
        uid = db.execute(text("""INSERT INTO dcab.users (email, phone, full_name, password_hash)
                                 VALUES (:e, :p, :n, :h) RETURNING id"""),
                         {"e": email, "p": body.phone, "n": body.full_name.strip(),
                          "h": hasher.hash(body.password)}).scalar_one()
        token = new_token(db, uid, "verify_email", timedelta(hours=VERIFY_HOURS))
        queue_email(db, uid, email, "auth.verify_email", "Confirm your DCAB account",
                    f"Hello {body.full_name.strip()},\n\nPlease confirm your email address to finish creating your "
                    f"DCAB account:\n{SITE_URL}/verify-email?token={token}\n\nThis link works for {VERIFY_HOURS} hours."
                    "\nIf you did not create an account, you can ignore this email.")
        audit(db, "auth.register", "Account registered", uid, "member", client_ip(request))
        background.add_task(send_queued_background)
    db.commit()
    return {"ok": True, "message": "If this email can be used, we have sent a confirmation link to it."}


@router.post("/verify-email")
def verify_email(body: TokenIn, db: Session = Depends(get_db)):
    uid = use_token(db, body.token, "verify_email")
    db.execute(text("""UPDATE dcab.users SET status = 'active', email_verified_at = now()
                       WHERE id = :id AND status = 'pending_verification'"""), {"id": uid})
    db.commit()
    return {"ok": True}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    u = db.execute(text("""SELECT id, email, full_name, role, status, password_hash, failed_login_count, locked_until
                           FROM dcab.users WHERE lower(email) = lower(:e) FOR UPDATE"""),
                   {"e": str(body.email)}).mappings().first()
    if u is None:
        try:
            hasher.verify(_DUMMY_HASH, body.password)
        except VerificationError:
            pass
        raise HTTPException(401, "email or password is not correct")
    if u["locked_until"] and u["locked_until"] > now():
        raise HTTPException(423, "too many failed attempts; try again later or reset your password")
    try:
        hasher.verify(u["password_hash"], body.password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        fails = u["failed_login_count"] + 1
        locked = now() + timedelta(minutes=LOCK_MINUTES) if fails >= MAX_FAILED_LOGINS else None
        db.execute(text("""UPDATE dcab.users SET failed_login_count = :f, locked_until = :l WHERE id = :id"""),
                   {"f": 0 if locked else fails, "l": locked, "id": u["id"]})
        audit(db, "auth.login_failed", "Wrong password" + (" - account locked" if locked else ""),
              u["id"], u["role"], ip)
        db.commit()
        raise HTTPException(401, "email or password is not correct")
    if u["status"] == "pending_verification":
        raise HTTPException(403, "please confirm your email address first")
    if u["status"] != "active":
        raise HTTPException(403, "this account is not active; please contact DCAB")
    if hasher.check_needs_rehash(u["password_hash"]):
        db.execute(text("UPDATE dcab.users SET password_hash = :h WHERE id = :id"),
                   {"h": hasher.hash(body.password), "id": u["id"]})
    token = secrets.token_urlsafe(32)
    expires = now() + timedelta(days=SESSION_DAYS)
    db.execute(text("""INSERT INTO dcab.user_sessions (user_id, token_hash, expires_at, last_seen_at, ip, user_agent)
                       VALUES (:uid, :h, :exp, now(), CAST(:ip AS inet), :ua)"""),
               {"uid": u["id"], "h": sha256(token), "exp": expires, "ip": ip,
                "ua": (request.headers.get("user-agent") or "")[:500] or None})
    db.execute(text("""UPDATE dcab.users SET failed_login_count = 0, locked_until = NULL, last_login_at = now()
                       WHERE id = :id"""), {"id": u["id"]})
    audit(db, "auth.login", "Signed in", u["id"], u["role"], ip)
    db.commit()
    response.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, secure=COOKIE_SECURE,
                        samesite="lax", domain=COOKIE_DOMAIN, path="/")
    return {"ok": True, "user": {"id": str(u["id"]), "full_name": u["full_name"], "role": u["role"]}}


@router.post("/logout")
def logout(request: Request, response: Response, user: CurrentUser = Depends(current_user),
           db: Session = Depends(get_db)):
    db.execute(text("UPDATE dcab.user_sessions SET revoked_at = now() WHERE id = :id"), {"id": user.session_id})
    audit(db, "auth.logout", "Signed out", user.id, user.role, client_ip(request))
    db.commit()
    response.delete_cookie(COOKIE, domain=COOKIE_DOMAIN, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    member = db.execute(text("""SELECT m.member_no, m.status, m.valid_until, c.name AS category_name
                                FROM dcab.members m JOIN dcab.membership_categories c ON c.id = m.category_id
                                WHERE m.user_id = :uid"""), {"uid": user.id}).mappings().first()
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role,
            "member": dict(member) if member else None}


@router.post("/password/forgot", status_code=202)
def forgot_password(body: ForgotIn, request: Request, background: BackgroundTasks,
                    db: Session = Depends(get_db)):
    """Email a reset link to an active account. Same reply whether or not the account exists."""
    u = db.execute(text("SELECT id, email, full_name FROM dcab.users WHERE lower(email) = lower(:e) AND status = 'active'"),
                   {"e": str(body.email)}).mappings().first()
    if u is not None:
        recent = db.execute(text("""SELECT count(*) FROM dcab.auth_tokens WHERE user_id = :uid
                                    AND purpose = 'reset_password' AND created_at > now() - interval '1 hour'"""),
                            {"uid": u["id"]}).scalar_one()
        if recent < 3:
            token = new_token(db, u["id"], "reset_password", timedelta(minutes=RESET_MINUTES))
            queue_email(db, u["id"], u["email"], "auth.reset_password", "Reset your DCAB password",
                        f"Hello {u['full_name']},\n\nUse this link to choose a new password:\n"
                        f"{SITE_URL}/reset-password?token={token}\n\nThis link works for {RESET_MINUTES} minutes. "
                        "If you did not ask for this, you can ignore this email.")
            audit(db, "auth.password_reset_requested", "Password reset requested", u["id"], None, client_ip(request))
            background.add_task(send_queued_background)
        db.commit()
    return {"ok": True, "message": "If an account uses this email, we have sent a reset link to it."}


@router.post("/password/reset")
def reset_password(body: ResetIn, request: Request, db: Session = Depends(get_db)):
    uid = use_token(db, body.token, "reset_password")
    db.execute(text("""UPDATE dcab.users SET password_hash = :h, password_changed_at = now(),
                       failed_login_count = 0, locked_until = NULL WHERE id = :id"""),
               {"h": hasher.hash(body.password), "id": uid})
    db.execute(text("UPDATE dcab.user_sessions SET revoked_at = now() WHERE user_id = :id AND revoked_at IS NULL"),
               {"id": uid})
    audit(db, "auth.password_reset", "Password reset with emailed link; all sessions signed out", uid, None,
          client_ip(request))
    db.commit()
    return {"ok": True}


@router.post("/password/change")
def change_password(body: ChangeIn, request: Request, user: CurrentUser = Depends(current_user),
                    db: Session = Depends(get_db)):
    h = db.execute(text("SELECT password_hash FROM dcab.users WHERE id = :id"), {"id": user.id}).scalar_one()
    try:
        hasher.verify(h, body.current_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        raise HTTPException(400, "your current password is not correct")
    db.execute(text("UPDATE dcab.users SET password_hash = :h, password_changed_at = now() WHERE id = :id"),
               {"h": hasher.hash(body.new_password), "id": user.id})
    db.execute(text("""UPDATE dcab.user_sessions SET revoked_at = now()
                       WHERE user_id = :id AND revoked_at IS NULL AND id <> :sid"""),
               {"id": user.id, "sid": user.session_id})
    audit(db, "auth.password_changed", "Password changed; other sessions signed out", user.id, user.role,
          client_ip(request))
    db.commit()
    return {"ok": True}
