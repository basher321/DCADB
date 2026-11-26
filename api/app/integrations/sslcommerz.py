"""The only module that talks to SSLCommerz (specs/backend/06_finance.md contract 1), following
the v4 documentation at https://developer.sslcommerz.com/doc/v4/ (read 2026-11-26).

Money: poisha (int) -> "2000.00" with integer maths; answers parsed with Decimal; never float.
The store password is put only into the request body or query string and is never logged,
returned, stored or put in an error message; httpx request logging is switched off here.
"""
import hashlib
import logging
import os
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import httpx

from ..core.config import GatewayConfig

TIMEOUT = 15.0
SESSION_PATH = "/gwprocess/v4/api.php"
VALIDATION_PATH = "/validator/api/validationserverAPI.php"
QUERY_PATH = "/validator/api/merchantTransIDvalidationAPI.php"  # also the refund API (told apart by params)
CREDENTIAL_FIELDS = {"store_passwd", "store_password", "store_id"}

logging.getLogger("httpx").setLevel(logging.WARNING)  # httpx logs full URLs at INFO; never let it
logging.getLogger("httpcore").setLevel(logging.WARNING)

_transport: httpx.BaseTransport | None = None


class GatewayError(Exception):
    """A safe, plain message; never contains a credential."""


def set_transport(transport: httpx.BaseTransport | None) -> None:
    """Tests install an httpx.MockTransport here."""
    global _transport
    _transport = transport


def _client() -> httpx.Client:
    if _transport is None and os.environ.get("PYTEST_CURRENT_TEST"):
        raise GatewayError("network calls are not allowed in tests")
    return httpx.Client(timeout=TIMEOUT, transport=_transport, follow_redirects=False)


# --- money --------------------------------------------------------------------------------------------------------

def poisha_to_str(poisha: int) -> str:
    if isinstance(poisha, bool) or not isinstance(poisha, int):
        raise TypeError("money must be an integer number of poisha")
    if poisha < 0:
        raise ValueError("money cannot be negative")
    return f"{poisha // 100}.{poisha % 100:02d}"


def str_to_poisha(value) -> int:
    if isinstance(value, float):
        raise TypeError("float is never used for money")
    try:
        d = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError("not an amount") from None
    if not d.is_finite() or d < 0:
        raise ValueError("not an amount")
    poisha = (d * 100)
    if poisha != poisha.to_integral_value():
        raise ValueError("more than two decimal places")
    return int(poisha.quantize(Decimal(1), rounding=ROUND_HALF_UP))


# --- helpers --------------------------------------------------------------------------------------------------------

def strip_credentials(data: dict) -> dict:
    """Copy of a form/answer without credentials or anything named like a password or secret."""
    out = {}
    for k, v in (data or {}).items():
        lk = str(k).lower()
        if lk in CREDENTIAL_FIELDS or "pass" in lk or "secret" in lk:
            continue
        out[str(k)] = v if isinstance(v, (str, int, bool)) or v is None else str(v)
    return out


def _json(response: httpx.Response) -> dict:
    try:
        data = response.json()
    except ValueError:
        raise GatewayError(f"the gateway answered with HTTP {response.status_code} and no JSON") from None
    if not isinstance(data, dict):
        raise GatewayError("unexpected gateway answer")
    return data


def _get(cfg: GatewayConfig, path: str, params: dict) -> dict:
    try:
        with _client() as c:
            r = c.get(cfg.base_url + path, params={**params, "store_id": cfg.store_id,
                                                   "store_passwd": cfg.store_password})
    except httpx.HTTPError as e:
        raise GatewayError(f"the gateway could not be reached ({type(e).__name__})") from None
    return _json(r)


# --- API calls ------------------------------------------------------------------------------------------------------

def init_session(cfg: GatewayConfig, *, tran_id: str, amount_poisha: int, product_name: str, product_category: str,
                 customer: dict, urls: dict, value_a: str) -> str:
    """POST the v4 session API; returns GatewayPageURL or raises GatewayError."""
    city = customer.get("city") or "Dhaka"
    form = {
        "store_id": cfg.store_id, "store_passwd": cfg.store_password,
        "total_amount": poisha_to_str(amount_poisha), "currency": "BDT", "tran_id": tran_id,
        "success_url": urls["success"], "fail_url": urls["fail"], "cancel_url": urls["cancel"],
        "ipn_url": urls["ipn"],
        "cus_name": customer["name"][:50], "cus_email": customer["email"][:50],
        "cus_phone": (customer.get("phone") or "01700000000")[:20], "cus_add1": city[:50], "cus_city": city[:50],
        "cus_postcode": customer.get("postcode") or "1000", "cus_country": "Bangladesh",
        "shipping_method": "NO", "num_of_item": "1", "product_name": product_name[:255],
        "product_category": product_category, "product_profile": "general", "value_a": value_a,
    }
    try:
        with _client() as c:
            r = c.post(cfg.base_url + SESSION_PATH, data=form)
    except httpx.HTTPError as e:
        raise GatewayError(f"the gateway could not be reached ({type(e).__name__})") from None
    data = _json(r)
    if str(data.get("status", "")).upper() != "SUCCESS" or not data.get("GatewayPageURL"):
        reason = str(data.get("failedreason") or "the gateway refused the payment session")[:200]
        raise GatewayError(reason)
    return str(data["GatewayPageURL"])


def validate(cfg: GatewayConfig, val_id: str) -> dict:
    return _get(cfg, VALIDATION_PATH, {"val_id": val_id, "v": "1", "format": "json"})


def query_by_tran_id(cfg: GatewayConfig, tran_id: str) -> dict:
    return _get(cfg, QUERY_PATH, {"tran_id": tran_id, "format": "json"})


def refund(cfg: GatewayConfig, *, bank_tran_id: str, refund_trans_id: str, amount_poisha: int, remarks: str) -> dict:
    """Returns the answer when status is success or processing; else GatewayError."""
    data = _get(cfg, QUERY_PATH, {"bank_tran_id": bank_tran_id, "refund_trans_id": refund_trans_id,
                                  "refund_amount": poisha_to_str(amount_poisha), "refund_remarks": remarks[:255],
                                  "refe_id": refund_trans_id, "v": "1", "format": "json"})
    if str(data.get("APIConnect", "")).upper() != "DONE":
        raise GatewayError(f"refund API connection: {str(data.get('APIConnect') or 'no answer')[:60]}")
    if str(data.get("status", "")).lower() not in ("success", "processing"):
        raise GatewayError(str(data.get("errorReason") or "the gateway refused the refund")[:200])
    return strip_credentials(data)


def verify_sign(form: dict, store_password: str) -> bool:
    """SSLCommerz SDK method (the v4 docs do not describe it): the fields named in verify_key plus
    store_passwd = md5(store password), sorted by name, joined as k=v&..., md5 == verify_sign."""
    sign, key = form.get("verify_sign"), form.get("verify_key")
    if not sign or not key:
        return False
    names = [n for n in str(key).split(",") if n]
    data = {n: str(form.get(n, "")) for n in names}
    data["store_passwd"] = hashlib.md5(store_password.encode()).hexdigest()
    joined = "&".join(f"{k}={data[k]}" for k in sorted(data))  # SDK: trailing & trimmed
    return hashlib.md5(joined.encode()).hexdigest() == str(sign)


def map_method(card_type: str | None, card_brand: str | None = None) -> str:
    t = (card_type or "").lower()
    b = (card_brand or "").upper()
    if "bkash" in t:
        return "bkash"
    if "nagad" in t:
        return "nagad"
    if "rocket" in t or ("dbbl" in t and "mobile" in t):
        return "rocket"
    if b in ("VISA", "MASTER", "AMEX") or any(x in t for x in ("visa", "master", "amex", "nexus", "unionpay")):
        return "card"
    if b == "IB" or any(x in t for x in ("ibbl", "citytouch", "internet", "bank asia", "mtbl", "ab direct")):
        return "internet_banking"
    return "other"
