"""Checks on the answer sentence, after the number check (C1, approved by the user on 2026-11-25, from her fine-tune 5
chat review). A failed check sends the answer back once with the reason, like the number check:
- the name: a query on one shop, item or category whose rows do not show it must name it in the answer (item 5:
  "Sarafet 3al spinneys" after the user chose Bou Khalil). The user's own word for it counts. Only a name the
  question itself says (2026-12-02, her pepsi chat): a follow-up such as "from where?" got its name from the chat, and
  "Mn Le poulet, bi 28 November." was sent back twice for not repeating it;
- the day: an answer that says yesterday or today must be about rows of that day (item 71: "Mbere7" for 21 November);
- a list: a list of purchases with at most 30 different items names every one (items 10 and 19 gave two of 10 and
  18). After the repair the app writes the list itself (her rule of 2026-11-17: templates only as the fallback).
And one direct fix, with no repair: "3al / aal / la" before a shop becomes "3and" (her ruling of 2026-11-25), except
for a company the user pays (EDL, Ogero, Touch, subscriptions: "la" stays), and a copied "3and Bi X" loses the "Bi".
"""

import re
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal

from app.domain.assistant.answer import numbers_in
from app.domain.assistant.checks import QueryFacts, is_arabizi
from app.domain.assistant.errors import UnusableReply
from app.domain.assistant.mentions import Typed, WordTable, fold, words_of, written


class ListIncomplete(UnusableReply):
    """A list answer that leaves items out: after the repair, the app writes the list itself."""


LIST_LIMIT = 30  # over this many different items, her summary forms 20/21 stay ("Fi N fatoura; aktar shi kenet ...")
_NAME_COLUMNS = {"item_name": ("item_name", "item"), "vendor": ("vendor",), "category": ("category",)}
_GENERIC = frozenset({"pharmacie", "pharmacy", "cafe", "restaurant", "the", "and", "el", "al", "de", "shop", "store",
                      "market", "supermarket"})  # fmt: skip
_DAY_WORDS = {"yesterday": -1, "mbere7": -1, "mbereh": -1, "mberha": -1, "mberi7": -1, "embere7": -1, "mbare7": -1,
              "today": 0, "lyom": 0, "lyawm": 0, "lyum": 0, "el yom": 0, "elyom": 0}  # fmt: skip
_DAY_BEFORE = re.compile(r"(abel|abl|awalt|awwalt)\s+$")
# Companies the user pays rather than visits: "la" stays ("dafa3et la Ogero", "la Toters"; her approved "la Allo
# Taxi", 2026-11-19).
_PAYEE_KINDS = frozenset({"subscription", "utility", "taxi", "delivery"})


def _says(answer: str, spellings) -> bool:
    """Written in the answer, matched as the name checks match the user's words ("burgers" is "burger")."""
    return written([spelling for spelling in spellings if spelling], Typed.of([answer]))


def _spellings(column: str, value: str, table: WordTable) -> set[str]:
    found = {value, *(word for word in words_of(value) if len(word) >= 3 and word not in _GENERIC)}
    if column == "item_name":
        found |= set(table.item_spellings(value))
    elif column == "vendor" and value in table.shops:
        found |= set(table.shops[value].words)
    elif column == "category":
        found |= set(table.category_spellings(value))
    return found


def name_problem(answer: str, question: str, columns: Sequence[str], facts: QueryFacts, table: WordTable,
                 rows: Sequence[Sequence[object]] = ()) -> str | None:  # fmt: skip
    for column in ("vendor", "item_name", "category"):
        values = facts.values(column)
        if len(values) != 1 or any(c in columns for c in _NAME_COLUMNS[column]):
            continue
        spellings = _spellings(column, values[0], table)
        # A follow-up that does not say the name ("from where?") got it from the chat: the answer need not repeat it,
        # unless it names another one of the same kind (item 5: "eh" answered "Sarafet 3al spinneys" for Bou Khalil).
        if not _says(question, spellings) and not _names_another(answer, column, values[0], table, rows):
            continue
        if not _says(answer, spellings):
            label = {"vendor": "shop", "item_name": "item", "category": "category"}[column]
            return f"The answer does not say which {label} it is about: name {values[0]}"
    return None


def _names_another(answer: str, column: str, value: str, table: WordTable, rows: Sequence[Sequence[object]]) -> bool:
    """The answer names a known shop, item or category other than `value`. The rows' own words are taken out first:
    the shop "Le poulet" in a row is not an item, even one the matcher would read in "poulet"."""
    others = {"vendor": table.shops, "item_name": table.items, "category": table.categories}[column]
    rest = answer
    for cell in sorted({cell for row in rows for cell in row if isinstance(cell, str) and cell}, key=len, reverse=True):
        rest = re.sub(re.escape(cell), " ", rest, flags=re.IGNORECASE)
    return any(other != value and _says(rest, _spellings(column, other, table)) for other in others)


def _row_dates(columns: Sequence[str], rows: Sequence[Sequence[object]]) -> set[date]:
    if "receipt_date" not in columns:
        return set()
    index = columns.index("receipt_date")
    return {row[index] for row in rows if isinstance(row[index], date)}


def day_problem(answer: str, columns: Sequence[str], rows: Sequence[Sequence[object]], facts: QueryFacts,
                today: date) -> str | None:  # fmt: skip
    dates = _row_dates(columns, rows)
    if not dates and facts.period and facts.period[0] and facts.period[0] == facts.period[1]:
        dates = {facts.period[0]}
    if not dates:
        return None
    said = fold(answer)
    for word, offset in _DAY_WORDS.items():
        for found in re.finditer(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", said):
            if offset == -1 and _DAY_BEFORE.search(said[:found.start()]):
                continue  # "abel mbereh": the day before yesterday
            day = today + timedelta(days=offset)
            if dates != {day}:
                shown = ", ".join(sorted(d.isoformat() for d in dates)[:3])
                return f"The answer says '{word}', but the rows are dated {shown}: use their dates"
    return None


def _item_index(columns: Sequence[str]) -> int | None:
    return next((columns.index(c) for c in ("item_name", "item") if c in columns), None)


def listed_items(columns: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    index = _item_index(columns)
    if index is None:
        return []
    return list(dict.fromkeys(str(row[index]) for row in rows if row[index] is not None))


def list_problem(answer: str, columns: Sequence[str], rows: Sequence[Sequence[object]], facts: QueryFacts,
                 table: WordTable) -> str | None:  # fmt: skip
    items = listed_items(columns, rows)
    if facts.shape != "list" or not items or len(items) > LIST_LIMIT:
        return None
    for vendor in sorted(facts.values("vendor"), key=len, reverse=True):  # "Sushi Co" does not name the sushi
        answer = re.sub(rf"(?i)(?<![a-z0-9]){re.escape(vendor)}(?![a-z0-9])", " ", answer)
    missing = [item for item in items if not _says(answer, _spellings("item_name", item, table))]
    if missing:
        return f"The answer leaves out {', '.join(missing)}: name every item, with its amount"
    return _lines_problem(answer, columns, rows)


def _lines_problem(answer: str, columns: Sequence[str], rows: Sequence[Sequence[object]]) -> str | None:
    """An item on several lines must not read as one purchase (her chips chat, 2026-12-02: two chips lines of 90,000
    LBP came back and the answer said "Jebte chips ... b 90,000 LBP"). It passes with the item's total, one amount
    per line, or how many times (the training answers' forms: "martain", "twice", "3 marrat")."""
    index = _item_index(columns)
    amount = next((columns.index(c) for c in ("line_total", "line_total_usd", "line_total_lbp") if c in columns), None)
    if index is None or amount is None:  # no amount paid per line (a price history): not purchases to add up
        return None
    lines: dict[str, list[Decimal]] = {}
    for row in rows:
        if row[index] is not None:
            value = row[amount]
            lines.setdefault(str(row[index]), []).append(Decimal(str(value)) if value is not None else Decimal(0))
    written_numbers = numbers_in(answer)
    folded = fold(answer)
    for item, amounts in lines.items():
        count = len(amounts)
        if count < 2:
            continue
        if sum(amounts) in written_numbers or sum(written_numbers.count(value) for value in set(amounts)) >= count:
            continue
        if re.search(_times_pattern(count), folded):
            continue
        shown = ", ".join(_money_plain(value) for value in amounts)
        return (f"The answer reads as one purchase, but {item} is on {count} lines ({shown}): give each line, their "
                "total, or how many times")
    return None


def _times_pattern(count: int) -> str:
    words = r"martain|martein|marten|martayn|twice|tnen|tnein|two times" if count == 2 else r"(?!)"
    return rf"(?<![a-z0-9])(?:{words}|{count}\s*(?:marrat|marat|times|x)|x\s*{count})(?![a-z0-9])"


def _money_plain(value: Decimal) -> str:
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def _money(value: object, currency: str | None) -> str:
    amount = Decimal(str(value))
    if currency == "LBP":
        return f"{int(amount):,} LBP"
    return f"${amount:,.2f}"


def app_list(question: str, columns: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    """The list in the shape of her approved list answers ("socks ($10.00) w perfume ($94.35)"): each item once, with
    its brand when all its lines have the same one ("chips master"), and its amounts in order. ⚠ The Arabizi opening "Fi:" is for her review (no "you": the gender is not given)."""
    index = _item_index(columns)
    amount = next((columns.index(c) for c in ("line_total", "line_total_usd", "line_total_lbp") if c in columns), None)
    currency = columns.index("currency") if "currency" in columns else None
    brand = columns.index("brand") if "brand" in columns else None
    usd_only = amount is not None and columns[amount].endswith("_usd")
    lbp_only = amount is not None and columns[amount].endswith("_lbp")
    amounts: dict[str, list[str]] = {}
    brands: dict[str, set[str]] = {}
    for row in rows:
        if index is None or row[index] is None:
            continue
        shown = amounts.setdefault(str(row[index]), [])
        if brand is not None:  # "" for a line with no brand: then no brand is shown for the item
            brands.setdefault(str(row[index]), set()).add(str(row[brand] or ""))
        if amount is not None and row[amount] is not None:
            paid_in = "USD" if usd_only else "LBP" if lbp_only else (row[currency] if currency is not None else "USD")
            shown.append(_money(row[amount], paid_in))
    named = {item: f"{item} {next(iter(brands[item]))}" if len(brands.get(item, ())) == 1 and "" not in brands[item]
             else item for item in amounts}  # fmt: skip
    parts = [f"{named[item]} ({', '.join(paid)})" if paid else named[item] for item, paid in amounts.items()]
    arabizi = is_arabizi(question)
    joined = parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} {'w' if arabizi else 'and'} {parts[-1]}"
    return f"Fi: {joined}." if arabizi else f"You bought: {joined}."


def fix_place_words(answer: str, vendors: Sequence[str], table: WordTable) -> str:
    """ "3al / aal / la <shop>" -> "3and <shop>", "3and Bi <shop>" -> "3and <shop>", in an Arabizi answer."""
    if not is_arabizi(answer) or not vendors:
        return answer
    names = sorted({v for v in vendors if v}, key=len, reverse=True)
    places = [v for v in names if table.shop_kind(v) not in _PAYEE_KINDS]
    if not places:
        return answer
    shops = "|".join(re.escape(v) for v in places)
    fixed = re.sub(rf"(?i)(?<![a-z0-9])(3and|aand)\s+bi\s+({shops})(?![a-z0-9])", r"\1 \2", answer)
    return re.sub(rf"(?i)(?<![a-z0-9])(3al|aal|la)\s+(el\s+)?({shops})(?![a-z0-9])",
                  lambda m: f"{'aand' if ' aand ' in f' {fold(answer)} ' else '3and'} {m.group(3)}", fixed)  # fmt: skip
