"""Security building blocks (specs/backend/02_auth.md): argon2id passwords, password rules,
one-time tokens (only their sha256 is stored) and encryption of links put in queued emails."""
import hashlib
import os
import re
import secrets
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet

from .errors import AppError

hasher = PasswordHasher()  # argon2id with the library defaults; hashes start with $argon2id$
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{20,100}")
MIN_PASSWORD, MAX_PASSWORD = 10, 128


def hash_password(password: str) -> str:
    return hasher.hash(password)


def password_ok(stored_hash: str, password: str) -> bool:
    try:
        return hasher.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(stored_hash: str) -> bool:
    try:
        return hasher.check_needs_rehash(stored_hash)
    except InvalidHashError:
        return False


def check_password_length(password: str) -> None:
    """Length only; safe to call before anything else (no hashing)."""
    if not isinstance(password, str) or len(password) < MIN_PASSWORD:
        raise AppError("weak_password", f"Use at least {MIN_PASSWORD} characters.", 422)
    if len(password) > MAX_PASSWORD:
        raise AppError("weak_password", f"Use at most {MAX_PASSWORD} characters.", 422)


def check_password_rules(password: str, email: str | None = None) -> None:
    """10..128 characters, not the email, not one character repeated."""
    check_password_length(password)
    if email and password.strip().lower() == email.strip().lower():
        raise AppError("weak_password", "Your password cannot be your email address.", 422)
    if len(set(password)) == 1:
        raise AppError("weak_password", "Your password cannot be one character repeated.", 422)


def normalise_email(value: str) -> str:
    value = (value or "").strip()
    if len(value) > 254 or not EMAIL_RE.fullmatch(value):
        raise ValueError("enter a valid email address")
    return value


def normalise_phone(value: str | None) -> str | None:
    """01XXXXXXXXX or +8801XXXXXXXXX -> +8801XXXXXXXXX; empty -> None."""
    if value is None or not value.strip():
        return None
    digits = re.sub(r"[\s-]", "", value)
    if re.fullmatch(r"01[3-9][0-9]{8}", digits):
        digits = "+88" + digits
    if not re.fullmatch(r"\+8801[3-9][0-9]{8}", digits):
        raise ValueError("enter a Bangladesh mobile number such as 01712345678")
    return digits


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def looks_like_token(token: str | None) -> bool:
    return bool(token) and TOKEN_RE.fullmatch(token) is not None


@lru_cache(maxsize=1)
def _link_fernet() -> Fernet:
    key = os.environ.get("OUTBOX_LINK_KEY")
    if not key:
        raise AppError("not_configured", "The server is missing a required setting.", 503)
    return Fernet(key.encode())


def encrypt_link(link: str) -> str:
    return _link_fernet().encrypt(link.encode()).decode()


def decrypt_link(link_enc: str) -> str:
    return _link_fernet().decrypt(link_enc.encode()).decode()
