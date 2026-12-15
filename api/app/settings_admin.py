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
from fastapi import APIRouter, Depends, File, HTTPException, Path, Request, UploadFile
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
    # BE-12 (DB-14): the AI assistant (Claude) and the certificate signature
    "llm.enabled": ("Let the AI understand questions the keyword answers miss (true or false)", "llm", False,
                    r"true|false", 5),
    # BE-16: more providers with failover, tried in this order
    "llm.order": ("Order to try the AI providers (for example claude,openai,groq,gemini)", "llm", False,
                  r"(claude|openai|groq|gemini)(,(claude|openai|groq|gemini)){0,3}", 40),
    "llm.api_key": ("Anthropic (Claude) API key", "llm", True, r"sk-ant-[A-Za-z0-9_-]{10,400}", 420),
    "llm.model": ("Claude model (default claude-opus-5-5)", "llm", False, r"claude-[a-z0-9.-]{2,60}", 64),
    "llm.openai_api_key": ("OpenAI (GPT) API key", "llm", True, r"sk-[A-Za-z0-9_-]{10,400}", 420),
    "llm.openai_model": ("OpenAI model (default gpt-5-mini)", "llm", False, r"[A-Za-z0-9][A-Za-z0-9._:-]{1,80}", 80),
    "llm.groq_api_key": ("Groq API key", "llm", True, r"gsk_[A-Za-z0-9]{10,400}", 420),
    "llm.groq_model": ("Groq model (default llama-3.3-70b-versatile)", "llm", False,
                       r"[A-Za-z0-9][A-Za-z0-9._:/-]{1,80}", 80),
    "llm.gemini_api_key": ("Google Gemini API key", "llm", True, r"AIza[0-9A-Za-z_-]{20,100}", 120),
    "llm.gemini_model": ("Gemini model (default gemini-2.5-flash)", "llm", False, r"gemini-[a-z0-9.-]{1,60}", 70),
    "brand.signatory_name": ("Name printed under the signature on certificates", "brand", False, None, 120),
    "brand.signatory_title": ("Title printed under the signature", "brand", False, None, 120),
    "brand.signature_key": ("Signature image (upload it with the signature button)", "brand", False, None, 300),
    # BE-23: WhatsApp support numbers for members in the website chat, one "Label: number" per line
    "whatsapp.numbers": ("WhatsApp numbers, one per line as Label: number (for example Membership: 01712345678)",
                         "whatsapp", False, None, 600),
}
UPLOAD_ONLY = {"brand.signature_key"}  # set by the upload route, never typed in


WHATSAPP_LINE = re.compile(r"([^:\n]{1,40}):\s*(\+?(?:88)?01[3-9][0-9]{8})")


def whatsapp_lines(value: str) -> list[dict]:
    """BE-23: 1 to 6 lines "Label: number" -> [{"label", "number"}] with numbers as 8801XXXXXXXXX.
    Raises ValueError for anything else."""
    out = []
    for line in (value or "").splitlines():
        line = line.strip()
        if not line:
            continue
        m = WHATSAPP_LINE.fullmatch(re.sub(r"(?<=\d)[\s-]+(?=\d)", "", line))
        if not m or not m.group(1).strip():
            raise ValueError("write each line as Label: 01XXXXXXXXX")
        digits = m.group(2).lstrip("+")
        out.append({"label": m.group(1).strip(), "number": digits if digits.startswith("88") else "88" + digits})
    if not 1 <= len(out) <= 6:
        raise ValueError("enter 1 to 6 numbers")
    return out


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
    if key not in SETTINGS or key in UPLOAD_ONLY:
        raise HTTPException(404, "unknown setting")
    label, _, secret, pattern, max_len = SETTINGS[key]
    value = (body.value or "").strip()
    if key.endswith("_number") and value:
        digits = re.sub(r"[\s-]", "", value)
        value = "+88" + digits if digits.startswith("01") else digits
    if key == "whatsapp.numbers" and value:
        try:
            value = "\n".join(f"{w['label']}: {w['number']}" for w in whatsapp_lines(value))
        except ValueError as e:
            raise HTTPException(422, f"{label}: {e}") from None
    if value:
        if len(value) > max_len or (pattern and not re.fullmatch(pattern, value)):
            raise HTTPException(422, f"{label}: this value is not valid")
        if key == "mail.smtp_port" and not 1 <= int(value) <= 65535:
            raise HTTPException(422, f"{label}: this value is not valid")
    _store(db, key, value, secret, user.id)
    audit(db, "settings.updated", f"Setting {key} {'cleared' if not value else 'changed'}", user.id, user.role,
          client_ip(request), json.dumps({"key": key}))
    db.commit()
    return {"key": key, "is_set": bool(value), "value": None if secret else (value or None)}


def _store(db: Session, key: str, value: str, secret: bool, user_id) -> None:
    enc = _fernet().encrypt(value.encode()).decode()
    db.execute(text("""INSERT INTO dcab.integration_settings (key, value_encrypted, is_secret, updated_by)
                       VALUES (:k, :v, :s, :u)
                       ON CONFLICT (key) DO UPDATE SET value_encrypted = EXCLUDED.value_encrypted,
                                                       updated_by = EXCLUDED.updated_by"""),
               {"k": key, "v": enc, "s": secret, "u": user_id})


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


# Website settings (site_settings) moved to app/api/admin_settings.py (BE-09: shapes, history, admin only).


# --- BE-12: certificate signature (private file) and the Claude test ---------------------------------------------

@router.post("/settings/signature")
def upload_signature(request: Request, file: UploadFile = File(...), user: CurrentUser = Depends(require_roles()),
                     db: Session = Depends(get_db)):
    """A PNG or JPEG of the signature, stored privately (never public); printed on new certificates."""
    from .core import storage
    stored = storage.save_upload(file.file, "private/branding", max_bytes=2 * 1024 * 1024, images_only=True)
    _store(db, "brand.signature_key", stored.key, False, user.id)
    audit(db, "settings.updated", "Certificate signature image changed", user.id, user.role, client_ip(request),
          json.dumps({"key": "brand.signature_key"}))
    db.commit()
    return {"key": "brand.signature_key", "is_set": True, "width": stored.width, "height": stored.height}


@router.get("/settings/signature")
def get_signature(user: CurrentUser = Depends(require_roles()), db: Session = Depends(get_db)):
    from fastapi.responses import FileResponse

    from .core import storage
    key = get_setting(db, "brand.signature_key")
    path = storage.path_for(key) if key else None
    if path is None or not path.is_file():
        raise HTTPException(404, "no signature uploaded")
    media = "image/png" if key.endswith(".png") else "image/jpeg"
    return FileResponse(path, media_type=media, headers={"Cache-Control": "no-store"})


@router.post("/settings/llm/test")
def test_llm(request: Request, user: CurrentUser = Depends(require_roles()), db: Session = Depends(get_db)):
    """Ask every provider that has a key one short question, in failover order (works even while
    llm.enabled is false). BE-16: per-provider results; model and answer of the first that worked."""
    from .services import llm_service
    found = llm_service.providers(db, require_enabled=False)
    if not found:
        raise HTTPException(409, "enter at least one AI provider API key first")
    results, first = [], None
    for p in found:
        answer = llm_service.ask_provider(p, "DCAB is the Data Center Association of Bangladesh.",
                                          "In one sentence, what is DCAB?")
        results.append({"provider": p["name"], "label": llm_service.LABELS[p["name"]], "model": p["model"],
                        "ok": answer is not None, "answer": answer})
        if answer is not None and first is None:
            first = results[-1]
    audit(db, "settings.llm_tested", "AI providers test question sent", user.id, user.role, client_ip(request),
          json.dumps({"providers": [r["provider"] for r in results], "ok": [r["provider"] for r in results if r["ok"]]}))
    db.commit()
    if first is None:
        raise HTTPException(502, "No AI provider answered; check the API keys and model names: "
                                 + ", ".join(f"{r['label']} failed" for r in results))
    return {"ok": True, "model": first["model"], "answer": first["answer"], "results": results}
