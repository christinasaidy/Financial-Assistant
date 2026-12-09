"""The "why so much" query, as her ruling of 2026-12-08 has it (why_counts.py): every purchase counted, ties at the cut
broken by date. Plain text functions with no other imports, so the mix can use them without loading the replay
machinery (why_counts imports ft10_chats, whose import swaps ft6_chats.test_copies)."""

import re

_WHY = re.compile(r"^(SELECT receipt_date, vendor, item_name, (?:brand, )?currency, line_total, line_total_usd)"
                  r"( FROM purchases\b.*?) ORDER BY line_total_usd DESC LIMIT 10$")  # fmt: skip


def counted(sql: str) -> str:
    """The "why so much" query with every purchase counted and ties broken by date; any other query as it is."""
    found = _WHY.match(sql.strip())
    if not found:
        return sql
    return (f"{found.group(1)}, COUNT(*) OVER () AS times{found.group(2)} "
            f"ORDER BY line_total_usd DESC, receipt_date DESC LIMIT 10")


def is_why(sql: str) -> bool:
    return bool(_WHY.match(sql.strip()))
