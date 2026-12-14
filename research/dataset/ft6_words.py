"""Fine-tune 6, review batch 1: words with two meanings in both readings, and thin words (plan
documentation/research_critique/PLAN_2026-11-25.md, sections A2 and A4; parts 1 and 2 approved by her on 2026-11-26).

    python -m research.dataset.ft6_words --prepare   # build every SQL gold, run every draft through the app -> jobs.jsonl
    python -m research.dataset.ft6_words --review    # -> reports/ft6_batch1_review.md (flagged lines first)
    python -m research.dataset.ft6_words --audit     # copies, skew and both readings: the drafts, and drafts + mix
    python -m research.dataset.ft6_words --replay    # her reviewed lines -> data/ft6/words_{train,validation}.jsonl

The drafts (raw/ft6/batch1/drafts.txt) are hand-written, one per line:
    id | words | reading | user | language | gold | question [| ⚠ why]
- words: the A2 / A4 words the line teaches, joined by "+"; reading: which reading of the first word it is;
- user: a batch 1-4 training or validation user (never a test user, 900-999); the split follows the user;
- language: ar (Arabizi), mix (mixed) or en (English);
- gold: "unsupported", "clarify;<text>", "reply;<text>", or a SQL builder with its arguments, "<builder>;<arg>;<period>;
  <shop>" (BUILDERS; items joined by ","; "@clothes" / "@cleaning" are the user's items of that kind, as prompt.py's
  kind rule says).

Prepare seeds each user, asks every draft through the app's own SQL step (AssistantService.run_question) with a stand-in
model that answers with the draft's gold, and always removes the user: so the guard, rules.prepare, check_dates,
check_meaning and the question-back and reply checks all see every gold. A gold passes when the first attempt is
taken as it is (no repair) and, for SQL, it returns rows; anything else is recorded and listed by --review.
A CLARIFY / REPLY gold is written in the man's form and given to each user in their own form (for_user); the app never
knows the user's gender, so a man's form is checked through the app in its neutral form (app_reply).
Review lists first the lines that are new or changed since her last review (her edited review file of that round,
review_round<N>_her_edits.md, and the drafts she saw, drafts_round<N>.txt); the ones she approved as they are go last,
by id.
Replay reads only the versions she reviewed (reviewed.json: id -> the question as approved, or null to drop it).
"""

import argparse
import json
import re
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import date
from functools import cache
from pathlib import Path

from research.dataset import batch3, batch4, build
from research.dataset import templates as t
from research.dataset.answers_build import REJECTED
from research.dataset.templates import UserData

RAW_DIR = build.RAW_DIR / "ft6" / "batch1"
DRAFTS = RAW_DIR / "drafts.txt"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
DATA_DIR = build.DATA_DIR / "ft6"
REVIEW_FILE = Path(__file__).resolve().parents[2] / "reports" / "ft6_batch1_review.md"
ROUND = 4  # the round this review is for; her edited file of the round before and the drafts she saw are kept
LAST_REVIEW = RAW_DIR / f"review_round{ROUND - 1}_her_edits.md"  # as she edited it, kept as it is
LAST_DRAFTS = RAW_DIR / f"drafts_round{ROUND - 1}.txt"
MIX_TRAIN = build.DATA_DIR / "mix" / "train.jsonl"
EVALUATION_DATA = Path(__file__).resolve().parents[1] / "evaluation" / "data"
# build.VALIDATION_USERS and batches 3-4's VALIDATION, and the copies of them with budgets of their own (79, 80)
VALIDATION = frozenset({28, 29, 30, 40, 41, 50, 51, 79, 80})
LANGUAGES = {"ar": "arabizi", "mix": "mixed", "en": "english"}
FORMS = ("SQL", "CLARIFY", "UNSUPPORTED", "REPLY")
PRICE = t.UNIT_PRICE
UNIT_ITEMS = ("pcs",)
SKEW, SKEW_LEAST = 0.8, 5  # plan B1: over 80% one answer type with 5+ uses
MOST_COPIES = 2  # plan B2


class DraftError(ValueError):
    """A draft line that cannot be read or built."""


@dataclass(frozen=True)
class Draft:
    id: str
    words: tuple[str, ...]
    reading: str
    user: int
    language: str
    gold: str
    question: str
    flag: str = ""

    @property
    def split(self) -> str:
        return "validation" if self.user in VALIDATION else "train"

    @property
    def form(self) -> str:
        head = self.gold.split(";", 1)[0]
        return {"unsupported": "UNSUPPORTED", "clarify": "CLARIFY", "reply": "REPLY"}.get(head, "SQL")


def read_drafts(path: Path = DRAFTS) -> list[Draft]:
    found, seen = [], set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = [p.strip() for p in line.split(" | ")]
        if len(parts) not in (7, 8):
            raise DraftError(f"line {number}: {len(parts)} fields: {line}")
        ident, words, reading, user, language, gold, question = parts[:7]
        if ident in seen:
            raise DraftError(f"line {number}: id {ident} twice")
        if language not in LANGUAGES:
            raise DraftError(f"line {number}: language {language!r}")
        if not 1 <= int(user) <= 99:
            raise DraftError(f"line {number}: user {user} is not a training or validation user")
        seen.add(ident)
        flag = parts[7].lstrip("⚠ ").strip() if len(parts) == 8 else ""
        found.append(Draft(ident, tuple(words.split("+")), reading, int(user), language, gold, question, flag))
    return found


# --- users ---

# One big receipt for one training user (her decision, 2026-11-29: no user had a receipt over 349 USD, so "daf3ati
# over 500$" and "fwatir over 200$ hay el jem3a" had no answer). A shop and items the user already has, on the user's
# own today, so no name list changes and every stored line of the user keeps its prompt.
# Terea for three users who already buy tobacco sticks (2026-11-29): the brand had 5 lines over 3 users, none recent.
EXTRA_RECEIPTS = {25: ("Virgin Megastore", (("headphones", "549.00"), ("keyboard", "71.00"))),
                  3: ("Coral", (("tobacco sticks", "5.25", "terea"), ("tobacco sticks", "5.25", "terea"))),
                  46: ("IQOS Boutique", (("tobacco sticks", "5.35", "terea"),)),
                  48: ("IQOS Boutique", (("tobacco sticks", "5.20", "terea"), ("tobacco sticks", "5.20", "terea"))),
                  # a man with no mouthwash and no Listerine, one unbranded mouthwash (the catalogue has no other mouthwash
                  # brand) 420 days before today, at a pharmacy he has: "ma fi listerine, 2asdak el mouthwash?" is true for
                  # k3-04-1..3 (2026-11-30). No brand, so no user's brands line moves; old enough that no period is touched.
                  27: ("Pharmacie Mazloum", (("mouthwash", "3.50"),), 420)}


def _with_extra(user):
    from dataclasses import replace  # noqa: PLC0415
    from decimal import Decimal  # noqa: PLC0415

    from research.dataset.users import PlannedLine, PlannedReceipt  # noqa: PLC0415

    if user.number not in EXTRA_RECEIPTS:
        return user
    shop, items, *back = EXTRA_RECEIPTS[user.number]  # back: days before today, 0 when absent
    like = next(receipt for receipt in user.receipts if receipt.shop == shop)
    def line(item, price, brand=None):
        known = next((old for receipt in user.receipts for old in receipt.lines if old.item == item), None)
        if brand is None or known is None:
            return PlannedLine(item, None, None, None, Decimal(1), Decimal(price), Decimal(price), None)
        return replace(known, brand=brand, quantity=Decimal(1), unit_price=Decimal(price), line_total=Decimal(price))

    lines = tuple(line(*entry) for entry in items)
    from datetime import timedelta  # noqa: PLC0415

    extra = PlannedReceipt(user.today - timedelta(days=back[0] if back else 0), shop, "USD", sum((line.line_total for line in lines), Decimal(0)), like.category,
                           lines)
    return replace(user, receipts=(*user.receipts, extra))



@cache
def user_data(number: int) -> UserData:
    from research.dataset.users import BUDGET_USERS  # noqa: PLC0415

    if number in BUDGET_USERS:  # a copy of an earlier user's receipts, with budgets of its own
        copied = user_data(BUDGET_USERS[number][0])
        from dataclasses import replace  # noqa: PLC0415

        return UserData(replace(copied.user, number=number), copied.catalogue)
    if number <= build.USER_COUNT:
        catalogue = build.load_catalogue()
        from research.dataset.users import make_user  # noqa: PLC0415

        return UserData(_with_extra(make_user(catalogue, number)), catalogue)
    if number in batch3.TRAIN + batch3.VALIDATION:
        data = batch3.batch3_user(number, batch3.load_batch3_catalogue())
    elif number in batch4.TRAIN + batch4.VALIDATION:
        data = batch4.batch4_user(number, batch4.load_batch4_catalogue())
    else:
        raise DraftError(f"user {number} is not a batch 1-4 user")
    return UserData(_with_extra(data.user), data.catalogue) if number in EXTRA_RECEIPTS else data


# --- periods (prompt.py's date rules) ---

PERIODS = {
    "none": "",
    "tm": "receipt_date >= date_trunc('month', CURRENT_DATE) AND receipt_date < date_trunc('month', CURRENT_DATE) "
          "+ INTERVAL '1 month'",
    "lm": "receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '1 month' AND receipt_date < "
          "date_trunc('month', CURRENT_DATE)",
    "m2": "receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '2 months' AND receipt_date < "
          "date_trunc('month', CURRENT_DATE) - INTERVAL '1 month'",
    "tw": "receipt_date >= date_trunc('week', CURRENT_DATE) AND receipt_date < date_trunc('week', CURRENT_DATE) "
          "+ INTERVAL '1 week'",
    "lw": "receipt_date >= date_trunc('week', CURRENT_DATE) - INTERVAL '1 week' AND receipt_date < "
          "date_trunc('week', CURRENT_DATE)",
    "w2": "receipt_date >= date_trunc('week', CURRENT_DATE) - INTERVAL '2 weeks' AND receipt_date < "
          "date_trunc('week', CURRENT_DATE) - INTERVAL '1 week'",
    "l2w": "receipt_date > CURRENT_DATE - 14 AND receipt_date <= CURRENT_DATE",
    "l2m": "receipt_date > CURRENT_DATE - INTERVAL '2 months' AND receipt_date <= CURRENT_DATE",
    "l3m": "receipt_date > CURRENT_DATE - INTERVAL '3 months' AND receipt_date <= CURRENT_DATE",
    "l6m": "receipt_date > CURRENT_DATE - INTERVAL '6 months' AND receipt_date <= CURRENT_DATE",
    "yr": "receipt_date >= date_trunc('year', CURRENT_DATE)",
    "ly": "receipt_date >= date_trunc('year', CURRENT_DATE) - INTERVAL '1 year' AND receipt_date < "
          "date_trunc('year', CURRENT_DATE)",
    "c3m": "receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '3 months' AND receipt_date < "
           "date_trunc('month', CURRENT_DATE)",  # the last 3 complete months ("usually", "how often")
    "trend": "receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '6 months'",  # a trend with no period
}  # fmt: skip


def period_sql(key: str) -> str:
    if key in PERIODS:
        return PERIODS[key]
    if re.fullmatch(r"y:\d{4}", key):
        year = int(key[2:])
        return f"receipt_date >= '{year}-01-01' AND receipt_date < '{year + 1}-01-01'"
    raise DraftError(f"unknown period {key!r}")


# --- the SQL builders (the shapes prompt.py teaches and the mix already uses) ---


WORD_TABLE = Path(__file__).resolve().parents[2] / "backend" / "app" / "assistant_assets" / "names" / "word_table.json"


@cache
def word_table_kinds() -> dict[str, frozenset[str]]:
    """Each item's kinds as the app's word table has them (its catalogue group, and her list's kinds: fruits,
    vegetables, dairy, nuts, coffee), so a kind's items are exactly the ones the app's meaning check asks for."""
    items = json.loads(WORD_TABLE.read_text(encoding="utf-8"))["items"]
    return {name: frozenset({entry.get("kind"), *entry.get("kinds", ())} - {None}) for name, entry in items.items()}


def _brand_items(brand: str, data: UserData) -> list[str]:
    found = sorted({line.item for _, line in data.lines if line.brand == brand})
    if not found:
        raise DraftError(f"user {data.user.number} has no item of the brand {brand}")
    return found


def _items(arg: str, data: UserData) -> list[str]:
    if arg.startswith("#"):  # a brand named alone (2026-11-29): its items, for the size unit only
        return _brand_items(arg[1:], data)
    if arg.startswith("@"):
        kind = arg[1:]
        table = word_table_kinds()
        found = sorted(name for name in data.items if kind in table.get(name, frozenset()))  # its groups too
        if not found:
            raise DraftError(f"user {data.user.number} has no items of the kind {kind}")
        return found
    if "@" in arg:  # "pasta@barilla": the item and its brand, both said
        item, _, brand = arg.partition("@")
        if item not in _brand_items(brand, data):
            raise DraftError(f"user {data.user.number} never bought {item} of the brand {brand}")
        return [item]
    names = [name.strip() for name in arg.split(",")]
    missing = [name for name in names if name not in data.items]
    if missing:
        raise DraftError(f"user {data.user.number} never bought {', '.join(missing)}")
    return names


def _item_filter(arg: str, data: UserData) -> str:
    """The item filter; "#brand" is a brand named alone and filters on the brand only, never on an item the question
    does not say (her ruling of 2026-11-29; ft11's exam put "chocolate spread" beside "ajax")."""
    if arg.startswith("#"):
        _brand_items(arg[1:], data)
        return _brand(arg[1:])
    if "@" in arg and not arg.startswith("@"):  # the item and its brand, both said: both filters
        item = _items(arg, data)[0]
        return f"{t.item_is(item)} AND {_brand(arg.partition('@')[2])}"
    names = _items(arg, data)
    return t.items_in(names) if len(names) > 1 or arg.startswith("@") else t.item_is(names[0])


def _shop(shop: str, data: UserData) -> str:
    if shop not in data.shops:
        raise DraftError(f"user {data.user.number} has no receipt from {shop}")
    return f"vendor = {t.quoted(shop)}"


def _unit(arg: str, data: UserData) -> str | None:
    units = {line.size_unit for _, line in data.lines if line.item in _items(arg, data)}
    if len(units) > 1 and arg.startswith("#"):  # a brand alone is priced per item and size (audit_sql_fixes.per_item)
        return None
    if len(units) != 1:
        raise DraftError(f"{arg}: more than one size unit {units}")
    return next(iter(units))


def _not_bills(data: UserData) -> str:
    from research.dataset.kinds import _not_bills as kinds_not_bills  # noqa: PLC0415

    return kinds_not_bills(data).replace("category <> 'Utilities'", "category NOT IN ('Utilities', "
                                                                     "'Tax, discounts & rounding')")


def _w(*conditions: str) -> str:
    return t._where(*conditions)


def b_total(a, p, s, d):
    return t.money("receipts", "total", _shop(s, d) if s else "", p)


def b_shop(a, p, s, d):
    return t.money("receipts", "total", _shop(a, d), p)


def b_item(a, p, s, d):
    return t.money("purchases", "line_total", _item_filter(a, d), _shop(s, d) if s else "", p)


def _brand(a: str) -> str:
    return f"brand = {t.quoted(a)}"


def b_brandtotal(a, p, s, d):
    """ "aday sarafet 3al terea (oasis)": a brand that is the product, by its brand alone (2026-11-29). The item name
    a scan gives it is not known ("tobacco" on her receipt), and the flavour is not saved in the brand."""
    return t.money("purchases", "line_total", _brand(a), p)


def b_brandpieces(a, p, s, d):
    return f"SELECT SUM(quantity) AS quantity_bought FROM purchases{_w(_brand(a), p)}"


def b_brandtimes(a, p, s, d):
    return f"SELECT COUNT(DISTINCT receipt_id) AS times FROM purchases{_w(_brand(a), p)}"


def b_brandtimesspent(a, p, s, d):
    return ("SELECT currency, COUNT(DISTINCT receipt_id) AS times, SUM(line_total) AS total_spent, SUM(line_total_usd) "
            f"AS total_spent_usd FROM purchases{_w(_brand(a), p)} GROUP BY currency")


def b_brandlast(a, p, s, d):
    return f"SELECT MAX(receipt_date) AS last_time FROM purchases{_w(_brand(a))}"


def b_cat(a, p, s, d):
    return t.money("category_spending", "amount", f"category = {t.quoted(a)}", p)


def b_bycat(a, p, s, d):
    return (f"SELECT category, currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd FROM "
            f"category_spending{_w(p)} GROUP BY category, currency ORDER BY total_spent_usd DESC")


def b_topcats(a, p, s, d):
    return (f"SELECT category, SUM(amount_usd) AS total_spent_usd FROM category_spending"
            f"{_w(f'category <> {t.quoted(t.TAX_CATEGORY)}', p)} GROUP BY category ORDER BY total_spent_usd DESC "
            f"LIMIT {int(a)}")


def b_cats2(a, p, s, d):
    names = ", ".join(t.quoted(n.strip()) for n in a.split(","))
    return (f"SELECT category, currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd FROM "
            f"category_spending{_w(f'category IN ({names})', p)} GROUP BY category, currency ORDER BY category, currency")


def b_share(a, p, s, d):
    part = f"FILTER (WHERE category = {t.quoted(a)})"
    return (f"SELECT ROUND(100.0 * SUM(amount_usd) {part} / SUM(amount_usd), 1) AS share_percent, SUM(amount_usd) "
            f"{part} AS spent_usd, SUM(amount_usd) AS all_spent_usd FROM category_spending{_w(p)}")


def b_receipts(a, p, s, d):
    """ "kam fatoura": receipts in the period (at a shop if named); a ">20" counts only those over $20 ("w over 20$?",
    her H092, ft14)."""
    over = f"total_usd > {float(a[1:]):g}" if a.startswith(">") else ""
    if a and not over:
        raise DraftError(f"receipts: {a!r} is not an amount (\">20\")")
    return f"SELECT COUNT(*) AS receipt_count FROM receipts{_w(_shop(s, d) if s else '', p, over)}"


def b_catreceipts(a, p, s, d):
    return f"SELECT COUNT(DISTINCT receipt_id) AS receipt_count FROM category_spending{_w(f'category = {t.quoted(a)}', p)}"


def b_visits(a, p, s, d):
    return f"SELECT COUNT(DISTINCT receipt_id) AS visits FROM receipts{_w(_shop(a, d), p)}"


def b_times(a, p, s, d):
    return f"SELECT COUNT(DISTINCT receipt_id) AS times FROM purchases{_w(_item_filter(a, d), _shop(s, d) if s else '', p)}"


def b_pieces(a, p, s, d):
    """How many of an item (SUM(quantity)), at a shop if one is named ("how many coffees?" after a shop, her H060)."""
    return f"SELECT SUM(quantity) AS quantity_bought FROM purchases{_w(_item_filter(a, d), _shop(s, d) if s else '', p)}"


def b_litres(a, p, s, d):
    return ("SELECT SUM(quantity * size_amount) FILTER (WHERE size_unit = 'ml') / 1000 AS litres, COUNT(*) FILTER "
            f"(WHERE size_amount IS NULL) AS purchases_without_size FROM purchases{_w(_item_filter(a, d), p)}")


def b_brands(a, p, s, d):
    return (f"SELECT brand, COUNT(DISTINCT receipt_id) AS times FROM purchases{_w(_item_filter(a, d), 'brand IS NOT NULL', p)} "
            "GROUP BY brand ORDER BY times DESC, brand")


def b_topbrand(a, p, s, d):  # "aya naw3 X beshtere aktar shi": the top one only, as the prompt's "aktar shi"
    return b_brands(a, p, s, d) + " LIMIT 1"


def b_lastbrand(a, p, s, d):
    return (f"SELECT receipt_date, vendor, brand FROM purchases{_w(_item_filter(a, d))} "
            "ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")


def b_cheapbrand(a, p, s, d):
    unit, where = _unit(a, d), _item_filter(a, d)
    if unit in ("g", "ml"):
        price, basis = f"{PRICE} / size_amount * 100", "size_unit IN ('g', 'ml')"
        name = "average_price_per_100"
    elif unit == "pcs":
        price, basis, name = f"{PRICE} / size_amount", "size_unit = 'pcs'", "average_price_per_piece"
    else:
        price, basis, name = PRICE, "size_amount IS NULL", "average_price"
    return (f"SELECT brand, currency, COUNT(*) AS purchase_count, ROUND(AVG({price}), 2) AS {name} FROM purchases"
            f"{_w(where, basis, 'brand IS NOT NULL')} GROUP BY brand, currency ORDER BY {name}, brand")


def b_cheapshop(a, p, s, d):
    unit, where = _unit(a, d), _item_filter(a, d)
    if unit in ("g", "ml"):
        price, basis, name = f"{PRICE} / size_amount * 100", "size_unit IN ('g', 'ml')", "average_price_per_100"
    else:
        price, basis, name = PRICE, "size_amount IS NULL", "average_price"
    return (f"SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG({price}), 2) AS {name} FROM purchases"
            f"{_w(where, basis)} GROUP BY vendor, currency ORDER BY {name}, vendor")


def b_history(a, p, s, d):
    unit, where = _unit(a, d), _item_filter(a, d)
    latest = f"(SELECT currency FROM purchases WHERE {where} ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1)"
    if unit in ("g", "ml"):
        price = f"{PRICE} / size_amount * 1000 AS price_per_{'kilo' if unit == 'g' else 'litre'}"
        conditions = (where, f"size_unit = '{unit}'", f"currency = {latest}", p)
    else:
        price, conditions = f"{PRICE} AS price", (where, f"currency = {latest}", p)
    return f"SELECT receipt_date, vendor, currency, {price} FROM purchases{_w(*conditions)} ORDER BY receipt_date"


def b_latest(a, p, s, d):
    return (f"SELECT receipt_date, vendor, currency, {PRICE} AS price, size_amount, size_unit FROM purchases"
            f"{_w(_item_filter(a, d))} ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")


def b_latestkilo(a, p, s, d):
    unit = _unit(a, d)
    per = "kilo" if unit == "g" else "litre"
    return (f"SELECT receipt_date, vendor, currency, ROUND({PRICE} / size_amount * 1000, 2) AS price_per_{per} FROM "
            f"purchases{_w(_item_filter(a, d), f'size_unit = {t.quoted(unit)}')} ORDER BY receipt_date DESC, "
            "receipt_id DESC LIMIT 1")


def b_last(a, p, s, d):
    return f"SELECT MAX(receipt_date) AS last_time FROM purchases{_w(_item_filter(a, d))}"


def b_sincewhen(a, p, s, d):
    return (f"SELECT MIN(receipt_date) AS first_bought, COUNT(DISTINCT receipt_id) AS times FROM purchases"
            f"{_w(_item_filter(a, d), _shop(s, d) if s else '')}")


def b_usual(a, p, s, d):
    return ("SELECT currency, ROUND(SUM(line_total) / 3.0, 2) AS usual_per_month, ROUND(SUM(line_total_usd) / 3.0, 2) "
            f"AS usual_per_month_usd FROM purchases{_w(_item_filter(a, d), PERIODS['c3m'])} GROUP BY currency")


def b_usualqty(a, p, s, d):
    return f"SELECT ROUND(SUM(quantity) / 3.0, 1) AS usual_per_month FROM purchases{_w(_item_filter(a, d), PERIODS['c3m'])}"


def b_howoften(a, p, s, d):
    return ("SELECT COUNT(DISTINCT receipt_id) AS times, ROUND(COUNT(DISTINCT receipt_id) / 3.0, 1) AS times_per_month "
            f"FROM purchases{_w(_item_filter(a, d), PERIODS['c3m'])}")


def _trend(view: str, amount: str, condition: str, p: str) -> str:
    return (f"SELECT date_trunc('month', receipt_date) AS month, SUM({amount}) AS total_spent_usd FROM {view}"
            f"{_w(condition, p or PERIODS['trend'])} GROUP BY month ORDER BY month")


def b_trend(a, p, s, d):
    return _trend("receipts", "total_usd", "", p)


def b_trenditem(a, p, s, d):
    return _trend("purchases", "line_total_usd", _item_filter(a, d), p)


def b_trendshop(a, p, s, d):
    return _trend("receipts", "total_usd", _shop(a, d), p)


def b_trendcat(a, p, s, d):
    return _trend("category_spending", "amount_usd", f"category = {t.quoted(a)}", p)


def b_shops(a, p, s, d):
    return (f"SELECT vendor, currency, SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd FROM receipts{_w(p)} "
            "GROUP BY vendor, currency ORDER BY total_spent_usd DESC")


def b_shopscat(a, p, s, d):
    return (f"SELECT vendor, currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd FROM "
            f"category_spending{_w(f'category = {t.quoted(a)}', p)} GROUP BY vendor, currency ORDER BY total_spent_usd DESC")


def b_topshop(a, p, s, d):
    return f"SELECT vendor, SUM(total_usd) AS total_spent_usd FROM receipts{_w(p)} GROUP BY vendor ORDER BY total_spent_usd DESC LIMIT 1"


def b_topshopcat(a, p, s, d):
    return (f"SELECT vendor, SUM(amount_usd) AS total_spent_usd FROM category_spending{_w(f'category = {t.quoted(a)}', p)} "
            "GROUP BY vendor ORDER BY total_spent_usd DESC LIMIT 1")


def b_places(a, p, s, d):
    return (f"SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM category_spending{_w(_not_bills(d), p)} "
            "GROUP BY vendor ORDER BY visits DESC")


def b_placescat(a, p, s, d):
    return (f"SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM category_spending"
            f"{_w(f'category = {t.quoted(a)}', p)} GROUP BY vendor ORDER BY visits DESC")


def b_topvisited(a, p, s, d):
    return b_places(a, p, s, d) + " LIMIT 1"


def b_nshops(a, p, s, d):
    return f"SELECT COUNT(DISTINCT vendor) AS shops FROM category_spending{_w(_not_bills(d), p)}"


def b_boughtat(a, p, s, d):
    return (f"SELECT receipt_date, item_name, currency, line_total FROM purchases{_w(_shop(a, d), p)} "
            "ORDER BY receipt_date")


def b_list(a, p, s, d):
    return f"SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases{_w(p)} ORDER BY receipt_date"


def b_listitems(a, p, s, d):
    return (f"SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases{_w(_item_filter(a, d), p)} "
            "ORDER BY receipt_date")


def b_where(a, p, s, d):
    return (f"SELECT vendor, COUNT(DISTINCT receipt_id) AS times FROM purchases{_w(_item_filter(a, d), p)} "
            "GROUP BY vendor ORDER BY times DESC, vendor")


def b_wheretop(a, p, s, d):
    return b_where(a, p, s, d) + " LIMIT 1"


def b_usualat(a, p, s, d):
    return (f"SELECT item_name, COUNT(DISTINCT receipt_id) AS times FROM purchases{_w(_shop(a, d))} "
            "GROUP BY item_name ORDER BY times DESC, item_name LIMIT 5")


def b_priciest(a, p, s, d):
    return (f"SELECT item_name, MAX(line_total_usd / quantity) AS price_usd FROM purchases{_w(_item_filter(a, d), p)} "
            "GROUP BY item_name ORDER BY price_usd DESC LIMIT 1")


def b_itemsby(a, p, s, d):
    return (f"SELECT item_name, SUM(line_total_usd) AS total_spent_usd FROM purchases{_w(p)} GROUP BY item_name "
            "ORDER BY total_spent_usd DESC")


def b_receiptsby(a, p, s, d):
    return f"SELECT receipt_date, vendor, currency, total, total_usd FROM receipts{_w(p)} ORDER BY total_usd DESC"


def b_monthsby(a, p, s, d):
    return (f"SELECT date_trunc('month', receipt_date) AS month, SUM(total_usd) AS total_spent_usd FROM receipts{_w(p)} "
            "GROUP BY month ORDER BY total_spent_usd DESC")


def b_daysby(a, p, s, d):
    return (f"SELECT receipt_date, SUM(total_usd) AS total_spent_usd FROM receipts{_w(p)} GROUP BY receipt_date "
            "ORDER BY total_spent_usd DESC")


def b_dates(a, p, s, d):
    return f"SELECT receipt_date, vendor FROM receipts{_w(_shop(a, d), p)} ORDER BY receipt_date"


BUILDERS = {name[2:]: value for name, value in globals().items() if name.startswith("b_") and callable(value)}
WHAT = {  # one phrase per builder for her review file (no SQL)
    "brandtotal": "spent on the brand {a}", "brandpieces": "how many of the brand {a}", "brandtimes": "times the brand {a} was bought",
    "brandtimesspent": "times and money on the brand {a}", "brandlast": "when the brand {a} was last bought",
    "total": "total spent", "shop": "total at {a}", "item": "spent on {a}", "cat": "spent on the category {a}",
    "bycat": "spending by category", "topcats": "top {a} categories", "cats2": "each of {a}",
    "share": "share of {a} in all spending", "receipts": "number of receipts", "catreceipts": "number of {a} receipts",
    "visits": "visits to {a}", "times": "times {a} was bought", "pieces": "how many {a} (the quantity)",
    "litres": "litres of {a}", "brands": "the brands of {a} bought", "topbrand": "the brand of {a} bought most",
    "lastbrand": "brand of the latest {a}",
    "cheapbrand": "cheapest brand of {a}", "cheapshop": "every shop {a} was bought at, cheapest first",
    "history": "price of {a} every time", "latest": "latest price of {a}", "latestkilo": "latest price per kilo of {a}",
    "last": "when {a} was last bought", "sincewhen": "first time {a} was bought, and times since",
    "usual": "usual monthly spending on {a}", "usualqty": "usual monthly quantity of {a}",
    "howoften": "times a month {a} is bought", "trend": "monthly totals (trend)", "trenditem": "monthly spending on {a}",
    "trendshop": "monthly spending at {a}", "trendcat": "monthly spending on {a}", "shops": "every shop with its total",
    "shopscat": "every {a} shop with its total", "topshop": "the shop with the most spent",
    "topshopcat": "the {a} shop with the most spent", "places": "every place by visits",
    "placescat": "every {a} place by visits", "topvisited": "the most visited place", "nshops": "number of different shops",
    "boughtat": "what was bought at {a}", "list": "everything bought", "listitems": "every purchase of {a}",
    "where": "the shops {a} was bought at", "wheretop": "the shop {a} is bought at most",
    "usualat": "what is usually bought at {a}", "priciest": "the priciest of {a}", "itemsby": "items by money spent",
    "receiptsby": "receipts, biggest first", "monthsby": "months by spending", "daysby": "days by spending",
    "dates": "the dates of the visits to {a}",
}  # fmt: skip
PERIOD_WORDS = {"none": "", "tm": "this month", "lm": "last month", "m2": "the month two months ago", "tw": "this week",
                "lw": "last week", "w2": "the week two weeks ago", "l2w": "the last two weeks",
                "l2m": "the last two months", "l3m": "the last three months", "l6m": "the last six months",
                "yr": "this year", "ly": "last year"}  # fmt: skip


def gold_parts(gold: str) -> tuple[str, str, str, str]:
    parts = gold.split(";") + ["", "", ""]
    return parts[0], parts[1], parts[2] or "none", parts[3]


def _gendered_forms():
    from research.dataset.genders import Forms  # noqa: PLC0415

    # Her a10 follow-up (2026-11-26): "hedek el shaher" with no month named earlier -> "aya shaher azdak / azdik".
    return (
        Forms("CLARIFY: aya shaher azdak?", "CLARIFY: aya shaher azdik?", "CLARIFY: aya shaher bel zabt?"),
        # the last cards (2026-11-29): her three forms of the reply to an insult, and "did you mean" in the chats
        # where the user answers yes or no
        Forms("REPLY: Sorry, ma 2deret se3dak! Fi shi tene fiye se3dak fi?",
              "REPLY: Sorry, ma 2deret se3dik! Fi shi tene fiye se3dik fi?",
              "REPLY: Sorry, ma 2deret se3ed! Fi shi tene fiye se3ed fi?"),
        Forms("CLARIFY: ma la2ayt fatoura bi Shahid, 2asdak Netflix?", "CLARIFY: ma la2ayt fatoura bi Shahid, 2asdik Netflix?",
              "CLARIFY: ma la2ayt fatoura bi Shahid, ya3ne Netflix?"),
        Forms("CLARIFY: ma la2ayt fatoura bi Uber, 2asdak Bolt?", "CLARIFY: ma la2ayt fatoura bi Uber, 2asdik Bolt?",
              "CLARIFY: ma la2ayt fatoura bi Uber, ya3ne Bolt?"),
    )


def for_user(reply: str, user: int) -> str:
    """A CLARIFY / REPLY written in the man's form (the drafts' convention, as genders.py) in the user's own form: the
    woman's, or the neutral one when the gender is not given. A masculine reply with no forms is refused."""
    from research.dataset.genders import _MASCULINE  # noqa: PLC0415
    from research.dataset.users import gender_of  # noqa: PLC0415

    gender = gender_of(user)
    for forms in _gendered_forms():
        if reply == forms.man:
            return forms.of(gender)
    if gender.value != "man" and _MASCULINE.search(reply):
        raise DraftError(f"no {gender.value} form for: {reply}")
    return reply


def app_reply(gold: str) -> str:
    """The reply the app itself is asked to take. The app never knows the user's gender (reply_checks sends a man's
    form back), so a man's form is checked through the app in its neutral form; the training row keeps the man's."""
    for forms in _gendered_forms():
        if gold == forms.man:
            return forms.not_given
    return gold


def build_gold(draft: Draft) -> str:
    """The assistant's reply for the draft: its SQL (built from the user's own data), CLARIFY / REPLY text (in the
    user's gender form), or UNSUPPORTED."""
    if draft.form == "UNSUPPORTED":
        return "UNSUPPORTED"
    if draft.form in ("CLARIFY", "REPLY"):
        text = draft.gold.split(";", 1)[1].strip()
        if not text:
            raise DraftError(f"{draft.id}: empty {draft.form} text")
        return for_user(f"{draft.form}: {text}", draft.user)
    kind, arg, period, shop = gold_parts(draft.gold)
    if kind not in BUILDERS:
        raise DraftError(f"{draft.id}: unknown builder {kind!r}")
    return BUILDERS[kind](arg, period_sql(period), shop, user_data(draft.user))


def describe(draft: Draft) -> str:
    if draft.form != "SQL":
        return draft.form if draft.form == "UNSUPPORTED" else build_gold(draft)
    kind, arg, period, shop = gold_parts(draft.gold)
    what = WHAT[kind].format(a=arg.replace(",", ", ").lstrip("@") + (" items" if arg.startswith("@") else ""))
    what = "the top category" if (kind, arg) == ("topcats", "1") else what
    when = PERIOD_WORDS.get(period, period.replace("y:", ""))
    return "SQL: " + what + (f" at {shop}" if shop else "") + (f", {when}" if when else "")


# --- prepare: every draft through the app's SQL step ---


class StandIn:
    """The model: answers each question with its draft's gold (a repair prompt asks the same question again)."""

    sql_model = answer_model = "ft6-gold"

    def __init__(self, answers: dict[str, str]) -> None:
        self._answers = answers

    def write_sql(self, prompt: str) -> str:
        from research.evaluation.expected_model import question_in  # noqa: PLC0415

        return self._answers[question_in(prompt)]

    def write_answer(self, prompt: str) -> str:
        raise AssertionError("only the SQL step is run")


def _outcome(outcome, draft: Draft, gold: str) -> dict:
    from app.domain.assistant.answer import ReplyForm  # noqa: PLC0415

    first = outcome.attempts[0] if outcome.attempts else None
    problems = [a.problem for a in outcome.attempts if a.problem]
    found = {"attempts": len(outcome.attempts), "problems": problems, "rows": None, "form": None, "text": None}
    if outcome.result is not None:
        found["form"] = "SQL"
        found["rows"] = sum(1 for row in outcome.result.rows if any(v not in (None, 0) for v in row))
    elif outcome.reply is not None:
        found["form"] = "UNSUPPORTED" if outcome.reply.form is ReplyForm.UNSUPPORTED else outcome.reply.form.value.upper()
        found["text"] = outcome.reply.text
    passed = (first is not None and first.problem is None and len(outcome.attempts) == 1 and found["form"] == draft.form)
    if draft.form == "SQL":
        passed = passed and bool(found["rows"])
    elif draft.form in ("CLARIFY", "REPLY"):
        passed = passed and f"{draft.form}: {found['text']}" == gold
    found["passed"] = passed
    return found


def prepare(drafts: list[Draft] | None = None, jobs_file: Path = JOBS_FILE) -> list[dict]:
    drafts = read_drafts() if drafts is None else drafts
    settings = build.load_settings()
    if not settings.readonly_database_url:
        raise ValueError("Prepare requires the configured read-only database role")
    from research.dataset.users import remove_user, seed_user  # noqa: PLC0415

    jobs = []
    by_user = defaultdict(list)
    for draft in drafts:
        by_user[draft.user].append(draft)
    for number, mine in sorted(by_user.items()):
        data = user_data(number)
        golds = {}
        for draft in mine:
            try:
                golds[draft.id] = build_gold(draft)
            except DraftError as exc:
                golds[draft.id] = None
                jobs.append({**asdict(draft), "gold_reply": None, "names": None, "today": data.today.isoformat(),
                             "outcome": {"passed": False, "problems": [str(exc)]}})  # fmt: skip
        answers = {d.question: app_reply(golds[d.id]) for d in mine if golds[d.id] is not None}
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, StandIn(answers), data.today, Path(storage))
            user_id = seed_user(services, data.user)
            try:
                names = services.assistant.prompt_names(user_id)
                for draft in (d for d in mine if golds[d.id] is not None):
                    outcome = services.assistant.run_question(user_id, draft.question, ())
                    checked = app_reply(golds[draft.id])
                    jobs.append({**asdict(draft), "gold_reply": golds[draft.id], "names": asdict(names),
                                 "today": data.today.isoformat(), "outcome": _outcome(outcome, draft, checked),
                                 **({"checked_reply": checked} if checked != golds[draft.id] else {})})
            finally:
                remove_user(services, user_id)
    order = {d.id: i for i, d in enumerate(drafts)}
    jobs.sort(key=lambda j: order[j["id"]])
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False, default=str) + "\n" for j in jobs), encoding="utf-8")
    return jobs


def read_jobs(path: Path = JOBS_FILE) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


# --- checks on the wording ---

_DIGITS = re.compile(r"\d")
WOMAN_SPEAKER = ("def3a", "defaa", "7esa", "7ase", "hase", "hesa", "meshtreye", "meshtriye")
MAN_SPEAKER = ("defe3", "7eses", "heses", "hases", "hasis", "meshtere", "meshteri")


def _has(text: str, word: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", text.lower()) is not None


# "jem3at" in a question: "its fine not too much tho ... wouldnt mind a few examples of it" (her, 2026-11-29,
# reports/ft6_new_shapes_review.md; her weeks lines in ft6_final_batch_review.md part 5 have one). Replies keep jema3.
QUESTION_ALLOWED = frozenset({"jem3at"})


def rejected(question: str) -> list[str]:
    """Her rejected spellings in a question (the ft6 parts' check)."""
    return [word for word in REJECTED if word not in QUESTION_ALLOWED and _has(question, word)]


def speaker_problems(draft: Draft) -> list[str]:
    """An "I" word in the other gender's form (a man never says def3a; a user whose gender is not given says neither)."""
    from research.dataset.users import gender_of  # noqa: PLC0415

    gender = gender_of(draft.user).value
    wrong = (MAN_SPEAKER if gender == "woman" else WOMAN_SPEAKER if gender == "man" else WOMAN_SPEAKER + MAN_SPEAKER)
    return [word for word in wrong if _has(draft.question, word)]


@cache
def test_questions() -> tuple[str, ...]:
    """Every question of every test set: the ft5 sets, ft5_extra, checks_cases, the C3 sets and the older sets (every
    "question" or "seed" string in research/evaluation/data/*.json)."""
    from research.evaluation.ft5_sets import question_texts  # noqa: PLC0415

    found = list(question_texts())

    def walk(value) -> None:
        if isinstance(value, dict):
            for key, inner in value.items():
                if key in ("question", "seed") and isinstance(inner, str):
                    found.append(inner)
                else:
                    walk(inner)
        elif isinstance(value, list):
            for inner in value:
                walk(inner)

    for path in sorted(EVALUATION_DATA.glob("*.json")):
        walk(json.loads(path.read_text(encoding="utf-8")))
    return tuple(dict.fromkeys(q for q in found if q.strip()))


def test_copies(questions: list[str]) -> dict[str, list[str]]:
    """Draft questions that copy a test question: exact or 8 words in a row (ft5_leak.leaks), spelling only
    (near_copies), or near-duplicate (checks.near_duplicate, as every batch's replay drops them)."""
    from research.dataset.checks import near_duplicate  # noqa: PLC0415
    from research.evaluation.ft5_leak import leaks, near_copies  # noqa: PLC0415

    tests = test_questions()
    found: dict[str, list[str]] = {}
    for question in questions:  # leaks() is written the other way round: is a test question in "training"?
        why = [f"leak: {hit}" for hit in leaks(tests, [question])]
        why += [f"spelling copy: {hit}" for hit in near_copies(tests, [question])]
        if (hit := near_duplicate(question, tests)) is not None:
            why.append(f"near-duplicate: {hit}")
        if why:
            found[question] = why
    return found


# --- audits (plan section B) ---


def answer_form(reply: str) -> str:
    reply = reply.strip()
    for form in ("CLARIFY", "REPLY", "UNSUPPORTED"):
        if reply.startswith(form):
            return form
    return "SQL"


def mix_questions(path: Path = MIX_TRAIN) -> list[tuple[str, str]]:
    """(question, answer form) of every SQL-step example of the mix (answer-step rows left out)."""
    from research.dataset.rerender import read_prompt  # noqa: PLC0415

    found = []
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            row = json.loads(line)
            if row["labels"].get("kind") == "answer" or row["labels"].get("repair"):  # repair rows: the app's retry
                continue
            found.append((read_prompt(row["messages"][0]["content"]).question, answer_form(row["messages"][-1]["content"])))
    return found


def skew(pairs: list[tuple[str, str]], words: tuple[str, ...]) -> dict[str, Counter]:
    counts = {word: Counter() for word in words}
    for question, form in pairs:
        for word in words:
            if _has(question, word):
                counts[word][form] += 1
    return counts


def skewed(counts: dict[str, Counter]) -> dict[str, tuple[str, float, int]]:
    found = {}
    for word, by_form in counts.items():
        total = sum(by_form.values())
        if total >= SKEW_LEAST:
            form, most = by_form.most_common(1)[0]
            if most / total > SKEW:
                found[word] = (form, round(most / total, 2), total)
    return found


def copies(questions: list[str]) -> dict[str, int]:
    from research.evaluation.ft5_leak import normal  # noqa: PLC0415

    counted = Counter(normal(q) for q in questions)
    return {q: n for q, n in counted.items() if n > MOST_COPIES}


# The spellings the audit counts: every word the drafts teach, in the spellings they use.
AUDIT_WORDS = (
    "ma7allet", "ma7alet", "mahallet", "mahalet", "lezem", "benzine", "dekhan", "3adad", "naw3", "anwa3", "shahrein",
    "shahrain", "shahren", "shahreyn", "jem3ten", "jem3tein", "jeme3tain", "jeme3ten", "jeme3tein", "jem3tain", "tyeb",
    "tayeb", "tyb", "eshtri", "eshtere", "eshteri", "2eshtere", "beshtre", "shtrit", "shtarayt", "wa2ef", "wa2if", "kif",
    "roz", "ruz", "rez", "zyarate", "zyarat", "zyara", "ziara", "zawrate", "zawra", "rattib", "ratib", "rateble",
    "rattible", "categoryen", "2 categories", "tnain categories", "tnayn categories", "tetloble", "akel barra",
    "akel bara", "tandif", "tondif", "mawed el tandif", "kamiye", "kamiyet", "et2akad", "category", "e7jezle",
    "7jezle", "hjezle", "te7jezle", "dfa3le", "tedfa3le", "7awelle", "t7awel", "zakerne", "tzakerne", "eb3atle", "b3atle",
    "7awele", "de2 la", "tetesel", "totosil", "tosil", "ettesel", "tettesel", "book", "pay", "transfer", "remind", "send",
    "call",
)  # fmt: skip
NEVER = ("zawrate", "zawra", "categoryen", "defe3t")  # her rulings (farouj / farrouj both right; defe3, not defe3t)
# Her round-2 rulings (2026-11-26): book = 7jezle / hjezle, pay = dfa3le, call = de2 la / tetesel / totosil / tosil bi,
# rent = ajar. "can you e7jezle" (q05) she left as it is, so e7jezle is wrong only without it.
WRONG_REQUEST_FORMS = ("edfa3le", "ehjezle", "ettesel", "tettesel", "ijar")


def wrong_request_forms(question: str) -> list[str]:
    found = [word for word in WRONG_REQUEST_FORMS if _has(question, word)]
    if _has(re.sub(r"can you e7jezle", "", question.lower()), "e7jezle"):
        found.append("e7jezle")
    return found


def audit(drafts: list[Draft] | None = None, mix: list[tuple[str, str]] | None = None) -> dict:
    drafts = read_drafts() if drafts is None else drafts
    mine = [(d.question, d.form) for d in drafts]
    mix = mix_questions() if mix is None else mix
    before, alone, after = skew(mix, AUDIT_WORDS), skew(mine, AUDIT_WORDS), skew(mix + mine, AUDIT_WORDS)
    readings = defaultdict(lambda: defaultdict(int))
    for draft in drafts:
        readings[draft.words[0]][draft.reading] += 1
    return {
        "copies in the drafts": copies([d.question for d in drafts]),
        "copies in drafts + mix (drafts' sentences)": {q: n for q, n in copies([q for q, _ in mix + mine]).items()
                                                       if q in {d.question.lower() for d in drafts}},
        "skewed in the drafts": skewed(alone),
        "skewed in the mix before": skewed(before),
        "skewed in the mix + drafts": skewed(after),
        "counts": {w: {"mix": dict(before[w]), "drafts": dict(alone[w]), "after": dict(after[w])} for w in AUDIT_WORDS},
        "readings": {w: dict(r) for w, r in readings.items()},
    }


# --- her review file ---


_REVIEW_LINE = re.compile(r"- (?:⚠ )?`([^`]+)` (.*?)(?: -> (.*))?$")


def her_round(path: Path = LAST_REVIEW) -> dict[str, dict[str, list[str]]]:
    """Her edited review file: id -> the questions as she left them (a line can be there twice, flagged and under its
    word, edited differently) and what the assistant did there ("does", with any note she added after it)."""
    found: dict[str, dict[str, list[str]]] = {}
    if not path.exists():
        return found
    for line in path.read_text(encoding="utf-8").splitlines():
        if (hit := _REVIEW_LINE.match(line.rstrip())) is not None:
            ident, question, does = hit.groups()
            seen = found.setdefault(ident, {"questions": [], "does": []})
            seen["questions"].append(question.strip())
            if does:
                seen["does"].append(does.strip())
    return found


def approved_before(review_path: Path = LAST_REVIEW, drafts_path: Path = LAST_DRAFTS) -> dict[str, dict]:
    """What she approved last round: each line her review file showed, as she left it (her_round), and each line it
    listed by id only (approved earlier and unchanged then), as the drafts she saw had it."""
    found = her_round(review_path)
    earlier = read_drafts(drafts_path) if drafts_path.exists() else []
    for draft in earlier:
        if draft.id not in found:
            found[draft.id] = {"questions": [draft.question], "does": [describe(draft)]}
    return found


def unchanged(draft: Draft, before: dict[str, dict[str, list[str]]]) -> bool:
    """She approved this line as it is now: its wording is one she left, and its answer is the one she saw."""
    seen = before.get(draft.id)
    if seen is None or draft.question not in seen["questions"]:
        return False
    what = describe(draft)
    return any(does == what or does.startswith(what + " ") for does in seen["does"])


def review(jobs: list[dict] | None = None, path: Path = REVIEW_FILE, before: dict | None = None,
           drafts: list[Draft] | None = None, title: str | None = None, earlier: list[Draft] | None = None) -> str:
    """Her review file: first the lines that are new or changed since her last review (⚠ ones first, with why), then
    the ids she already approved as they are, and the ids dropped since. Another ft6 part passes its own drafts, title,
    `before` (empty for its first review) and `earlier` (the drafts she saw last time)."""
    drafts = read_drafts() if drafts is None else drafts
    before = approved_before() if before is None else before
    jobs = {j["id"]: j for j in (read_jobs() if jobs is None else jobs)}
    copied = test_copies([d.question for d in drafts])
    flagged, changed, kept = [], [], []
    for draft in drafts:
        why = [draft.flag] if draft.flag else []
        job = jobs.get(draft.id)
        if job is None or not job["outcome"]["passed"]:
            why.append("the app sent the gold back: " + "; ".join(job["outcome"]["problems"] if job else ["not run"]))
        why += [f"rejected spelling {w}" for w in rejected(draft.question)]
        why += [f"speaker form {w}" for w in speaker_problems(draft)]
        why += [f"a form she ruled wrong: {w}" for w in wrong_request_forms(draft.question)]
        why += copied.get(draft.question, [])
        if why:
            flagged.append((draft, why))
        elif unchanged(draft, before):
            kept.append(draft)
        else:
            changed.append(draft)

    def was(draft: Draft) -> str:
        seen = before.get(draft.id)
        if seen is None:
            return "  (new)"
        if seen["does"] and not any(d.startswith(describe(draft)) for d in seen["does"]):
            return f"  (round {ROUND - 1}: {seen['does'][0]})"
        return ""

    lines = [title or f"# Fine-tune 6, batch 1, round {ROUND}: words with two meanings, and thin words", "",
             *(["Only the lines that are new or changed since your last review (your edits, the other forms of your",
                "slashes on their own lines, rewritten lines)."] if before else ["Every line is new."]),
             "Each line: the question -> what the assistant does (for SQL, what the query gives). Name only the wrong",
             "lines (silence = approved).", ""]
    lines += ["## ⚠ Flagged", ""]
    lines += [f"- ⚠ `{d.id}` {d.question} -> {describe(d)}{was(d)}  \n  why: {'; '.join(w)}" for d, w in flagged] or [
        "(none)"]
    groups: dict[str, dict[str, list[Draft]]] = defaultdict(lambda: defaultdict(list))
    for draft in changed:  # each word once, its readings in the order they first come
        groups[draft.words[0]][draft.reading].append(draft)
    lines += ["", "## New or changed"]
    for word, readings in groups.items():
        lines += ["", f"### {word}"]
        for reading, mine in readings.items():
            lines += ["", f"**{reading}**", ""]
            lines += [f"- `{d.id}` {d.question} -> {describe(d)}{was(d)}" for d in mine]
    if earlier is None:
        earlier = read_drafts(LAST_DRAFTS) if LAST_DRAFTS.exists() else []
    dropped = [d.id for d in earlier if d.id not in {d.id for d in drafts}]
    if before or earlier:  # a first review has nothing approved or dropped yet
        lines += ["", f"## Approved before, unchanged ({len(kept)} lines)", "", ", ".join(d.id for d in kept) or "(none)"]
        lines += ["", f"## Dropped since round {ROUND - 1} ({len(dropped)})", "", ", ".join(dropped) or "(none)"]
    text = "\n".join(lines) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text


# --- replay: only her reviewed versions ---


SPEC_PREFIX = "ft6-"  # every replayed line is one she reviewed (history.py: reviewed specs by prefix)
PERIOD_LABELS = {"none": "none", "tm": "this_month", "lm": "last_month", "m2": "two_months_ago", "tw": "this_week",
                 "lw": "last_week", "w2": "two_weeks_ago", "l2w": "last_2_weeks", "l2m": "last_2_months",
                 "l3m": "last_3_months", "l6m": "last_6_months", "yr": "this_year", "ly": "last_year"}  # fmt: skip


def history_labels(job: dict, question: str) -> tuple[str, str]:
    """The template and period labels history.py reads (mix.build_mix). A question back for "hal fatra" is its C4 (a
    vague period: never given earlier exchanges, never one itself); "hedek el shaher" with nothing earlier is its C3
    (refers back to nothing: the same). An SQL line's period is its gold's, "none" when it names none (so it never
    follows a question with a period); other lines have none."""
    if job["gold_reply"].startswith("CLARIFY") and (_has(question, "hal fatra") or _has(question, "ekher fatra")):
        return "C4", "hal fatra"
    if job["reading"] == "that month, nothing earlier":
        return "C3", "none"
    period = gold_parts(job["gold"])[2] if answer_form(job["gold_reply"]) == "SQL" else "none"
    return f"W6-{job['words'][0]}", PERIOD_LABELS.get(period, period.replace(":", "_"))


def examples(jobs: list[dict], reviewed: dict[str, str | None], spec_prefix: str = SPEC_PREFIX) -> list[dict]:
    from app.domain.assistant.prompt import UserNames, build_prompt  # noqa: PLC0415

    from research.dataset.users import gender_of  # noqa: PLC0415

    by_id = {j["id"]: j for j in jobs}
    unknown = {ident for ident, question in reviewed.items() if question is not None} - set(by_id)
    if unknown:  # a dropped id (null) need not be in the jobs any more
        raise DraftError(f"reviewed ids not in the jobs: {sorted(unknown)[:5]}")
    out = []
    for ident, question in reviewed.items():
        if question is None:
            continue
        job = by_id[ident]
        if not job["outcome"]["passed"]:
            raise DraftError(f"{ident}: its gold did not pass the app")
        if question != job["question"]:
            raise DraftError(f"{ident}: the question changed after the app check: prepare again")
        if rejected(question):
            raise DraftError(f"{ident}: rejected spelling {rejected(question)}")
        prompt = build_prompt(question, UserNames(**job["names"]), date.fromisoformat(job["today"]), (),
                              gender=gender_of(job["user"]))  # fmt: skip
        template, period = history_labels(job, question)
        labels = {"part": "ft6_words", "template": template, "kind": job["gold_reply"] and answer_form(
            job["gold_reply"]).lower(), "period": period, "word": job["words"][0], "words": job["words"],
                  "reading": job["reading"], "language": LANGUAGES[job["language"]], "user": job["user"],
                  "split": "validation" if job["user"] in VALIDATION else "train", "spec": spec_prefix + ident,
                  "result_rows": job["outcome"]["rows"]}  # fmt: skip
        out.append({"messages": [{"role": "user", "content": prompt},
                                 {"role": "assistant", "content": job["gold_reply"]}], "labels": labels})
    return out


def replay(reviewed_file: Path = REVIEWED, jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR, name: str = "words",
           spec_prefix: str = SPEC_PREFIX) -> dict:
    """Her reviewed lines -> data/ft6/<name>_{train,validation}.jsonl. Another ft6 part passes its own files, name and
    spec prefix (each part's ids are its own, so its specs must not meet batch 1's)."""
    jobs = read_jobs(jobs_file)
    reviewed = json.loads(reviewed_file.read_text(encoding="utf-8"))
    found = examples(jobs, reviewed, spec_prefix)
    copied = test_copies([question for question in reviewed.values() if question is not None])
    if copied:
        raise DraftError(f"test copies: {list(copied)[:3]}")
    out = {"train": [], "validation": []}
    for example in found:
        out[example["labels"]["split"]].append(example)
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"{name}_{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                      encoding="utf-8")  # fmt: skip
    return {split: len(rows) for split, rows in out.items()}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--review", "--audit", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.prepare:
        jobs = prepare()
        failed = [j for j in jobs if not j["outcome"]["passed"]]
        print(len(jobs), "drafts;", len(failed), "not passed")
        for job in failed:
            print(" ", job["id"], job["question"], "->", job["outcome"])
    elif args.review:
        review()
        print("written", REVIEW_FILE)
    elif args.audit:
        print(json.dumps(audit(), ensure_ascii=False, indent=1))
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
