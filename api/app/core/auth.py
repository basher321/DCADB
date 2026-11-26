"""Signed-in user, roles, session cookie and origin check (specs/backend/02_auth.md).

current_user reads the dcab_session cookie, hashes it and finds a live session of an active
user. require_user / require_roles(...) protect routes; super_admin always passes a role check.
"""
import os
import re
from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet
from fastapi import Cookie, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..db import get_db
from .errors import AppError
from .security import looks_like_token, token_hash

# --- settings (names only are ever printed, never values) ---------------------------------------------------


def _flag(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    return default if value is None or value == "" else value.strip().lower() in ("1", "true", "yes", "on")


SESSION_DAYS = int(os.environ.get("SESSION_DAYS") or "7")
COOKIE_SECURE = _flag("COOKIE_SECURE", True)
COOKIE_DOMAIN = os.environ.get("SESSION_COOKIE_DOMAIN") or None  # host: .dcaban.org (API and site share it)
PUBLIC_BASE_URL = (os.environ.get("PUBLIC_BASE_URL") or "").rstrip("/")
CORS_ORIGINS = [o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()]
COOKIE = "dcab_session"


def check_settings() -> None:
    """Called at start-up when a real database is configured: required settings must exist."""
    missing = [n for n in ("OUTBOX_LINK_KEY", "PUBLIC_BASE_URL") if not os.environ.get(n)]
    if missing:
        raise RuntimeError(f"missing required setting: {', '.join(missing)}")
    try:
        Fernet(os.environ["OUTBOX_LINK_KEY"].encode())
    except Exception:
        raise RuntimeError("setting OUTBOX_LINK_KEY is not a valid Fernet key") from None
    if not PUBLIC_BASE_URL.startswith(("https://", "http://")):
        raise RuntimeError("setting PUBLIC_BASE_URL must start with https://")
    if SESSION_DAYS < 1:
        raise RuntimeError("setting SESSION_DAYS must be at least 1")


if os.environ.get("PG_DB"):
    check_settings()


def now() -> datetime:
    return datetime.now(timezone.utc)


def client_ip(request: Request) -> str | None:
    ip = request.client.host if request.client else None
    return ip if ip and re.fullmatch(r"[0-9a-fA-F:.]{2,45}", ip) else None


ORIGIN_EXEMPT_PATHS = frozenset(f"/v1/payments/sslcommerz/{k}" for k in ("ipn", "success", "fail", "cancel"))


def origin_exempt(path: str) -> bool:
    """BE-06: exactly the four SSLCommerz callbacks (posted by the gateway or the payer's browser)."""
    return path in ORIGIN_EXEMPT_PATHS


def api_base(request: Request) -> str:
    """Absolute base for links to this API's files (photos, covers). API_PUBLIC_URL when set (behind
    the host's proxy request.base_url may say http or an internal name), else the request's own."""
    return (os.environ.get("API_PUBLIC_URL") or str(request.base_url)).rstrip("/")


def origin_allowed(origin: str) -> bool:
    return origin in CORS_ORIGINS or (bool(PUBLIC_BASE_URL) and origin == PUBLIC_BASE_URL)


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, secure=COOKIE_SECURE,
                        samesite="lax", domain=COOKIE_DOMAIN, path="/")


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE, domain=COOKIE_DOMAIN, path="/", httponly=True, secure=COOKIE_SECURE,
                           samesite="lax")


# --- signed-in user -----------------------------------------------------------------------------------------

class CurrentUser(BaseModel):
    id: str
    email: str
    full_name: str
    phone: str | None
    role: str
    status: str
    email_verified_at: datetime | None
    session_id: str


def optional_user(db: Session = Depends(get_db), dcab_session: str | None = Cookie(None)) -> CurrentUser | None:
    if not looks_like_token(dcab_session):
        return None
    row = db.execute(text("""SELECT s.id AS session_id, s.last_seen_at, u.id, u.email, u.full_name, u.phone,
                                    u.role, u.status, u.email_verified_at
                             FROM dcab.user_sessions s JOIN dcab.users u ON u.id = s.user_id
                             WHERE s.token_hash = :h AND s.revoked_at IS NULL AND s.expires_at > now()"""),
                     {"h": token_hash(dcab_session)}).mappings().first()
    if row is None or row["status"] != "active":
        return None
    if row["last_seen_at"] is None or row["last_seen_at"] < now() - timedelta(minutes=5):
        db.execute(text("UPDATE dcab.user_sessions SET last_seen_at = now() WHERE id = :id"),
                   {"id": row["session_id"]})
        db.commit()
    data = {k: v for k, v in row.items() if k != "last_seen_at"}
    data["id"], data["session_id"] = str(data["id"]), str(data["session_id"])
    return CurrentUser(**data)


def require_user(user: CurrentUser | None = Depends(optional_user)) -> CurrentUser:
    if user is None:
        raise AppError("not_signed_in", "Please sign in.", 401)
    return user


current_user = require_user  # name later steps use


def require_roles(*roles: str):
    """The signed-in user must have one of these roles; super_admin always passes.
    require_roles() with no roles means super_admin only."""
    def check(user: CurrentUser = Depends(require_user)) -> CurrentUser:
        if user.role != "super_admin" and user.role not in roles:
            raise AppError("forbidden", "You do not have access to this.", 403)
        return user
    return check
