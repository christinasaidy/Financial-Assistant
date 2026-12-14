"""Her rule of 2026-12-13: asking for an item includes every listed item whose name contains it as a whole word.

"chicken" -> chicken and whole chicken, "tea" -> tea and iced tea, "jeans" -> jeans and bell jeans. She ticked all
eleven pairs found in the training users' lists (chicken, meat, juice, biscuits, oil, milk, shirt, chocolate, tea,
water, coffee), so this is one rule with no word list. The old rows taught the opposite (the exact name only).

`widen(sql, items)` adds the missing contained items to each positive item filter (item_name = '...' or
item_name IN (...)) and changes nothing else in the query, so the rows keep their written style. A query that
already names the longer item, or uses the item inside CASE, is left alone (a side-by-side comparison must keep its
items apart) and reported by `reason` for a person to look at.
"""

import re
from collections.abc import Iterable

_FILTER = re.compile(r"(?<![A-Za-z_])item_name (= '([^']+)'|IN \(((?:'[^']+'(?:, )?)+)\))")
_NEGATED = re.compile(r"\bNOT\s+$|<>\s*$|!=\s*$")


# Longer names that contain a shorter item's name but are a different thing (2026-12-13, her yes to contrast rows):
# "water" is not the water bill, "oil" not engine oil. Decided by meaning, for items of the training catalogue and
# common products; none comes from the items exam's neighbour groups, so the exam still tests the distinction fairly.
# A pair not in this table follows her rule (contained = included), as her eleven ticked pairs do.
DIFFERENT: dict[str, tuple[str, ...]] = {
    "water": ("water bill", "water tanker"),
    "oil": ("engine oil", "oil filter"),
    "chocolate": ("hot chocolate", "chocolate milk"),
    "towels": ("paper towels",),
    "pomegranate": ("pomegranate molasses",),
    "garlic": ("garlic bread",),
    "milk": ("milk chocolate",),
    "soap": ("soap dish",),
    "sugar": ("sugar free gum",),
    "honey": ("honey mustard",),
    "mustard": ("honey mustard",),
    "pizza": ("pizza sauce",),
    "salt": ("salt crackers",),
    "ketchup": ("ketchup chips",),
    "tea": ("tea towel",),
    "lettuce": ("lettuce wrap",),
}


def contained(name: str, items: Iterable[str]) -> list[str]:
    """The listed items, other than `name`, whose name contains `name` as a whole word and that are the same thing
    (not in DIFFERENT), in list order."""
    pattern = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)")  # t-shirt contains shirt (her tick)
    other = DIFFERENT.get(name, ())
    return [item for item in items if item != name and item not in other and pattern.search(item)]


def reason(sql: str, items: Iterable[str]) -> str | None:
    """Why `widen` leaves this query alone although an item is missing, or None."""
    listed = list(items)
    named = {n for m in _FILTER.finditer(sql) for n in _names(m)}
    missing = {b for a in named for b in contained(a, listed) if b not in named}
    if not missing:
        return None
    if "CASE" in sql.upper():
        return "the item is used inside CASE"
    if any(f"'{b}'" in sql for b in missing):
        return "the longer item is already named elsewhere in the query"
    return None


def widen(sql: str, items: Iterable[str]) -> str:
    """The query with each positive item filter widened to the listed items that contain its names."""
    listed = list(items)
    if reason(sql, listed):
        return sql
    out, last = [], 0
    for m in _FILTER.finditer(sql):
        if _NEGATED.search(sql[: m.start()]):
            continue
        names = _names(m)
        extra = [b for a in names for b in contained(a, listed) if b not in names]
        extra = list(dict.fromkeys(extra))
        if not extra:
            continue
        everything = names + extra
        out.append(sql[last : m.start()])
        out.append("item_name IN (" + ", ".join(f"'{n}'" for n in everything) + ")")
        last = m.end()
    out.append(sql[last:])
    return "".join(out)


def said_apart(sql: str, items: Iterable[str], said: str) -> set[str]:
    """The listed longer items the user set apart by name: a word of the longer item that is not in the asked name
    appears in what they said ("biscuit 3adi mish digestive" keeps digestive biscuits out of "biscuits").
    Widening must skip these: the user's own words decide, not the rule."""
    named = {n for m in _FILTER.finditer(sql) for n in _names(m)}
    words = set(re.findall(r"[a-z0-9]+", said.lower()))
    apart = set()
    for a in named:
        own = set(re.findall(r"[a-z0-9]+", a.lower()))
        for b in contained(a, items):
            if (set(re.findall(r"[a-z0-9]+", b.lower())) - own) & words:
                apart.add(b)
    return apart


def _names(m: re.Match) -> list[str]:
    return [m.group(2)] if m.group(2) else re.findall(r"'([^']+)'", m.group(3))
