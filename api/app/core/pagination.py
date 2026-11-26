"""Page/limit and cursor helpers (specs/backend/03_staff_audit.md)."""
import base64
import json
from datetime import datetime
from uuid import UUID

from .errors import AppError


def offset(page: int, limit: int) -> int:
    return (page - 1) * limit


def like_contains(q: str) -> str:
    """ILIKE pattern that treats % and _ in q as plain text (use with ESCAPE '\\')."""
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def like_prefix(prefix: str) -> str:
    return prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def encode_cursor(occurred_at: datetime, row_id) -> str:
    raw = json.dumps({"t": occurred_at.isoformat(), "id": str(row_id)}, separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    bad = AppError("bad_cursor", "This page link is not valid. Start again from the first page.", 400)
    try:
        if len(cursor) > 200:
            raise ValueError
        data = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        if not isinstance(data, dict) or set(data) != {"t", "id"}:
            raise ValueError
        t = datetime.fromisoformat(data["t"])
        if t.tzinfo is None:
            raise ValueError
        return t, UUID(data["id"])
    except Exception:
        raise bad from None
