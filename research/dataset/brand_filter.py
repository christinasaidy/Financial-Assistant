"""A question that names a brand the user has is answered on that brand (2026-11-30, the pre-mortem of the mix).

The prompt now lists the user's brands and says to use one exactly as listed, and her judgement lines teach it ("aday
sarafet aal nutella" -> brand = 'nutella'). About 35 older rows asked about a brand (nutella, indomie, IQOS, kleenex,
panadol, labello, nivea) and were answered on the item the brand was saved as (item_name = 'chocolate spread'), which
says the opposite for the same word. `rerender` (every stored row, as the mix reads it) gives the gold the brand filter:

- the question names only the brand: `item_name = 'X'` becomes `brand = '<brand>'`;
- it names the item as well (a spelling of the item that is not a brand word): `item_name = 'X' AND brand = '<brand>'`.
The rest of the query (measure, period, shop, sizes) is not touched and no question is changed. A later turn that keeps
the filter ("w el shaher li ablo?") follows it. Not these rows: a brand that is an everyday word ("always"), one named
inside a shop's name ("only IQOS Boutique"), a comparison of two brands, a brand named in a story about another item
(the filtered item must be one the user's receipts print the brand on).
"""

import re

from research.dataset.user_brands import brands_of

EVERYDAY = frozenset({"always"})  # a listed brand that is an ordinary English word in these questions
_ITEM_FILTER = re.compile(r"item_name = '((?:[^']|'')*)'")
_HAS_BRAND = re.compile(r"\bbrand\s*(?:=|!=|<>|NOT IN\b|IN\b)", re.IGNORECASE)
_SQL = ("SELECT", "WITH")


def _words(text: str) -> str:
    return " " + " ".join(re.sub(r"[^\w'+&-]", " ", text.lower()).split()) + " "


def named_brands(question: str, brands, shops=()) -> list[str]:
    """The user's brands written as whole words in the question (not an everyday word, not a shop named in it)."""
    lowered = question.lower()
    for shop in sorted(shops, key=len, reverse=True):  # "only IQOS Boutique": the shop's name, not the brand
        lowered = lowered.replace(shop.lower(), " ")
    text = _words(lowered)
    found = []
    for brand in brands:
        if brand in EVERYDAY:
            continue
        if f" {brand.lower()} " in text:
            found.append(brand)
    return found


def names_the_item(question: str, item: str, brands) -> bool:
    """The question writes the item with a word that is not one of the brands (item.spellings), as the word table has them."""
    from research.dataset import item_names  # noqa: PLC0415

    table = item_names._table()
    entry = table.items.get(item)
    if entry is None:
        return False
    text = _words(question)
    plain = {item, *(s for s in table.full_spellings(item))} - {b for b in brands} - {w for b in brands for w in b.split()}
    plain = {s for s in plain if s and s.lower() not in {x.lower() for x in brands}}
    return any(f" {s.lower()} " in text for s in plain)


def brands_compared(sql: str) -> bool:
    return "SELECT brand" in sql or "GROUP BY brand" in sql


def brand_items(number: int) -> dict[str, set[str]]:
    """The brands the user's receipts print on each item (item -> brands)."""
    from research.dataset.user_brands import _user  # noqa: PLC0415

    found: dict[str, set[str]] = {}
    for receipt in _user(number).receipts:
        for line in receipt.lines:
            if line.brand:
                found.setdefault(line.item, set()).add(line.brand.lower())
    return found


def regold(question: str, sql: str, brands, shops=(), on_items=None) -> str | None:
    """The sql with the brand filter, or None when the row is not one of these. `on_items`: item -> the brands the
    user's receipts print on it; the brand named must be one of the filtered item's (a brand named in a backstory
    about another item, "meshtriye iqos jdid, bas su2ale 3an el dekhan", is no filter)."""
    if not sql.startswith(_SQL) or _HAS_BRAND.search(sql) or brands_compared(sql):
        return None
    found = named_brands(question, brands, shops)
    if len(found) != 1:
        return None
    brand = found[0]
    filters = _ITEM_FILTER.findall(sql)
    if len(set(filters)) != 1:
        return None
    item = filters[0].replace("''", "'")
    if on_items is not None and brand.lower() not in on_items.get(item, ()):
        return None
    quoted_brand = "'" + brand.replace("'", "''") + "'"
    new = f"item_name = '{filters[0]}' AND brand = {quoted_brand}" if names_the_item(question, item, brands) else (
        f"brand = {quoted_brand}")  # fmt: skip
    return _ITEM_FILTER.sub(lambda m: new, sql)


def _filters_changed(old: str, new: str) -> dict[str, str]:
    """{the item filter of the old query: what stands in its place in the new one}."""
    found = _ITEM_FILTER.search(old)
    if not found:
        return {}
    start = new.index("brand = ") if "brand = " in new else -1
    if start < 0:
        return {}
    replaced = re.search(r"(item_name = '(?:[^']|'')*' AND )?brand = '(?:[^']|'')*'", new)
    return {found.group(0): replaced.group(0)}


def _carried(sql: str, carry: dict[str, str]) -> str | None:
    if not sql.startswith(_SQL) or _HAS_BRAND.search(sql):
        return None
    for old, new in carry.items():
        if old in sql:
            return sql.replace(old, new)
    return None


def fix_turns(user: int, shops, turns: list[tuple[str, str]], question: str, gold: str) -> tuple[list[str], str]:
    """The earlier turns' replies and the gold with the brand filter where the question names a brand (see the top)."""
    brands, on_items = brands_of(user), brand_items(user)
    carry: dict[str, str] = {}
    replies = []
    for turn_question, reply in turns:
        new = regold(turn_question, reply, brands, shops, on_items)
        if new is None:
            new = _carried(reply, carry)
        else:
            carry |= _filters_changed(reply, new)
        replies.append(new or reply)
    new_gold = regold(question, gold, brands, shops, on_items)
    if new_gold is None:
        new_gold = _carried(gold, carry)
    return replies, new_gold or gold
