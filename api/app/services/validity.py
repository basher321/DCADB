"""The 31 December rule (specs/backend/05_members.md contract 1). Pure functions on Dhaka dates."""
from datetime import date, timedelta


def period_end_for(start: date) -> date:
    """31 December of start's year, or of the next year when start is on or after 1 October."""
    return date(start.year + (1 if start.month >= 10 else 0), 12, 31)


def next_renewal_period(valid_until: date, today: date) -> tuple[date, date]:
    """Before or on expiry: the next calendar year after valid_until. After expiry: from today."""
    if valid_until >= today:
        start = valid_until + timedelta(days=1)
        return start, date(start.year, 12, 31)
    return today, period_end_for(today)
