"""BE-03 admin settings (specs/api/03_settings_mail.md).

- Integration settings (mail account, SSLCommerz store, manual payment numbers): super_admin
  only; stored encrypted (Fernet, key APP_ENCRYPTION_KEY in the server environment); secret
  values are never returned; every change is audited by key name only.
- Website settings (site_settings: home page blocks, contact, social): admin or content_editor.
"""
import json
import os
import re
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from .core.auth import CurrentUser, client_ip, require_roles
from .db import get_db
from .services.audit import write_audit as audit

router = APIRouter(prefix="/v1/admin", tags=["admin settings"])

# key -> (label, group, secret, validator pattern or None, max length)
SETTINGS: dict[str, tuple[str, str, bool, str | None, int]] = {
    "mail.smtp_host": ("SMTP server", "mail", False, r"[A-Za-z0-9.-]{3,253}", 253),
    "mail.smtp_port": ("SMTP port", "mail", False, r"[0-9]{1,5}", 5),
    "mail.smtp_security": ("Connection security (ssl, starttls or none)", "mail", False, r"ssl|starttls|none", 8),
    "mail.smtp_username": ("SMTP username", "mail", False, None, 254),
    "mail.smtp_password": ("SMTP password", "mail", True, None, 500),
    "mail.from_address": ("Send emails from (address)", "mail", False, r"[^@\s]+@[^@\s]+\.[^@\s]+", 254),
    "mail.from_name": ("Send emails from (name)", "mail", False, None, 120),
    "sslcommerz.mode": ("SSLCommerz mode (sandbox or live)", "sslcommerz", False, r"sandbox|live", 7),
    "sslcommerz.store_id": ("SSLCommerz store ID", "sslcommerz", False, r"[A-Za-z0-9_-]{2,100}", 100),
    "sslcommerz.store_password": ("SSLCommerz store password", "sslcommerz", True, None, 500),
    "payments.bkash_number": ("bKash number for manual payments", "payments", False, r"\+8801[3-9][0-9]{8}", 14),
    "payments.nagad_number": ("Nagad number for manual payments", "payments", False, r"\+8801[3-9][0-9]{8}", 14),
    "payments.rocket_number": ("Rocket number for manual payments", "payments", False, r"\+8801[3-9][0-9]{8,9}", 15),
    "payments.bank_details": ("Bank account details for manual payments", "payments", False, None, 1000),
}


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    key = os.environ.get("APP_ENCRYPTION_KEY")
    if not key:
        raise HTTPException(503, "settings storage is not configured on the server")
    return Fernet(key.encode())


def get_setting(db: Session, key: str) -> str | None:
    """Plain value of an integration setting for server-side use (None when not set)."""
    enc = db.execute(text("SELECT value_encrypted FROM dcab.integration_settings WHERE key = :k"),
                     {"k": key}).scalar_one_or_none()
    if enc is None:
        return None
    try:
        value = _fernet().decrypt(enc.encode()).decode()
    except InvalidToken:
        return None
    return value or None


def get_settings(db: Session, prefix: str) -> dict[str, str | None]:
    return {k: get_setting(db, k) for k in SETTINGS if k.startswith(prefix)}


class SettingIn(BaseModel):
    value: str | None = Field(None, max_length=1000)


@router.get("/settings")
def list_settings(user: CurrentUser = Depends(require_roles()), db: Session = Depends(get_db)):
    stored = {r["key"]: r for r in db.execute(text(
        """SELECT s.key, s.value_encrypted, s.updated_at, u.full_name AS updated_by
           FROM dcab.integration_settings s LEFT JOIN dcab.users u ON u.id = s.updated_by""")).mappings()}
    out = []
    for key, (label, group, secret, _, _) in SETTINGS.items():
        row = stored.get(key)
        value = None
        if row is not None:
            try:
                value = _fernet().decrypt(row["value_encrypted"].encode()).decode() or None
            except InvalidToken:
                value = None
        out.append({"key": key, "label": label, "group": group, "secret": secret, "is_set": value is not None,
                    "value": None if secret else value,
                    "updated_at": row["updated_at"] if row else None, "updated_by": row["updated_by"] if row else None})
    return out


@router.put("/settings/{key}")
def put_setting(body: SettingIn, request: Request, key: str = Path(max_length=60),
                user: CurrentUser = Depends(require_roles()), db: Session = Depends(get_db)):
    if key not in SETTINGS:
        raise HTTPException(404, "unknown setting")
    label, _, secret, pattern, max_len = SETTINGS[key]
    value = (body.value or "").strip()
    if key.endswith("_number") and value:
        digits = re.sub(r"[\s-]", "", value)
        value = "+88" + digits if digits.startswith("01") else digits
    if value:
        if len(value) > max_len or (pattern and not re.fullmatch(pattern, value)):
            raise HTTPException(422, f"{label}: this value is not valid")
        if key == "mail.smtp_port" and not 1 <= int(value) <= 65535:
            raise HTTPException(422, f"{label}: this value is not valid")
    enc = _fernet().encrypt(value.encode()).decode()
    db.execute(text("""INSERT INTO dcab.integration_settings (key, value_encrypted, is_secret, updated_by)
                       VALUES (:k, :v, :s, :u)
                       ON CONFLICT (key) DO UPDATE SET value_encrypted = EXCLUDED.value_encrypted,
                                                       updated_by = EXCLUDED.updated_by"""),
               {"k": key, "v": enc, "s": secret, "u": user.id})
    audit(db, "settings.updated", f"Setting {key} {'cleared' if not value else 'changed'}", user.id, user.role,
          client_ip(request), json.dumps({"key": key}))
    db.commit()
    return {"key": key, "is_set": bool(value), "value": None if secret else (value or None)}


@router.post("/settings/mail/test")
def send_test_email(request: Request, user: CurrentUser = Depends(require_roles()), db: Session = Depends(get_db)):
    """Send a test email to the signed-in admin with the saved mail settings, right now."""
    from .mailer import MailNotConfigured, send_now
    try:
        send_now(db, user.email, "DCAB test email",
                 "This is a test email from the DCAB website settings page. Mail sending works.")
    except MailNotConfigured as e:
        raise HTTPException(409, str(e))
    except Exception as e:  # report the mail server's answer to the admin
        raise HTTPException(502, f"the mail server refused: {str(e)[:300]}")
    audit(db, "settings.mail_tested", "Test email sent", user.id, user.role, client_ip(request))
    db.commit()
    return {"ok": True, "sent_to": user.email}


# --- website settings (site_settings) ------------------------------------------------------------------

class SiteSettingIn(BaseModel):
    value: dict | list | str | int | float | bool | None
    is_public: bool = True


@router.get("/site-settings")
def list_site_settings(user: CurrentUser = Depends(require_roles("admin", "content_editor")),
                       db: Session = Depends(get_db)):
    return [dict(r) for r in db.execute(text(
        "SELECT key, value, description, is_public, updated_at FROM dcab.site_settings ORDER BY key")).mappings()]


@router.put("/site-settings/{key}")
def put_site_setting(body: SiteSettingIn, request: Request,
                     key: str = Path(pattern=r"^[a-z][a-z0-9_.]{1,60}$"),
                     user: CurrentUser = Depends(require_roles("admin", "content_editor")),
                     db: Session = Depends(get_db)):
    raw = json.dumps(body.value)
    if len(raw) > 50000:
        raise HTTPException(422, "value is too large")
    db.execute(text("""INSERT INTO dcab.site_settings (key, value, is_public, updated_by)
                       VALUES (:k, CAST(:v AS jsonb), :p, :u)
                       ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, is_public = EXCLUDED.is_public,
                                                       updated_by = EXCLUDED.updated_by"""),
               {"k": key, "v": raw, "p": body.is_public, "u": user.id})
    audit(db, "site_settings.updated", f"Website setting {key} changed", user.id, user.role, client_ip(request),
          json.dumps({"key": key}))
    db.commit()
    return {"key": key, "value": body.value, "is_public": body.is_public}
