"""Times are stored in UTC; dates shown to people use Asia/Dhaka (UTC+6, no daylight saving)."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

DHAKA = ZoneInfo("Asia/Dhaka")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def to_dhaka(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("naive datetime: store and pass times with a timezone")
    return value.astimezone(DHAKA)


def dhaka_year(value: datetime | None = None) -> int:
    return to_dhaka(value or now_utc()).year
