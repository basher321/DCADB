"""Gateway settings (specs/backend/06_finance.md; owner decision D1, 2026-11-26).

The SSLCommerz store ID, store password and mode (sandbox or live) are entered by the super admin
on the admin Settings page and stored encrypted (DB-10); they are read here per use and never
logged or returned. Staging can never use the live gateway:
- SSLCOMMERZ_SANDBOX=false in the environment is refused at start-up unless DCAB_ENV is production;
- the Settings page mode "live" is used only when DCAB_ENV is production and SSLCOMMERZ_SANDBOX is
  not true; otherwise online payment answers 503 gateway_not_configured.
Missing store ID or password only disables online payment; the app still starts.
"""
import os
from dataclasses import dataclass, field


def _flag(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    return default if v is None or v == "" else v.strip().lower() in ("1", "true", "yes", "on")


def is_production() -> bool:
    return os.environ.get("DCAB_ENV") == "production"


def env_forces_sandbox() -> bool:
    return _flag("SSLCOMMERZ_SANDBOX", True)


def check_startup() -> None:
    if not env_forces_sandbox() and not is_production():
        raise RuntimeError("setting SSLCOMMERZ_SANDBOX=false is only allowed when DCAB_ENV is production")


@dataclass(frozen=True)
class GatewayConfig:
    store_id: str
    store_password: str = field(repr=False)  # never shown in a repr, log or error
    sandbox: bool

    @property
    def base_url(self) -> str:
        return "https://sandbox.sslcommerz.com" if self.sandbox else "https://securepay.sslcommerz.com"


class GatewayNotConfigured(Exception):
    pass


def gateway_config(db) -> GatewayConfig:
    from ..settings_admin import get_setting

    store_id = get_setting(db, "sslcommerz.store_id")
    password = get_setting(db, "sslcommerz.store_password")
    if not store_id or not password:
        raise GatewayNotConfigured("online payment is not set up")
    mode = (get_setting(db, "sslcommerz.mode") or "sandbox").lower()
    if mode == "live":
        if not is_production() or env_forces_sandbox():
            raise GatewayNotConfigured("live gateway mode is not allowed on this server")
        return GatewayConfig(store_id, password, sandbox=False)
    return GatewayConfig(store_id, password, sandbox=True)


# --- BE-09 mail and SMS switches (server environment; no secrets here) ---------------------------------------------
# The SMTP account itself is entered on the admin Settings page (DB-10, owner decision).

def mail_mode() -> str:
    return (os.environ.get("MAIL_MODE") or "off").strip().lower()


def mail_redirect_to() -> str | None:
    return (os.environ.get("MAIL_REDIRECT_TO") or "").strip() or None


def sms_mode() -> str:
    return (os.environ.get("SMS_MODE") or "off").strip().lower()


def sms_provider() -> str:
    return (os.environ.get("SMS_PROVIDER") or "none").strip().lower()


def check_messaging() -> None:
    if mail_mode() not in ("off", "redirect", "live"):
        raise RuntimeError("setting MAIL_MODE must be off, redirect or live")
    if sms_mode() not in ("off", "log", "live"):
        raise RuntimeError("setting SMS_MODE must be off, log or live")
    if mail_mode() == "live" and not is_production():
        raise RuntimeError("setting MAIL_MODE=live is only allowed when DCAB_ENV is production")
    if sms_mode() == "live" and not is_production():
        raise RuntimeError("setting SMS_MODE=live is only allowed when DCAB_ENV is production")
    if mail_mode() == "redirect" and not mail_redirect_to():
        raise RuntimeError("setting MAIL_MODE=redirect needs MAIL_REDIRECT_TO")
