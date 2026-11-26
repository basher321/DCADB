"""Numbers and codes (specs/backend/04_applications.md).

APP- and INV- numbers come from column defaults (dcab.next_number / next_doc_no, DB-03b/DB-05);
member numbers from dcab.next_member_no(year), whose counter row lock serialises approvals.
"""
import secrets
from datetime import date

from sqlalchemy import text

from .timeutil import now_utc, to_dhaka

CODE_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"


def dhaka_today() -> date:
    return to_dhaka(now_utc()).date()


def next_member_no(db, year: int) -> str:
    return db.execute(text("SELECT dcab.next_member_no(:y)"), {"y": year}).scalar_one()


def next_number(db, scope: str) -> int:
    return db.execute(text("SELECT dcab.next_number(:s)"), {"s": scope}).scalar_one()


def random_code(length: int) -> str:
    """Random code in A-Z2-7. ID cards use 22 characters (member_id_cards CHECK 22..64)."""
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(length))


def fee_display(poisha: int) -> str:
    from .money import format_taka
    return format_taka(poisha)
