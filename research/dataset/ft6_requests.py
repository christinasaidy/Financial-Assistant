"""Fine-tune 6, review batch 2: what went wrong in her own chat (plan documentation/research_critique/PLAN_2026-11-25.md,
sections A1, A3 and C4; the three parts approved by her on 2026-11-26).

    python -m research.dataset.ft6_requests --prepare   # build every gold, run every draft through the app -> jobs.jsonl
    python -m research.dataset.ft6_requests --review    # -> reports/ft6_batch2_review.md (flagged lines first)
    python -m research.dataset.ft6_requests --audit     # copies, skew, the Scan / Receipts line on the drafts and the mix
    python -m research.dataset.ft6_requests --replay    # her reviewed lines -> data/ft6/requests_{train,validation}.jsonl

The three parts:
1. receipts: "add / scan / edit / delete a receipt for me" -> UNSUPPORTED (the app adds the Scan or Receipts line,
   app_messages.receipt_screen); with a spending question too, the question is answered and the app adds the line
   under the answer; "mn honik" with no shop named = the new receipt -> UNSUPPORTED. Contrast lines use the same
   verbs as questions ("kam fatoura sajalet") and get no line.
2. two: two questions in one message, answered by ONE query:
   - the same rows answer both (a count and a total of one shop): one SELECT. A total and the items of one shop are
     NOT the same rows (an outside review, 2026-11-28: purchase lines leave out 'Tax, discounts & rounding' and
     receipts with no lines), so they are a UNION: part "total" from receipts, part "items" from purchases;
   - otherwise a UNION ALL with a `part` column first (answer.PART_COLUMN): which question each row answers, so the
     app totals each part on its own. Every branch has the same columns (receipt_date, item_name, currency, times,
     amount, amount_usd: the ones either part needs, NULL where a part has none); a part listing purchases adds
     ORDER BY part, receipt_date. A period named once is both parts' period ("carried over", plan C4).
3. price: the priciest or cheapest item at one shop (prompt.py's per-unit rule with a vendor filter) and what was paid
   for one item at one shop (the latest price; "usually" = the average and range; "kilo" = per kilo), with the
   never-went-there and never-bought-it question backs.

The drafts (raw/ft6/batch2/drafts.txt) are hand-written, one per line:
    id | part | shape | screen | user | language | gold | question [| ⚠ why]
- screen: the line the app must add under the reply: scan, receipts or - (none);
- gold: as ft6_words ("unsupported", "clarify;<text>", "<builder>;<arg>;<period>;<shop>"), with this module's builders
  too; a two-part UNION is "two;<kind>:<name>/<kind>:<name>;<period>" (a part may add its own "@<period>").
Prepare, review and replay work as ft6_words (its helpers are imported, not copied): every gold goes through the app's
own SQL step with a stand-in model, the user is always removed, and replay reads only her reviewed versions.
"""

import argparse
import json
import re
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from app.domain.assistant.answer import PART_COLUMN

from research.dataset import build
from research.dataset import ft6_chats as chats
from research.dataset import ft6_words as w
from research.dataset import templates as t

RAW_DIR = build.RAW_DIR / "ft6" / "batch2"
DRAFTS = RAW_DIR / "drafts.txt"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
DATA_DIR = build.DATA_DIR / "ft6"
REVIEW_FILE = Path(__file__).resolve().parents[2] / "reports" / "ft6_batch2_review.md"
ROUND1 = RAW_DIR / "review_round1_her_edits.md"  # her round-1 review file as she edited it (2026-11-26), kept as it is
DRAFTS_ROUND1 = RAW_DIR / "drafts_round1.txt"  # the drafts she reviewed in round 1
# Forms she replaced in every line of round 1 (2026-11-26): em7e -> m7i / lghi (delete), tfe7 -> tefe7 (apples);
# and 7otle, which she called wrong (2026-11-26: "put it for me" is 7otele / 7otoli / hoteli); ghili (it is "ghele").
WRONG = ("em7e", "tfe7", "7otle", "ghili")
CHAT_SPEC_PREFIX = "ft6-ch-b2-"  # a follow-up with its own earlier turn: history.py's written chats ("ft6-ch-")
ROUND2 = RAW_DIR / "review_round2_her_edits.md"  # her round-2 file (2026-11-26): no edits, all 30 lines approved
DRAFTS_ROUND2 = RAW_DIR / "drafts_round2.txt"  # the drafts she had approved after round 2 (parts 1-3)
APPROVED_DRAFTS = RAW_DIR / "drafts_approved.txt"  # every line she has approved, as locked in reviewed.json (round 3)
SPEC_PREFIX = "ft6-b2-"  # history.py reads every "ft6-" spec as reviewed; "b2-" keeps batch 2's ids apart from batch 1's
PARTS = ("receipts", "two", "price", "price2", "topn", "topn2")
TOPN_REVIEW_FILE = Path(__file__).resolve().parents[2] / "reports" / "ft6_topn_review.md"  # part 5 (2026-11-27)
PART_REVIEW_FILES = {"topn": TOPN_REVIEW_FILE,
                     "topn2": Path(__file__).resolve().parents[2] / "reports" / "ft6_topn2_review.md"}  # part 6 (2026-11-28)
SCREENS = ("scan", "receipts", "-")
PART_TITLES = {"receipts": "Receipt requests (add, scan, edit, delete)", "two": "Two questions in one message",
               "price": "The priciest or cheapest item at one shop, and one item's price at one shop",
               "price2": "Prices at shops 2: comparing shops, first against latest, first times, films",
               "topn": "Top N restaurants, shops and receipts, the last restaurant, the top categories",
               "topn2": "Shops and things: a year ago today, yesterday, two weeks ago, the last shop, the top items"}  # fmt: skip
PRICE = t.UNIT_PRICE


class DraftError(w.DraftError):
    """A draft line that cannot be read or built."""


@dataclass(frozen=True)
class Draft:
    id: str
    part: str
    shape: str
    screen: str
    user: int
    language: str
    gold: str
    question: str
    flag: str = ""

    @property
    def split(self) -> str:
        return "validation" if self.user in w.VALIDATION else "train"

    @property
    def form(self) -> str:
        head = self.gold.split(";", 1)[0]
        return {"unsupported": "UNSUPPORTED", "clarify": "CLARIFY", "reply": "REPLY"}.get(head, "SQL")

    @property
    def after(self) -> str | None:
        """The id of the turn this follow-up comes after ("... , after f20" in the shape), or None."""
        found = re.search(r"after (\w+)$", self.shape)
        return found.group(1) if found else None


def read_drafts(path: Path = DRAFTS) -> list[Draft]:
    found, seen = [], set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        fields = [p.strip() for p in line.split(" | ")]
        if len(fields) not in (8, 9):
            raise DraftError(f"line {number}: {len(fields)} fields: {line}")
        ident, part, shape, screen, user, language, gold, question = fields[:8]
        if ident in seen:
            raise DraftError(f"line {number}: id {ident} twice")
        if part not in PARTS or screen not in SCREENS or language not in w.LANGUAGES:
            raise DraftError(f"line {number}: part {part!r}, screen {screen!r} or language {language!r}")
        if not 1 <= int(user) <= 99:
            raise DraftError(f"line {number}: user {user} is not a training or validation user")
        seen.add(ident)
        flag = fields[8].lstrip("⚠ ").strip() if len(fields) == 9 else ""
        found.append(Draft(ident, part, shape, screen, int(user), language, gold, question, flag))
    return found


# --- the builders this batch adds (ft6_words.BUILDERS are used too) ---


def _w(*conditions: str) -> str:
    return t._where(*conditions)


def _shop(shop: str, data) -> str:
    return w._shop(shop, data)


def b_boughtspent(a, p, s, d):
    """A total and the items of one shop: the items with their USD values (the total is their column total)."""
    return (f"SELECT receipt_date, item_name, currency, line_total, line_total_usd FROM purchases{_w(_shop(a, d), p)} "
            "ORDER BY receipt_date")


def b_visitsspent(a, p, s, d):
    """How many times and how much at one shop: one SELECT per currency (as "kam fatoura w aday el m3adal")."""
    return (f"SELECT currency, COUNT(DISTINCT receipt_id) AS visits, SUM(total) AS total_spent, SUM(total_usd) AS "
            f"total_spent_usd FROM receipts{_w(_shop(a, d), p)} GROUP BY currency")


def b_timesspent(a, p, s, d):
    return (f"SELECT currency, COUNT(DISTINCT receipt_id) AS times, SUM(line_total) AS total_spent, SUM(line_total_usd) "
            f"AS total_spent_usd FROM purchases{_w(w._item_filter(a, d), _shop(s, d) if s else '', p)} GROUP BY currency")


def b_lastreceipt(a, p, s, d):
    """ "My last receipt (from <shop>)" (ekher fatoura): the latest one, with its date, vendor and total."""
    return (f"SELECT receipt_date, vendor, currency, total, total_usd FROM receipts{_w(_shop(a, d) if a else '', p)} "
            "ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")


# --- part 5, top N (2026-11-27): one shape per kind, prompt.py's rules; a LIMIT never cuts a tie (checked by prepare) ---


def b_toprest(a, p, s, d):
    """ "Top N restaurants I went to": the vendors of Dining spending by visits, N of them (1 for "the most")."""
    return w.b_placescat("Dining", p, s, d) + f" LIMIT {int(a)}"


def b_topshops(a, p, s, d):
    """ "The N places I went to most": every vendor by visits (bills and subscriptions left out), N of them."""
    return w.b_places(a, p, s, d) + f" LIMIT {int(a)}"


def b_topreceipts(a, p, s, d):
    """ "Top N receipts": the receipts with the highest total_usd, with their date, vendor and total."""
    return w.b_receiptsby(a, p, s, d) + f" LIMIT {int(a)}"


def b_receiptlist(a, p, s, d):
    """ "List my receipts": every receipt with its date, vendor and total, by date (the list side of top N)."""
    return f"SELECT receipt_date, vendor, currency, total, total_usd FROM receipts{_w(p)} ORDER BY receipt_date"


def b_topitems(a, p, s, d):
    """ "Top N items (ghrad)": the items by their USD total, most first, N of them (prompt.py's items rule)."""
    return w.b_itemsby(a, p, s, d) + f" LIMIT {int(a)}"


def b_lastshop(a, p, s, d):
    """ "The last shop I went to": the latest receipt that is a visit (bills and subscriptions left out)."""
    return (f"SELECT receipt_date, vendor, currency, total, total_usd FROM receipts WHERE receipt_id IN (SELECT "
            f"receipt_id FROM category_spending WHERE {w._not_bills(d)}){' AND ' + p if p else ''} ORDER BY "
            "receipt_date DESC, receipt_id DESC LIMIT 1")


def b_lastrest(a, p, s, d):
    """ "The last restaurant I went to": the latest receipt with Dining spending, with its date, vendor and total."""
    return (f"SELECT receipt_date, vendor, currency, total, total_usd FROM receipts WHERE receipt_id IN (SELECT "
            f"receipt_id FROM category_spending WHERE category = 'Dining'){' AND ' + p if p else ''} ORDER BY "
            "receipt_date DESC, receipt_id DESC LIMIT 1")


def _ranked(a, p, s, d, most: bool) -> str:
    how = "MAX" if most else "MIN"
    return (f"SELECT item_name, {how}(line_total_usd / quantity) AS price_usd FROM purchases{_w(_shop(s, d), p)} "
            f"GROUP BY item_name ORDER BY price_usd {'DESC' if most else 'ASC'} LIMIT {int(a or 1)}")


def b_priciestat(a, p, s, d):
    """The priciest item(s) bought at one shop, per unit in USD; 1 when one is asked (a = how many)."""
    return _ranked(a, p, s, d, True)


def b_cheapestat(a, p, s, d):
    return _ranked(a, p, s, d, False)


def b_latestat(a, p, s, d):
    """What was paid for an item at one shop: the latest price, with its date."""
    return (f"SELECT receipt_date, vendor, currency, {PRICE} AS price, size_amount, size_unit FROM purchases"
            f"{_w(w._item_filter(a, d), _shop(s, d))} ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")


def b_kiloat(a, p, s, d):
    unit = w._unit(a, d)
    if unit not in ("g", "ml"):
        raise DraftError(f"{a} has no size in g or ml")
    per = "kilo" if unit == "g" else "litre"
    return (f"SELECT receipt_date, vendor, currency, ROUND({PRICE} / size_amount * 1000, 2) AS price_per_{per} FROM "
            f"purchases{_w(w._item_filter(a, d), _shop(s, d), f'size_unit = {t.quoted(unit)}')} ORDER BY receipt_date "
            "DESC, receipt_id DESC LIMIT 1")


def b_usualat(a, p, s, d):
    """What is usually paid for an item at one shop: the average and the range, per currency and size."""
    return (f"SELECT currency, size_amount, size_unit, COUNT(*) AS purchase_count, ROUND(AVG({PRICE}), 2) AS "
            f"average_price, ROUND(MIN({PRICE}), 2) AS lowest_price, ROUND(MAX({PRICE}), 2) AS highest_price FROM "
            f"purchases{_w(w._item_filter(a, d), _shop(s, d) if s else '', p)} GROUP BY currency, size_amount, size_unit")


# --- two questions in one query: a UNION ALL with a `part` column (answer.PART_COLUMN) ---

COLUMNS = ("receipt_date", "item_name", "currency", "times", "amount", "amount_usd")  # every branch, in this order
_SAME_NAME = {"total": "total", "item": "spent", "cat": "spent", "visits": "visits", "times": "times",
              "bought": "items", "count": "receipts"}  # fmt: skip


@dataclass(frozen=True)
class Part:
    kind: str  # total, item, cat, visits, times, bought, count
    name: str  # the shop, item or category ("" for all spending or all receipts)
    period: str  # a key of ft6_words.PERIODS

    def view_and_filter(self, data) -> tuple[str, str]:
        if self.kind in ("total", "visits", "count"):
            return "receipts", _shop(self.name, data) if self.name else ""
        if self.kind == "cat":
            return "category_spending", f"category = {t.quoted(self.name)}"
        if self.kind in ("item", "times"):
            return "purchases", w._item_filter(self.name, data)
        if self.kind == "bought":
            return "purchases", _shop(self.name, data)
        raise DraftError(f"unknown part kind {self.kind!r}")

    def values(self) -> dict[str, str]:
        if self.kind in ("total", "item", "cat"):
            plain = {"total": "total", "item": "line_total", "cat": "amount"}[self.kind]
            return {"currency": "currency", "amount": f"SUM({plain})", "amount_usd": f"SUM({plain}_usd)"}
        if self.kind in ("visits", "times"):
            return {"times": "COUNT(DISTINCT receipt_id)"}
        if self.kind == "count":
            return {"times": "COUNT(*)"}
        return {"receipt_date": "receipt_date", "item_name": "item_name", "currency": "currency",
                "amount": "line_total", "amount_usd": "line_total_usd"}  # fmt: skip


def read_parts(arg: str, period: str) -> list[Part]:
    found = []
    for spec in arg.split("/"):
        kind, _, rest = spec.partition(":")
        name, _, own = rest.partition("@")
        found.append(Part(kind.strip(), name.strip(), own.strip() or period))
    if len(found) != 2:
        raise DraftError(f"a two-part gold needs two parts: {arg!r}")
    return found


def labels(parts: list[Part]) -> list[str]:
    """Each part's label: the name it is about ('all spending' / 'receipts' when it names none); two parts about the
    same name are told apart by what they give (spent, visits, items)."""
    names = [p.name or ("receipts" if p.kind == "count" else "all spending") for p in parts]
    if names[0].lower() == names[1].lower():
        names = [_SAME_NAME[p.kind] for p in parts]
    if names[0] == names[1]:
        raise DraftError(f"two parts with the same label {names[0]!r}")
    return names


def two_part_sql(parts: list[Part], data) -> str:
    used = [c for c in COLUMNS if any(c in p.values() for p in parts)]
    branches = []
    for part, label in zip(parts, labels(parts)):
        view, condition = part.view_and_filter(data)
        values = part.values()
        selected = ", ".join([f"{t.quoted(label)} AS part"] + [f"{values.get(c, 'NULL')} AS {c}" for c in used])
        grouped = " GROUP BY currency" if "currency" in values and part.kind != "bought" else ""
        branches.append(f"SELECT {selected} FROM {view}{_w(condition, w.period_sql(part.period))}{grouped}")
    order = " ORDER BY part, receipt_date" if any(p.kind == "bought" for p in parts) else ""
    return " UNION ALL ".join(branches) + order


# --- part 4, prices at shops 2 (her new questions, 2026-11-26) ---


def _per_size(unit: str | None) -> tuple[str, str, str]:
    """prompt.py's compare rule: per 100 g / 100 ml, per piece for sizes in pcs, by unit price for lines with no size;
    only lines with that one size unit. Returns the price, the condition on the size and the column name."""
    if unit in ("g", "ml"):
        return f"{PRICE} / size_amount * 100", f"size_unit = {t.quoted(unit)}", "average_price_per_100"
    if unit == "pcs":
        return f"{PRICE} / size_amount", "size_unit = 'pcs'", "average_price_per_piece"
    return PRICE, "size_amount IS NULL", "average_price"


def _shops_in(shops: str, data) -> str:
    names = [name.strip() for name in shops.split(",") if name.strip()]
    for name in names:
        _shop(name, data)
    return "vendor IN (" + ", ".join(t.quoted(n) for n in names) + ")" if len(names) > 1 else _shop(names[0], data)


def b_compare(a, p, s, d):
    """ "2arenle se3er X bi Y": X at every shop it was bought at (with s = "A,B": at those two), per size, cheapest first,
    with the number of purchases each figure is based on, per currency."""
    price, basis, name = _per_size(w._unit(a, d))
    shops = _shops_in(s, d) if "," in s else ""
    if s and "," not in s and s not in {r.shop for r, line in d.lines if line.item in w._items(a, d)}:
        raise DraftError(f"{a} was never bought at {s}")
    return (f"SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG({price}), 2) AS {name} FROM purchases"
            f"{_w(w._item_filter(a, d), basis, shops, p)} GROUP BY vendor, currency ORDER BY {name}, vendor")


def b_firstlatest(a, p, s, d):
    """The item's price at its first purchase (at the shop, if named; in the period, if named) against its latest, in
    the latest one's currency (per kilo or litre when it has a size in g or ml), with both dates, the difference and
    the percent change. "aday tghayar se3er X" is this too (her ruling, 2026-11-26); "ghele X?" is not (b_ghele)."""
    unit = w._unit(a, d)
    shop = _shop(s, d) if s else ""
    where = _w(w._item_filter(a, d), shop, p)
    latest_currency = f"(SELECT currency FROM purchases{where} ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1)"
    if unit in ("g", "ml"):
        price, per = f"{PRICE} / size_amount * 1000", "_per_kilo" if unit == "g" else "_per_litre"
        kept = _w(w._item_filter(a, d), shop, f"size_unit = {t.quoted(unit)}", f"currency = {latest_currency}", p)
    else:
        price, per = PRICE, ""
        kept = _w(w._item_filter(a, d), shop, f"currency = {latest_currency}", p)
    one = f"SELECT receipt_date, currency, {price} AS price FROM purchases{kept} ORDER BY receipt_date{{}}, receipt_id{{}} LIMIT 1"
    first, latest = one.format("", ""), one.format(" DESC", " DESC")
    return (f"SELECT first_buy.receipt_date AS first_date, ROUND(first_buy.price, 2) AS first_price{per}, "
            f"latest_buy.receipt_date AS latest_date, ROUND(latest_buy.price, 2) AS latest_price{per}, "
            f"latest_buy.currency, ROUND(latest_buy.price - first_buy.price, 2) AS difference, "
            f"ROUND(100.0 * (latest_buy.price - first_buy.price) / first_buy.price, 1) AS percent_change "
            f"FROM ({first}) AS first_buy CROSS JOIN ({latest}) AS latest_buy")


def b_ghele(a, p, s, d):
    """ "ghele (se3er) el X?" (did it get more expensive): the latest purchase against the one before it, in the latest
    one's currency, per kilo or litre when it has a size in g or ml (the mix's shape, prompt.py's price-change rule)."""
    unit = w._unit(a, d)
    latest_currency = (f"(SELECT currency FROM purchases{_w(w._item_filter(a, d), p)} ORDER BY receipt_date DESC, "
                       "receipt_id DESC LIMIT 1)")
    if unit in ("g", "ml"):
        price = f"{PRICE} / size_amount * 1000"
        kept = _w(w._item_filter(a, d), f"size_unit = {t.quoted(unit)}", f"currency = {latest_currency}", p)
    else:
        price, kept = PRICE, _w(w._item_filter(a, d), f"currency = {latest_currency}", p)
    one = (f"(SELECT receipt_date, currency, {price} AS price FROM purchases{kept} ORDER BY receipt_date DESC, "
           "receipt_id DESC LIMIT 1{})")
    return ("SELECT latest.currency, latest.receipt_date AS latest_date, ROUND(latest.price, 2) AS latest_price, "
            "previous.receipt_date AS previous_date, ROUND(previous.price, 2) AS previous_price, "
            "ROUND((latest.price - previous.price) / NULLIF(previous.price, 0) * 100, 1) AS percent_change "
            f"FROM {one.format('')} AS latest, {one.format(' OFFSET 1')} AS previous")


def b_firstbought(a, p, s, d):
    """ "aymata awal mara reht aal cine": the first purchase of the item (the cinema ticket) with its date and place."""
    return (f"SELECT receipt_date, vendor FROM purchases{_w(w._item_filter(a, d))} ORDER BY receipt_date, receipt_id "
            "LIMIT 1")


def b_firstvisit(a, p, s, d):
    """ "When did I first go to <shop>": MIN(receipt_date), and the visits since (prompt.py's rule)."""
    return f"SELECT MIN(receipt_date) AS first_visit, COUNT(DISTINCT receipt_id) AS visits FROM receipts{_w(_shop(a, d))}"


def b_priciestlast(a, p, s, d):
    """The priciest item (per unit, in USD) on the latest receipt from the shop, with its date."""
    latest = (f"(SELECT receipt_id FROM receipts{_w(_shop(s, d))} ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1)")
    return (f"SELECT receipt_date, item_name, line_total_usd / quantity AS price_usd FROM purchases WHERE receipt_id = "
            f"{latest} ORDER BY price_usd DESC LIMIT {int(a or 1)}")


def b_pricierat(a, p, s, d):
    """ "aya gharad aam jibo aghla aand A men B": the items bought at both, per item, currency and size unit (the
    compare rule's per-size price), whose average is higher at A, with both prices, the biggest difference first."""
    first, second = [name.strip() for name in a.split(",")]
    for name in (first, second):
        _shop(name, d)
    price = (f"CASE WHEN size_unit IN ('g', 'ml') THEN {PRICE} / size_amount * 100 WHEN size_unit = 'pcs' THEN {PRICE} / "
             f"size_amount ELSE {PRICE} END")
    at = {name: f"AVG({price}) FILTER (WHERE vendor = {t.quoted(name)})" for name in (first, second)}
    column = {name: "price_at_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") for name in (first, second)}
    return (f"SELECT item_name, currency, size_unit, ROUND({at[first]}, 2) AS {column[first]}, ROUND({at[second]}, 2) AS "
            f"{column[second]} FROM purchases{_w(f'vendor IN ({t.quoted(first)}, {t.quoted(second)})', p)} GROUP BY "
            f"item_name, currency, size_unit HAVING {at[first]} > {at[second]} ORDER BY currency, {at[first]} - {at[second]} DESC")


def b_movielast(a, p, s, d):
    """ "aya movie hderet ekher mara": the latest cinema ticket as the receipt prints it (item), with date and place."""
    return (f"SELECT receipt_date, vendor, item FROM purchases{_w(w._item_filter('cinema ticket', d), p)} ORDER BY "
            "receipt_date DESC, receipt_id DESC LIMIT 1")


def b_movies(a, p, s, d):
    """ "aymata reht 3al movies w shu hdoret": every cinema ticket as printed, with its date and place, by date."""
    return (f"SELECT receipt_date, vendor, item FROM purchases{_w(w._item_filter('cinema ticket', d), p)} ORDER BY "
            "receipt_date")


BUILDERS = {**w.BUILDERS, **{name[2:]: value for name, value in globals().items()
                             if name.startswith("b_") and callable(value)}}  # fmt: skip
WHAT = {**w.WHAT, "boughtspent": "the items bought at {a} with their prices (the total is their sum)",
        "visitsspent": "visits to {a} and the total there", "timesspent": "times {a} was bought and the total on it",
        "priciestat": "the {n} priciest item{s} (per unit)", "cheapestat": "the {n} cheapest item{s} (per unit)",
        "latestat": "the latest price of {a}", "kiloat": "the latest price per kilo or litre of {a}",
        "usualat": "the usual price and range of {a}", "lastreceipt": "the latest receipt from {a}",
        "compare": "the price of {a} at every shop it was bought at, cheapest first",
        "firstlatest": "the price of {a} at its first purchase against its latest", "firstbought": "the first {a}, with the place",
        "firstvisit": "the first visit to {a}, and the visits since", "priciestlast": "the priciest item on the latest receipt",
        "pricierat": "the items that cost more at the first shop than at the second ({a})",
        "movielast": "the latest cinema ticket as the receipt prints it", "movies": "every cinema ticket as the receipt prints it",
        "ghele": "the latest price of {a} against the one before it",
        "toprest": "the top {a} restaurants by visits", "topshops": "the top {a} places by visits",
        "topreceipts": "the {a} biggest receipts", "receiptlist": "every receipt, by date",
        "lastrest": "the latest restaurant receipt, with its date and total",
        "topitems": "the top {a} items by money spent", "lastshop": "the latest shop receipt (no bills), with its date and total"}  # fmt: skip
PART_WHAT = {"total": "total spent{at}", "item": "spent on {name}", "cat": "spent on the category {name}",
             "visits": "visits to {name}", "times": "times {name} was bought", "bought": "what was bought at {name}",
             "count": "number of receipts"}  # fmt: skip


def build_gold(draft: Draft) -> str:
    if draft.form == "UNSUPPORTED":
        return "UNSUPPORTED"
    if draft.form in ("CLARIFY", "REPLY"):
        text = draft.gold.split(";", 1)[1].strip()
        if not text:
            raise DraftError(f"{draft.id}: empty {draft.form} text")
        return w.for_user(f"{draft.form}: {text}", draft.user)
    kind, arg, period, shop = w.gold_parts(draft.gold)
    data = w.user_data(draft.user)
    if kind == "two":
        return two_part_sql(read_parts(arg, period), data)
    if kind not in BUILDERS:
        raise DraftError(f"{draft.id}: unknown builder {kind!r}")
    return BUILDERS[kind](arg, period_sql(period, data.today), shop, data)


def period_sql(key: str, today: date) -> str:
    """ft6_words' periods, and two of her top-N round (2026-11-27): yesterday (mberha) and the same day a year ago
    (lyom men sene / metel el yom mn sene), written out as a date as prompt.py does for a named day."""
    if key == "yd":
        return "receipt_date = CURRENT_DATE - 1"
    if key == "yago":
        try:
            day = today.replace(year=today.year - 1)
        except ValueError:  # 29 February
            day = today.replace(year=today.year - 1, day=28)
        return f"receipt_date = '{day.isoformat()}'"
    return w.period_sql(key)


def _when(period: str) -> str:
    return {"yd": "yesterday", "yago": "the same day a year ago"}.get(period) or w.PERIOD_WORDS.get(
        period, period.replace("y:", ""))


def describe(draft: Draft) -> str:
    """What the assistant does, in words, for her review file (no SQL)."""
    if draft.form != "SQL":
        return draft.form if draft.form == "UNSUPPORTED" else build_gold(draft)
    kind, arg, period, shop = w.gold_parts(draft.gold)
    if kind == "two":
        shown = []
        for part in read_parts(arg, period):
            what = PART_WHAT[part.kind].format(name=part.name, at=f" at {part.name}" if part.name else "")
            when = _when(part.period)
            shown.append(what + (f", {when}" if when else ""))
        return "SQL, two parts: " + " + ".join(shown)
    if kind in ("toprest", "topshops", "topreceipts") and arg == "1":
        what = {"toprest": "the restaurant visited most", "topshops": "the place visited most",
                "topreceipts": "the biggest receipt"}[kind]  # fmt: skip
        when = _when(period)
        return "SQL: " + what + (f", {when}" if when else "")
    if kind == "lastreceipt" and not arg:
        return "SQL: the latest receipt, with its date, shop and total"
    number = int(arg or 1) if kind in ("priciestat", "cheapestat") else 1
    what = WHAT[kind].format(a=arg.replace(",", ", "), n="" if number == 1 else number, s="s" if number > 1 else "")
    what = re.sub(r" {2,}", " ", what)
    when = _when(period)
    return "SQL: " + what + (f" at {shop.replace(',', ' and ')}" if shop else "") + (f", {when}" if when else "")


# --- prepare: every draft through the app's SQL step ---


def screen_of(question: str) -> str:
    """The line the app adds under the reply ("scan", "receipts" or "-"), from app_messages.receipt_screen."""
    from app.domain.assistant import app_messages  # noqa: PLC0415

    line = app_messages.receipt_screen(question)
    if line is None:
        return "-"
    return "receipts" if line == app_messages.for_question(question).receipts else "scan"


def check_ties(found: dict, draft: Draft, problem_of, sql: str) -> None:
    """A top N line (part 5) is checked with the C3 tie logic; a LIMIT that cuts a tie, or changes nothing, fails it."""
    if draft.part not in ("topn", "topn2"):
        return
    tie = problem_of(sql)
    found["tie_checked"] = True
    if tie is not None:
        found["passed"] = False
        found["problems"] = found["problems"] + [tie]


def tie_problem(services, user_id: int, names, today: date, sql: str) -> str | None:
    """The C3 tie logic (research/evaluation/c3_check.tie_problem) on this user: a top-N gold must keep exactly N rows
    that no tie decides, N+1 distinct ranks at the top. Ranked by its ORDER BY keys: an output column (an alias such as
    "visits") is read from the result; any other key goes through c3_check's own ranking query."""
    import sqlglot  # noqa: PLC0415

    from app.infrastructure.sql.query_rules import SqlGlotQueryRules  # noqa: PLC0415
    from app.infrastructure.sql.sql_guard import SqlGlotGuard  # noqa: PLC0415

    from research.evaluation import c3_check  # noqa: PLC0415

    def gold(text: str):
        return services.assistant.run_query(user_id, SqlGlotQueryRules().prepare(SqlGlotGuard().check(text), names, today))

    tree = sqlglot.parse_one(sql, read="postgres")
    n, order = c3_check.limit_of(sql), tree.args.get("order")
    if n is None or order is None:
        return None
    keys = [ordered.this for ordered in order.expressions]
    if any(isinstance(key, sqlglot.exp.Column) and key.name == "receipt_id" for key in keys):
        return None  # ordered down to the receipt: no two rows rank the same ("the last X")
    aliases = [projection.alias_or_name for projection in tree.expressions]
    if not all(isinstance(key, sqlglot.exp.Column) and not key.table and key.name in aliases for key in keys):
        return c3_check.tie_problem(type("Run", (), {"gold": staticmethod(gold)}), sql)
    tree.set("limit", None)
    tree.set("offset", None)
    result = gold(tree.sql(dialect="postgres"))
    columns = list(getattr(result, "columns", aliases))
    ranks = [tuple(row[columns.index(key.name)] for key in keys) for row in result.rows]
    if len(ranks) <= n:
        return f"LIMIT {n} changes nothing: only {len(ranks)} rows without it"
    if len(set(ranks[: n + 1])) != n + 1:
        return f"LIMIT {n} cuts a tie or has one inside: ranks {ranks[: n + 1]}"
    return None


def expected_labels(draft: Draft) -> list[str]:
    kind, arg, period, _ = w.gold_parts(draft.gold)
    return labels(read_parts(arg, period)) if kind == "two" else []


def part_rows(columns, rows) -> dict[str, int]:
    """Rows with a value per part label (a SUM over nothing gives a row of NULLs: it counts as none)."""
    index = list(columns).index(PART_COLUMN)
    found: dict[str, int] = {}
    for row in rows:
        label = row[index]
        found.setdefault(label, 0)
        if any(value not in (None, 0) for i, value in enumerate(row) if i != index):
            found[label] += 1
    return found


def prepare(drafts: list[Draft] | None = None, jobs_file: Path = JOBS_FILE, chains: bool = False,
            gendered: bool = False, lenient: dict[str, str] | None = None) -> list[dict]:
    """`gendered` (the judgement lines, 2026-11-30): the app is run with the user's own gender, as the real app does, so
    a question back in the man's or woman's form is checked as it is; the default keeps the neutral check (app_reply)."""
    from app.domain.assistant import app_messages  # noqa: PLC0415

    from research.dataset.users import gender_of, remove_user, seed_user  # noqa: PLC0415

    drafts = read_drafts() if drafts is None else drafts
    lenient = lenient or {}
    settings = build.load_settings()
    if not settings.readonly_database_url:
        raise ValueError("Prepare requires the configured read-only database role")
    jobs = []
    by_user = defaultdict(list)
    for draft in drafts:
        by_user[draft.user].append(draft)
    by_id = {draft.id: draft for draft in drafts}
    for number, mine in sorted(by_user.items()):
        data = w.user_data(number)
        golds = {}
        for draft in mine:
            try:
                golds[draft.id] = build_gold(draft)
            except w.DraftError as exc:
                golds[draft.id] = None
                jobs.append({**asdict(draft), "gold_reply": None, "names": None, "today": data.today.isoformat(),
                             "screen_found": screen_of(draft.question),
                             "outcome": {"passed": False, "problems": [str(exc)]}})  # fmt: skip
        said = (lambda gold: gold) if gendered else w.app_reply
        answers = {d.question: said(golds[d.id]) for d in mine if golds[d.id] is not None}
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, w.StandIn(answers), data.today, Path(storage))
            user_id = seed_user(services, data.user)
            try:
                names = services.assistant.prompt_names(user_id)
                asked: dict[str, tuple[str, str, str]] = {}  # id -> (question, reply, shown), for a follow-up after it
                for draft in (d for d in mine if golds[d.id] is not None):
                    checked = said(golds[draft.id])
                    earlier = [asked[draft.after]] if draft.after in asked else []
                    if chains and earlier:  # ft6_cards: the turns before the earlier one too, oldest first
                        before = by_id[draft.after].after
                        while before in asked:
                            earlier.insert(0, asked[before])
                            before = by_id[before].after
                    if draft.after and not earlier:
                        jobs.append({**asdict(draft), "gold_reply": golds[draft.id], "names": asdict(names),
                                     "today": data.today.isoformat(), "screen_found": screen_of(draft.question),
                                     "outcome": {"passed": False, "problems": [f"{draft.after} is not an earlier turn of "
                                                                                f"this user that passed"]}})  # fmt: skip
                        continue
                    outcome = services.assistant.run_question(user_id, draft.question, chats.as_exchanges(earlier),
                                                              **({"gender": gender_of(draft.user)} if gendered else {}))
                    found = w._outcome(outcome, draft, checked)
                    if (draft.id in lenient and not found["passed"] and not found["problems"] and found["attempts"] == 1
                            and found["form"] == draft.form):  # the checks passed; only what a line may differ in differs
                        if draft.form == "SQL" and not found["rows"]:
                            found["passed"], found["kept"] = True, "kept: no rows today"
                        elif draft.form in ("CLARIFY", "REPLY"):
                            found["passed"], found["kept"] = True, "kept: her text; the app's own wording differs"
                    if outcome.result is not None:
                        check_ties(found, draft, lambda sql: tie_problem(services, user_id, names, data.today, sql),
                                   golds[draft.id])  # fmt: skip
                    if outcome.result is not None and PART_COLUMN in outcome.result.columns:
                        found["part_rows"] = part_rows(outcome.result.columns, outcome.result.rows)
                        empty = [label for label in expected_labels(draft) if not found["part_rows"].get(label)]
                        if empty:  # each question must have an answer: a part with no rows is no example of it
                            found["passed"] = False
                            found["problems"] = found["problems"] + [f"part {', '.join(empty)} returned nothing"]
                    shown = app_messages.unsupported(draft.question) if found["form"] == "UNSUPPORTED" else None
                    answer = (chats.shown_text(draft.question, outcome.result.columns, outcome.result.rows)
                              if outcome.result is not None else shown or (outcome.reply.text if outcome.reply else ""))
                    if found["passed"]:
                        asked[draft.id] = (draft.question, checked, answer)
                    jobs.append({**asdict(draft), "gold_reply": golds[draft.id], "names": asdict(names),
                                 "today": data.today.isoformat(), "outcome": found,
                                 "screen_found": screen_of(draft.question), "shown": shown,
                                 **({"history": [list(turn) for turn in earlier]} if draft.after else {}),
                                 **({"checked_reply": checked} if checked != golds[draft.id] else {})})  # fmt: skip
            finally:
                remove_user(services, user_id)
    order = {d.id: i for i, d in enumerate(drafts)}
    jobs.sort(key=lambda j: order[j["id"]])
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False, default=str) + "\n" for j in jobs), encoding="utf-8")
    return jobs


def prepare_part(part: str, jobs_file: Path = JOBS_FILE) -> list[dict]:
    """Prepare one part's drafts only, and put their jobs in place of that part's old ones (the rest are kept)."""
    import tempfile as _tempfile  # noqa: PLC0415

    mine = [d for d in read_drafts() if d.part == part]
    with _tempfile.TemporaryDirectory() as folder:
        new = prepare(mine, Path(folder) / "jobs.jsonl")
    kept = [j for j in read_jobs(jobs_file) if j.get("part") != part] if jobs_file.exists() else []
    order = {d.id: i for i, d in enumerate(read_drafts())}
    jobs = sorted(kept + new, key=lambda j: order.get(j["id"], len(order)))
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False, default=str) + "\n" for j in jobs), encoding="utf-8")
    return new


def read_jobs(path: Path = JOBS_FILE) -> list[dict]:
    return w.read_jobs(path)


# --- audits (plan section B) ---

# The spellings this batch teaches or leans on: the request verbs, the two-part joins, the price words.
AUDIT_WORDS = (
    "zid", "zidle", "zedle", "zidli", "7ot", "7otele", "7otle", "hotele", "fawit", "fawet", "fawetle", "fawitle",
    "sajel", "sajjel", "sajelle", "sajalet", "sajalt", "scan", "upload", "add", "delete", "remove", "edit", "shil",
    "shile", "em7e", "ma7e", "ghayer", "ghayyer", "3adel", "sa7e7", "fatoura", "fwatir", "fwetir", "fatourit",
    "receipt", "honik", "w shu", "w adesh", "w aday", "w kam", "aghla", "arkhas", "ha2o", "ha2", "7a2", "se3r",
    "se3ro", "bi aday", "kilo", "3adatan", "aadatan", "ekher marra", "ekher mara",
    "jem3a", "jemaa", "jema3", "jme3", "jem3ten", "jem3tein", "jeme3tein", "jeme3ten", "tghayar", "ghele", "ghili",
    "shhour", "eshor", "eshhor", "oshhor", "oshor", "mat3am", "mataam", "mata3em", "fwatir", "fwetir", "receipts",
)  # fmt: skip


def audit(drafts: list[Draft] | None = None, mix: list[tuple[str, str]] | None = None) -> dict:
    from app.domain.assistant.app_messages import receipt_screen  # noqa: PLC0415

    drafts = read_drafts() if drafts is None else drafts
    mine = [(d.question, d.form) for d in drafts]
    mix = w.mix_questions() if mix is None else mix
    before, alone, after = (w.skew(mix, AUDIT_WORDS), w.skew(mine, AUDIT_WORDS), w.skew(mix + mine, AUDIT_WORDS))
    own = {d.question.lower() for d in drafts}
    return {
        "copies in the drafts": w.copies([d.question for d in drafts]),
        "copies in drafts + mix (drafts' sentences)": {q: n for q, n in w.copies([q for q, _ in mix + mine]).items()
                                                       if q in own},
        "test copies": w.test_copies([d.question for d in drafts]),
        "skewed in the drafts": w.skewed(alone),
        "skewed in the mix before": w.skewed(before),
        "skewed in the mix + drafts": w.skewed(after),
        "screen line wrong on a draft": {d.id: screen_of(d.question) for d in drafts if screen_of(d.question) != d.screen},
        "screen line on the mix": Counter(form for question, form in mix if receipt_screen(question) is not None),
        "screen line on a mix question that is not refused": [q for q, form in mix
                                                              if form != "UNSUPPORTED" and receipt_screen(q)],
        "counts": {word: {"mix": dict(before[word]), "drafts": dict(alone[word]), "after": dict(after[word])}
                   for word in AUDIT_WORDS},
    }  # fmt: skip


# --- her review file ---


def her_round(path: Path = ROUND1) -> dict[str, dict[str, list[str]]]:
    """Her edited round-1 file: id -> the questions she left and what the assistant did there (ft6_words' reader)."""
    return w.her_round(path)


def unchanged(draft: Draft, before: dict[str, dict[str, list[str]]]) -> bool:
    """She approved this line as it is now: its wording is one she left, and its answer and line are the ones she saw."""
    seen = before.get(draft.id)
    if seen is None or draft.question not in seen["questions"]:
        return False
    return any(does == shown(draft) for does in seen["does"])


def shown(draft: Draft) -> str:
    """What the review file shows after the arrow: what the assistant does, and the line the app adds under it."""
    return describe(draft) + {"scan": " + the Scan line", "receipts": " + the Receipts line", "-": ""}[draft.screen]


def locked(drafts: list[Draft], reviewed_file: Path = REVIEWED, approved_drafts: Path = APPROVED_DRAFTS) -> set[str]:
    """The lines she approved, as reviewed.json holds them: the same question and the same gold as when she approved
    them (drafts_approved.txt). A line changed since is shown to her again."""
    if not reviewed_file.exists():
        return set()
    reviewed = json.loads(reviewed_file.read_text(encoding="utf-8"))
    golds = {d.id: d.gold for d in read_drafts(approved_drafts)} if approved_drafts.exists() else {}
    return {d.id for d in drafts if reviewed.get(d.id) == d.question and golds.get(d.id) == d.gold}


def review(jobs: list[dict] | None = None, path: Path = REVIEW_FILE, approved: set[str] | None = None,
           parts: tuple[str, ...] = PARTS) -> str:
    """Her review file: only the lines she has not approved yet (flagged ones first, with why: ⚠ Arabizi, the app sent
    the gold back, a rejected or wrong-gender word, a form she replaced, a test copy), then the ids she approved
    (locked in reviewed.json), and for the lead the lines whose Scan / Receipts line the app misses."""
    drafts = read_drafts()
    approved = locked(drafts) if approved is None else approved
    jobs = {j["id"]: j for j in (read_jobs() if jobs is None else jobs)}
    copied = w.test_copies([d.question for d in drafts if d.id not in approved])
    flagged, changed, kept = [], [], []
    for draft in drafts:
        if draft.part not in parts:
            continue
        if draft.id in approved:
            kept.append(draft)
            continue
        why = [draft.flag] if draft.flag else []
        job = jobs.get(draft.id)
        if job is None or not job["outcome"]["passed"]:
            why.append("the app sent the gold back: " + "; ".join(job["outcome"]["problems"] if job else ["not run"]))
        why += [f"rejected spelling {word}" for word in w.rejected(draft.question)]
        why += [f"her round 1: {word} is wrong" for word in WRONG if w._has(draft.question, word)]
        why += [f"speaker form {word}" for word in w.speaker_problems(draft)]
        why += copied.get(draft.question, [])
        (flagged if why else changed).append((draft, why))

    def line(draft: Draft) -> str:
        return f"`{draft.id}` {draft.question} -> {shown(draft)}"

    title = PART_TITLES[parts[0]] if len(parts) == 1 else "batch 2"
    text = [f"# Fine-tune 6, batch 2: {title}", "",
            "Only the lines you have not seen yet. Each line: the question -> what the assistant does (for SQL, what the",
            "query gives). Name only the wrong lines (silence = approved). ⚠ = Arabizi I am not sure of.", "",
            "## ⚠ Flagged", ""]  # fmt: skip
    text += [f"- ⚠ {line(d)}  \n  why: {'; '.join(why)}" for d, why in flagged] or ["(none)"]
    text += ["", "## New"]
    for part in PARTS:
        shapes: dict[str, list[Draft]] = defaultdict(list)
        for draft, _ in changed:
            if draft.part == part:
                shapes[re.sub(r", after \w+$", "", draft.shape)].append(draft)  # a chat's follow-ups together
        if shapes:
            text += ["", f"### {PART_TITLES[part]}"]
        for shape, mine in shapes.items():
            text += ["", f"**{shape}**", ""] + [f"- {line(d)}" for d in mine]
    missed = [d.id for d in drafts if screen_of(d.question) != d.screen]
    text += ["", f"## Approved and locked in reviewed.json ({len(kept)} lines)", "", ", ".join(d.id for d in kept) or "(none)"]
    text += ["", f"## For the lead, not for you: the app adds no Scan / Receipts line under these ({len(missed)})", "",
             ", ".join(missed) or "(none)"]  # fmt: skip
    out = "\n".join(text) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.parent == REVIEW_FILE.parent:  # she may have edited it in place: keep her copy first
        kept = RAW_DIR / (path.stem.removeprefix("ft6_").removeprefix("batch2_") + "_before_rewrite.md")
        kept.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    path.write_text(out, encoding="utf-8")
    return out


# --- replay: only her reviewed versions ---


def history_labels(job: dict) -> tuple[str, str]:
    """The template and period labels history.py reads (as ft6_words.history_labels). A question back about a shop the
    user never went to is C2, about an item never bought C1 (history: "an item or shop the user does not have"); every
    other line is R6-<part>. An SQL line's period is its gold's ("none" when it names none); a two-part query's is its
    first part's with one; other lines have none."""
    if job["shape"] == "shop the user never went to":
        return "C2", "none"
    if job["shape"] == "item the user never bought":
        return "C1", "none"
    period = "none"
    if w.answer_form(job["gold_reply"]) == "SQL":
        kind, arg, period, _ = w.gold_parts(job["gold"])
        if kind == "two":
            period = next((part.period for part in read_parts(arg, period) if part.period != "none"), "none")
    return f"R6-{job['part']}", w.PERIOD_LABELS.get(period, period.replace(":", "_"))


def examples(jobs: list[dict], reviewed: dict[str, str | None]) -> list[dict]:
    from app.domain.assistant.prompt import UserNames, build_prompt  # noqa: PLC0415

    from research.dataset.users import gender_of  # noqa: PLC0415

    by_id = {j["id"]: j for j in jobs}
    if set(reviewed) - set(by_id):
        raise DraftError(f"reviewed ids not in the jobs: {sorted(set(reviewed) - set(by_id))[:5]}")
    out = []
    for ident, question in reviewed.items():
        if question is None:
            continue
        job = by_id[ident]
        if not job["outcome"]["passed"]:
            raise DraftError(f"{ident}: its gold did not pass the app")
        if question != job["question"]:
            raise DraftError(f"{ident}: the question changed after the app check: prepare again")
        if w.rejected(question):
            raise DraftError(f"{ident}: rejected spelling {w.rejected(question)}")
        if [word for word in WRONG if w._has(question, word)]:
            raise DraftError(f"{ident}: a form she replaced in round 1")
        history = chats.as_exchanges([tuple(turn) for turn in job.get("history", ())])
        if len(history) != len(job.get("history", ())):
            raise DraftError(f"{ident}: the app's history would not keep its earlier turn")
        prompt = build_prompt(question, UserNames(**job["names"]), date.fromisoformat(job["today"]), history,
                              gender=gender_of(job["user"]))  # fmt: skip
        template, period = history_labels(job)
        labels_ = {"part": "ft6_requests", "template": template, "kind": w.answer_form(job["gold_reply"]).lower(),
                   "period": period, "batch_part": job["part"], "shape": job["shape"], "screen": job["screen"],
                   "screen_found": job["screen_found"],  # the line is the app's, not the model's: a natural form the
                   # app misses still trains the right reply (listed for the lead, never dropped here)
                   "language": w.LANGUAGES[job["language"]], "user": job["user"], "split": "validation" if job["user"]
                   in w.VALIDATION else "train", "spec": (CHAT_SPEC_PREFIX if history else SPEC_PREFIX) + ident,
                   "history_role": "dependent" if history else "independent", "history": len(history),
                   "result_rows": job["outcome"].get("rows")}  # fmt: skip
        out.append({"messages": [{"role": "user", "content": prompt},
                                 {"role": "assistant", "content": job["gold_reply"]}], "labels": labels_})
    return out


def replay(reviewed_file: Path = REVIEWED, jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR) -> dict:
    jobs = read_jobs(jobs_file)
    found = examples(jobs, json.loads(reviewed_file.read_text(encoding="utf-8")))
    questions = {j["id"]: j["question"] for j in jobs}
    copied = w.test_copies([questions[e["labels"]["spec"].removeprefix(CHAT_SPEC_PREFIX).removeprefix(SPEC_PREFIX)]
                            for e in found])  # fmt: skip
    if copied:
        raise DraftError(f"test copies: {list(copied)[:3]}")
    out = {"train": [], "validation": []}
    for example in found:
        out[example["labels"]["split"]].append(example)
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"requests_{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                         encoding="utf-8")  # fmt: skip
    return {split: len(rows) for split, rows in out.items()}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--review", "--audit", "--replay"):
        mode.add_argument(flag, action="store_true")
    parser.add_argument("--part", choices=PARTS, help="prepare or review one part only (its own review file for topn)")
    args = parser.parse_args(argv)
    if args.prepare and args.part:
        jobs = prepare_part(args.part)
        failed = [j for j in jobs if not j["outcome"]["passed"]]
        print(len(jobs), args.part, "drafts;", len(failed), "not passed")
        for job in failed:
            print(" ", job["id"], job["question"], "->", job["outcome"])
    elif args.review and args.part:
        review(path=PART_REVIEW_FILES.get(args.part, REVIEW_FILE), parts=(args.part,))
        print("written", PART_REVIEW_FILES.get(args.part, REVIEW_FILE))
    elif args.prepare:
        jobs = prepare()
        failed = [j for j in jobs if not j["outcome"]["passed"] or j["screen_found"] != j["screen"]]
        print(len(jobs), "drafts;", len(failed), "not passed")
        for job in failed:
            print(" ", job["id"], job["question"], "->", job["outcome"], "screen", job["screen_found"])
    elif args.review:
        review()
        print("written", REVIEW_FILE)
    elif args.audit:
        print(json.dumps(audit(), ensure_ascii=False, indent=1, default=str))
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
