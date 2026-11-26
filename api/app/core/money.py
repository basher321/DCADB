"""Money is integer poisha end to end (1 taka = 100 poisha). Never float."""


def format_taka(poisha: int) -> str:
    """200000 -> "৳2,000"; 250050 -> "৳2,500.50"; 5 -> "৳0.05"."""
    if isinstance(poisha, bool) or not isinstance(poisha, int):
        raise TypeError("money must be an integer number of poisha")
    if poisha < 0:
        raise ValueError("money amounts are zero or positive")
    taka, rest = divmod(poisha, 100)
    return f"৳{taka:,}" + (f".{rest:02d}" if rest else "")
