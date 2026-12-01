"""Batch 5: the 15 missing question kinds and the quarter (decided with Christina on 2026-11-23: all 15 answers in
raw/batch5/new_kinds/decisions.md approved as recommended; the meanings in raw/batch5/new_kinds/meanings.md).

    python -m research.dataset.new_kinds --plan      # -> raw/batch5/new_kinds/plan.json
    python -m research.dataset.new_kinds --write     # -> raw/batch5/new_kinds/write/jobs-N.json (the WRITER's jobs)
    python -m research.dataset.new_kinds --review    # the WRITER's versions -> raw/batch5/new_kinds_review.md
    python -m research.dataset.new_kinds --prepare   # seed each user, run every target as the app would -> jobs.jsonl
    python -m research.dataset.new_kinds --replay    # her reviewed versions -> data/batch5/new_kinds_{split}.jsonl

M1 trend / highest month, M2 usual a month, M3 latest receipt, M4 category share, M5 two shops, M6 several
categories, M7 yes / no, M8 weekend vs weekdays / day of the week, M9 where I usually buy X, M10 price history /
what got pricier, M11 week vs week, M12 firsts / new shops and items, M13 bought only once, M14 receipt stats,
M15 a single day, C10 a quarter (asked back).

Built on the batch 3-4 users (kinds.users()) from the batches' SQL pieces. Bills and subscriptions are left out with
her new clause from the start (Q14): category NOT IN ('Utilities', 'Tax, discounts & rounding'), so a bill's rounding
row is not a visit. Every target runs through the app; each job gets 3 versions (2 Arabizi or mixed, 1 English),
written by the WRITER and reviewed by her (flagged lines first); replay reads only her reviewed versions. An empty
answer is left out, except a yes / no question's planned "no" (her Q6).
"""

import argparse
import json
import random
import re
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from datetime import date, timedelta
from pathlib import Path

from app.domain.assistant.prompt import UserNames, build_prompt

from research.dataset import batch3, build, periods
from research.dataset import templates as t
from research.dataset.answers_build import REJECTED
from research.dataset.batch2_build import _spec as spec_from
from research.dataset.checks import Version, near_duplicate, problems
from research.dataset.fixes import SUBSCRIPTION_VENDORS, fixed_question
from research.dataset.how_often import LEFT_OUT, NOT_ITEMS, SERVICES, three_months
from research.dataset.kinds import _is_bill_shop, users
from research.dataset.periods import Period
from research.dataset.rerender import read_prompt
from research.dataset.templates import Spec, UserData
from research.dataset.users import gender_of, remove_user, seed_user
from research.dataset.words import WordsError, _catalogue, _rows

RAW_DIR = build.RAW_DIR / "batch5" / "new_kinds"
PLAN_FILE = RAW_DIR / "plan.json"
WRITE_DIR = RAW_DIR / "write"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
REVIEW_FILE = build.RAW_DIR / "batch5" / "new_kinds_review.md"
DATA_DIR = build.DATA_DIR / "batch5"
SEED = "fyp-dataset/batch5-new-kinds"
LANGUAGES = ("arabizi", "arabizi", "english")  # 2 Arabizi or mixed (the first may be mixed), 1 English
PER_FILE = 27

TAX = t.TAX_CATEGORY
PRICE = t.UNIT_PRICE
MONTHS_3 = ("receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '3 months' "
            "AND receipt_date < date_trunc('month', CURRENT_DATE)")  # fmt: skip
MONTHS_6 = "receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '6 months'"
WEEKS_2 = ("receipt_date >= date_trunc('week', CURRENT_DATE) - INTERVAL '1 week' "
           "AND receipt_date < date_trunc('week', CURRENT_DATE) + INTERVAL '1 week'")  # fmt: skip

# Words a question must contain (one of each group), besides the period's and the names'
MONTH_WORDS = ("shaher", "shahr", "month", "months", "eshhor", "eshor", "shhour", "oshhor", "esshor")
USUAL_MONTH = batch3.USUAL_WORDS + batch3.MONTHLY_WORDS
LAST = ("ekher", "e5er", "akher", "last", "latest")
RECEIPT = ("fatoura", "fetoura", "fatourit", "receipt")
PERCENT = ("bl miyye", "bel miyye", "bil miyye", "nesbit", "percent", "percentage", "%")
WEEKEND = ("weekend", "wikend", "week-end", "sabet w a7ad")
DAY = ("yom", "nhar", "day", "iyem")
WHERE = ("wen", "wain", "wayn", "where", "aya ma7al", "aya mahal", "mn 3and", "men 3and", "mn aand", "men aand")
PRICIER = ("aghla", "ghele", "ghale", "zed", "zedo", "pricier", "more expensive", "went up", "go up")
FIRST = ("awal", "first")
NEW = ("jdid", "jdide", "jdad", "jdod", "new", "awal marra", "awal mara", "la awal mara",  # awal mara: hers, 2026-11-23
       "first time")
ONCE = ("marra wa7de", "mara wa7de", "marra wa7ade", "marra wehde", "once", "one time")  # marra wehde: hers
AVERAGE = ("m3adal", "3adatan", "aadatan", "bel 3ade", "bl 3ade", "bl aade", "bel aade", "average", "on average",
           "usually")  # bl aade / bel aade: hers, 2026-11-23
SMALLEST = ("arkhas", "a2al", "asghar", "aghar", "smallest", "cheapest", "lowest")  # asghar / aghar: hers (2026-11-23)
QUARTER = ("Q1", "Q2", "Q3", "Q4", "quarter", "awal 3 eshhor", "awal tlet eshhor", "trimestre",
           "robe3", "rebe3")  # robe3 / rebe3 (a quarter): hers, 2026-11-23
# Her approved period ask-backs (2026-11-19) and the semester one (replies.PERIODS): the quarter's reply in Arabizi
QUARTER_REPLIES = ("men aymata la aymata bel zabt?", "3an aya fatra bel zabt?", "azdak mn emta la emta?",
                   "men aymata la aymata azdak?", "azdak ayya ashhor bel zabt?")  # fmt: skip
QUARTER_ENGLISH = "CLARIFY: Which months do you mean exactly?"
# Spellings in the shared word lists that are not hers (the WRITER's findings, 2026-11-23): taken out of every word
# group, so no line is ever asked to use them ("li fet" is never hers; tamsmouz is a typo).
NOT_HERS = frozenset({"tamsmouz", "jem3a li fetit", "el shaher el mara2", "fwetir el bet", "mas7ou2 ghasil",
                      "poudre ghasil", "ferchet snen", "teshreen el tani", "kanoun el tani"})
# Her spellings added to the shared lists' groups (her review, 2026-11-23): a group with the first word gains the rest.
# haydi el jem3a, el osbu3 yali mara2 and marra wehde are from her own alternative lines (m-t-135, m-t-167).
HER_EXTRA = (("household", ("ghrad el bet",)), ("this week", ("hay el jemaa", "haydi el jemaa", "haydi el jem3a")),
             ("last week", ("el jem3a li mara2it", "el jem3a el abla", "el osbu3 yali mara2")),
             ("bel 3ade", ("bl aade", "bel aade")))
DROPPED = frozenset({"C10"})  # the quarter: dropped by her ("very niche time frame and confusing"), ids kept
RIDES = ("taxi", "delivery")  # ride and delivery apps: "rkebt / akhadt Bolt", "dafa3et la Uber", "talabt mn Toters"
# M3 is the latest receipt by its date, not the last one saved: "ekher fatoura sajalta" can be another receipt.
SAVED = re.compile(r"(?<!\w)(sajal\w*|hatay\w*|saved|added|uploaded|scanned)(?!\w)", re.IGNORECASE)


def not_bills(data: UserData) -> str:
    """Bills and subscriptions left out (her Q14, 2026-11-23): their rounding row is not a visit either."""
    theirs = [name for name in SUBSCRIPTION_VENDORS if name in data.shops]
    listed = ", ".join(t.quoted(name) for name in theirs)
    return f"category NOT IN ('Utilities', {t.quoted(TAX)})" + (f" AND vendor NOT IN ({listed})" if theirs else "")


def _hers(spec: Spec) -> Spec:
    """The spec with the spellings that are not hers taken out of its word groups."""
    groups = tuple(tuple(w for w in group if w.lower() not in NOT_HERS) for group in spec.mentions)
    groups = tuple(group + tuple(w for key, extra in HER_EXTRA if key in group for w in extra if w not in group)
                   for group in groups)
    if not all(groups):
        raise WordsError(f"{spec.template}: a word group has none of her spellings left")
    return replace(spec, mentions=groups)


def _went(data: UserData, shop: str, verb: str = "went to") -> str:
    """How going to a shop is said: a ride or delivery app is taken or ordered from, not gone to."""
    if data.shop(shop).kind == "taxi":
        return f"took a ride with {shop} (a ride app: rkebt / akhadt {shop}, dafa3et la {shop})"
    if data.shop(shop).kind == "delivery":
        return f"ordered from {shop} (a delivery app: talabt mn {shop})"
    return f"{verb} {shop}"


def _goods(data: UserData, name: str) -> bool:
    return data.catalogue.item(name).category not in NOT_ITEMS and name not in SERVICES | LEFT_OUT


def _months_back(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 - months
    return date(index // 12, index % 12 + 1, 1)


def last_3_complete_months(today: date) -> Period:
    start, end = three_months(today)
    return Period("last_3_complete_months", MONTHS_3, start, end, "the last 3 complete months", ())


def last_6_months_and_this(today: date) -> Period:
    return Period("last_6_complete_months_and_this", MONTHS_6, _months_back(today, 6), today + timedelta(days=1),
                  "the last 6 complete months and this one (no period named)", ())  # fmt: skip


def _period(data: UserData, kind: str, rng: random.Random) -> Period | None:
    """A stored period by name (with her spellings), or the kinds' fixed ones; None when it has no receipts."""
    fixed = {"last_3_complete_months": last_3_complete_months, "last_6": last_6_months_and_this,
             "last_6_months": lambda d: periods.last_months(d, 6), "this_year": periods.this_year}  # fmt: skip
    p = fixed[kind](data.today) if kind in fixed else batch3.period_named(data, kind, rng)
    return p if p.start is None or data.receipts_in(p) else None


def _spending(data: UserData, p: Period) -> Counter:
    """USD-free spending check: the categories with a line in the period (the rounding category left out)."""
    shared = set(data.catalogue.default_categories) | set(data.user.private_categories)
    return Counter(line.category or r.category for r in data.receipts_in(p) for line in r.lines
                   if (line.category or r.category) in shared and (line.category or r.category) != TAX)  # fmt: skip


def _shops_in(data: UserData, p: Period) -> list[str]:
    return sorted({r.shop for r in data.receipts_in(p) if not _is_bill_shop(data, r.shop)})


def _spec(template: str, description: str, target: str, p: Period | None, *mentions, **labels) -> Spec:
    groups = tuple(m for m in mentions if m) + ((p.words,) if p is not None and p.words else ())
    return Spec(template, "sql", description, target, groups,
                labels={"period": p.kind if p is not None else "none", **labels})  # fmt: skip


# --- M1 trend / highest month ---


def trend(data: UserData, rng: random.Random, kind: str) -> Spec | None:
    if kind == "since_start_of_year" and data.today.month < 3:
        return None
    p = _period(data, "last_6" if kind == "none" else kind, rng)
    if p is None:
        return None
    # one USD number a month (her Q1 of the answers, 2026-11-23): per-currency rows gave 2 amounts a month
    target = (f"SELECT date_trunc('month', receipt_date) AS month, SUM(total_usd) AS total_spent_usd FROM receipts"
              f"{t._where(p.sql)} GROUP BY month ORDER BY month")
    return _spec("M1", f"How the user's spending changed month by month (each month's total), {p.description}.",
                 target, p if kind != "none" else None, MONTH_WORDS, shape="trend", period_used=p.kind)


def highest_month(data: UserData, rng: random.Random, kind: str) -> Spec | None:
    if kind == "since_start_of_year" and data.today.month < 3:
        return None
    p = _period(data, kind, rng)
    if p is None:
        return None
    target = (f"SELECT date_trunc('month', receipt_date) AS month, SUM(total_usd) AS total_spent_usd FROM receipts"
              f"{t._where(p.sql)} GROUP BY month ORDER BY total_spent_usd DESC LIMIT 1")
    return _spec("M1", f"In which month the user spent the most (one month), {p.description}.", target, p,
                 MONTH_WORDS, batch3.MOST_WORDS, shape="highest")  # fmt: skip


# --- M2 usual a month ---


def usual_month(data: UserData, rng: random.Random, on_category: bool) -> Spec | None:
    p = last_3_complete_months(data.today)
    if not on_category:
        if not data.receipts_in(p):
            return None
        target = ("SELECT currency, ROUND(SUM(total) / 3.0, 2) AS usual_per_month, ROUND(SUM(total_usd) / 3.0, 2) AS "
                  f"usual_per_month_usd FROM receipts WHERE {MONTHS_3} GROUP BY currency")
        return _spec("M2", "How much the user usually spends a month in total (no period named: the last 3 complete "
                     "months, divided by 3).", target, None, USUAL_MONTH, shape="total")  # fmt: skip
    names = sorted(_spending(data, p))
    if not names:
        return None
    category = rng.choice(names)
    target = ("SELECT currency, ROUND(SUM(amount) / 3.0, 2) AS usual_per_month, ROUND(SUM(amount_usd) / 3.0, 2) AS "
              f"usual_per_month_usd FROM category_spending WHERE category = {t.quoted(category)} AND {MONTHS_3} "
              "GROUP BY currency")  # fmt: skip
    return _spec("M2", f"How much the user usually spends a month on {category} (no period named: the last 3 "
                 "complete months, divided by 3).", target, None, t.category_words(data.catalogue, category),
                 USUAL_MONTH, shape="category", category=category)  # fmt: skip


# --- M3 latest receipt ---

_LATEST = "SELECT receipt_id FROM receipts ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1"


def latest_receipt(data: UserData, rng: random.Random, items: bool) -> Spec | None:
    if items:
        target = f"SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases WHERE receipt_id = ({_LATEST})"
        return _spec("M3", "What was on the user's last receipt (its items), of all their receipts, no period.", target,
                     None, LAST, RECEIPT, shape="items")  # fmt: skip
    target = "SELECT receipt_date, vendor, currency, total, total_usd FROM receipts ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1"
    return _spec("M3", "The user's last receipt (the latest of all, any shop): its date, shop and total; no period.",
                 target, None, LAST, RECEIPT, shape="receipt")  # fmt: skip


# --- M4 category share ---


def share(data: UserData, rng: random.Random, kind: str, every: bool) -> Spec | None:
    p = _period(data, kind, rng)
    if p is None:
        return None
    if every:
        target = (f"SELECT category, ROUND(100.0 * SUM(amount_usd) / SUM(SUM(amount_usd)) OVER (), 1) AS share_percent "
                  f"FROM category_spending{t._where(p.sql)} GROUP BY category ORDER BY share_percent DESC")
        return _spec("M4", f"What percent of the user's spending each category took (every category's share), "
                     f"{p.description}.", target, p, PERCENT, shape="every")  # fmt: skip
    names = sorted(_spending(data, p))
    if not names:
        return None
    category = rng.choice(names)
    part = f"SUM(amount_usd) FILTER (WHERE category = {t.quoted(category)})"
    target = (f"SELECT ROUND(100.0 * {part} / SUM(amount_usd), 1) AS share_percent, {part} AS spent_usd, "
              f"SUM(amount_usd) AS all_spent_usd FROM category_spending{t._where(p.sql)}")
    return _spec("M4", f"What percent of all the user's spending went on {category}, {p.description}.", target, p,
                 t.category_words(data.catalogue, category), PERCENT, shape="one", category=category)  # fmt: skip


# --- M5 two shops / M6 several categories ---


def shops_together(data: UserData, rng: random.Random, kind: str, n: int) -> Spec | None:
    p = _period(data, kind, rng)
    if p is None:
        return None
    shops = _shops_in(data, p)
    if len(shops) < n:
        return None
    chosen = sorted(rng.sample(shops, n))
    listed = "vendor IN (" + ", ".join(t.quoted(s) for s in chosen) + ")"
    target = (f"SELECT vendor, currency, SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd FROM receipts"
              f"{t._where(listed, p.sql)} GROUP BY vendor, currency "
              "ORDER BY vendor, currency")  # fmt: skip
    rides = [s for s in chosen if data.shop(s).kind in RIDES]
    note = f" ({', '.join(rides)}: {'a ride or delivery app' if len(rides) == 1 else 'ride or delivery apps'}, paid to)" if rides else ""
    return _spec("M5", f"How much the user spent at {' and at '.join(chosen)}{note}, each shop on its own, {p.description}.",
                 target, p, *(t.shop_words(data.shop(s)) for s in chosen), shops=chosen)  # fmt: skip


def categories_together(data: UserData, rng: random.Random, kind: str, n: int) -> Spec | None:
    p = _period(data, kind, rng)
    if p is None:
        return None
    names = sorted(_spending(data, p))
    if len(names) < n:
        return None
    chosen = sorted(rng.sample(names, n))
    listed = "category IN (" + ", ".join(t.quoted(c) for c in chosen) + ")"
    target = (f"SELECT category, currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd FROM "
              f"category_spending{t._where(listed, p.sql)} "
              "GROUP BY category, currency ORDER BY category, currency")  # fmt: skip
    return _spec("M6", f"How much the user spent on {' and on '.join(chosen)}, each category on its own, "
                 f"{p.description}.", target, p, *(t.category_words(data.catalogue, c) for c in chosen),
                 categories=chosen)  # fmt: skip


# --- M7 yes / no ---


def yes_no(data: UserData, rng: random.Random, kind: str, what: str, answer: str) -> Spec | None:
    p = batch3.period_named(data, kind, rng)
    if what == "item":
        bought = {line.item for r in data.receipts_in(p) for line in r.lines}
        names = sorted(n for n in data.items if _goods(data, n) and (n in bought) == (answer == "yes"))
        if not names:
            return None
        name = rng.choice(names)
        target = (f"SELECT COUNT(DISTINCT receipt_id) AS times, MAX(receipt_date) AS last_date FROM purchases"
                  f"{t._where(t.item_is(name), p.sql)}")
        words, label, said = t.item_words(data.catalogue.item(name)), {"item": name}, f"bought {name}"
    else:
        visited = set(_shops_in(data, p))
        names = sorted(s for s in data.shops if not _is_bill_shop(data, s) and (s in visited) == (answer == "yes"))
        if not names:
            return None
        name = rng.choice(names)
        target = (f"SELECT COUNT(DISTINCT receipt_id) AS visits, MAX(receipt_date) AS last_date FROM receipts"
                  f"{t._where(f'vendor = {t.quoted(name)}', p.sql)}")
        words, label, said = t.shop_words(data.shop(name)), {"shop": name}, _went(data, name)
    return _spec("M7", f"A yes / no question: whether the user {said}, {p.description}.", target, p, words,
                 shape=what, answer=answer, **label)  # fmt: skip


# --- M8 weekend vs weekdays / day of the week ---


def week_parts(data: UserData, rng: random.Random, kind: str, by_day: bool) -> Spec | None:
    p = _period(data, "last_3_complete_months" if kind == "none" else kind, rng)
    if p is None:
        return None
    where = t._where(not_bills(data), p.sql)
    if by_day:
        target = (f"SELECT to_char(receipt_date, 'FMDay') AS weekday, SUM(amount_usd) AS total_spent_usd, "
                  f"COUNT(DISTINCT receipt_date) AS days FROM category_spending{where} GROUP BY weekday "
                  "ORDER BY total_spent_usd DESC")  # fmt: skip
        what, mentions = "On which day of the week the user spends the most (every day of the week, most first)", DAY
    else:
        target = ("SELECT CASE WHEN EXTRACT(ISODOW FROM receipt_date) IN (6, 7) THEN 'weekend' ELSE 'weekdays' END AS "
                  "part_of_week, SUM(amount_usd) AS total_spent_usd, COUNT(DISTINCT receipt_date) AS days, "
                  "ROUND(SUM(amount_usd) / COUNT(DISTINCT receipt_date), 2) AS per_day_usd FROM category_spending"
                  f"{where} GROUP BY part_of_week ORDER BY part_of_week")  # fmt: skip
        what, mentions = "Whether the user spends more on the weekend (Saturday and Sunday) or on weekdays", WEEKEND
    named = kind != "none"
    return _spec("M8", f"{what}, {p.description if named else 'no period named (the last 3 complete months)'}.",
                 target, p if named else None, mentions, shape="day" if by_day else "weekend",
                 period_used=p.kind)  # fmt: skip


# --- M9 where I usually buy X ---


def where_usually(data: UserData, rng: random.Random) -> Spec | None:
    shops = defaultdict(set)
    for r, line in data.lines:
        shops[line.item].add(r.shop)
    names = sorted(n for n, s in shops.items() if len(s) >= 2 and _goods(data, n))
    if not names:
        return None
    name = rng.choice(names)
    target = (f"SELECT vendor, COUNT(DISTINCT receipt_id) AS times FROM purchases WHERE {t.item_is(name)} "
              "GROUP BY vendor ORDER BY times DESC, vendor")
    return _spec("M9", f"Where the user usually buys {name} (every shop they bought it at, by how many times), no "
                 "period.", target, None, t.item_words(data.catalogue.item(name)), WHERE, item=name)  # fmt: skip


# --- M10 price history / what got pricier ---


def _unit(line) -> float:
    return float(line.unit_price if line.unit_price is not None else line.line_total / line.quantity)


def price_history(data: UserData, rng: random.Random) -> Spec | None:
    dates, units = defaultdict(set), defaultdict(set)
    for r, line in data.lines:
        dates[line.item].add(r.day)
        units[line.item].add(line.size_unit)
    names = sorted(n for n in dates if len(dates[n]) >= 3 and len(units[n]) == 1 and _goods(data, n)
                   and units[n] != {"pcs"})  # fmt: skip
    if not names:
        return None
    name = rng.choice(names)
    unit = next(iter(units[name]))
    is_item = t.item_is(name)
    latest_currency = f"(SELECT currency FROM purchases WHERE {is_item} ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1)"
    if unit in ("g", "ml"):
        per = "kilo" if unit == "g" else "litre"
        price = f"{PRICE} / size_amount * 1000 AS price_per_{per}"
        where = f"{is_item} AND size_unit = '{unit}' AND currency = {latest_currency}"
    else:
        price, where = f"{PRICE} AS price", f"{is_item} AND currency = {latest_currency}"
    target = f"SELECT receipt_date, vendor, currency, {price} FROM purchases WHERE {where} ORDER BY receipt_date"
    return _spec("M10", f"The price history of {name}: every time the user bought it, the date, shop and price "
                 f"(per {('kilo' if unit == 'g' else 'litre') if unit in ('g', 'ml') else 'unit'}), no period.",
                 target, None, t.item_words(data.catalogue.item(name)), shape="history", item=name)  # fmt: skip


SIZED = (f"CASE WHEN size_unit IN ('g', 'ml') THEN {PRICE} / size_amount * 1000 WHEN size_unit = 'pcs' THEN "
         f"{PRICE} / size_amount ELSE {PRICE} END")  # fmt: skip
_SAME = "p.item_name = e.item_name AND p.currency = e.currency AND p.size_unit IS NOT DISTINCT FROM e.size_unit"


def pricier_target(period_sql: str) -> str:
    return (f"WITH prices AS (SELECT item_name, currency, size_unit, receipt_date, {SIZED} AS price FROM purchases"
            f"{t._where(period_sql)}), ends AS (SELECT item_name, currency, size_unit, MIN(receipt_date) AS first_date, "
            "MAX(receipt_date) AS latest_date FROM prices GROUP BY item_name, currency, size_unit HAVING "
            "MIN(receipt_date) < MAX(receipt_date)), changes AS (SELECT e.item_name, e.currency, e.first_date, "
            f"e.latest_date, (SELECT AVG(p.price) FROM prices p WHERE {_SAME} AND p.receipt_date = e.first_date) AS "
            f"first_price, (SELECT AVG(p.price) FROM prices p WHERE {_SAME} AND p.receipt_date = e.latest_date) AS "
            "latest_price FROM ends e) SELECT item_name, currency, first_date, ROUND(first_price, 2) AS first_price, "
            "latest_date, ROUND(latest_price, 2) AS latest_price, ROUND(100.0 * (latest_price - first_price) / "
            "first_price, 1) AS change_percent FROM changes WHERE latest_price > first_price ORDER BY change_percent "
            "DESC LIMIT 3")  # fmt: skip


def rises(data: UserData, p: Period) -> list[str]:
    """The items whose price rose in the period, as the query computes it (from the planned receipts)."""
    found = defaultdict(lambda: defaultdict(list))
    for r in data.receipts_in(p):
        for line in r.lines:
            price = _unit(line)
            if line.size_unit in ("g", "ml"):
                price = price / float(line.size_amount) * 1000
            elif line.size_unit == "pcs":
                price = price / float(line.size_amount)
            found[(line.item, r.currency, line.size_unit)][r.day].append(price)
    out = []
    for key, by_day in found.items():
        days = sorted(by_day)
        if len(days) >= 2:
            first, latest = (sum(by_day[d]) / len(by_day[d]) for d in (days[0], days[-1]))
            if latest > first:
                out.append(key[0])
    return sorted(set(out))


def pricier(data: UserData, rng: random.Random, kind: str) -> Spec | None:
    p = _period(data, kind, rng)
    if p is None or len(rises(data, p)) < 2:
        return None
    return _spec("M10", f"Which things got more expensive for the user (first price against the latest one in the "
                 f"period, the 3 biggest rises), {p.description}.", pricier_target(p.sql), p, PRICIER,
                 shape="pricier")  # fmt: skip


# --- M11 week vs week ---


def week_vs_week(data: UserData, rng: random.Random, what: str) -> Spec | None:
    this, last = (batch3.period_named(data, kind, rng) for kind in ("this_week", "last_week"))
    bought = [r for r in data.user.receipts if last.start <= r.day < this.end]
    if not any(last.start <= r.day < last.end for r in bought) or not any(this.start <= r.day for r in bought):
        return None
    view, amount, condition, words, label = "receipts", "total", "", (), {}
    if what == "item":
        names = sorted({line.item for r in bought for line in r.lines if _goods(data, line.item)})
        if not names:
            return None
        name = rng.choice(names)
        view, amount, condition = "purchases", "line_total", t.item_is(name)
        words, label = t.item_words(data.catalogue.item(name)), {"item": name}
    elif what == "shop":
        names = sorted({r.shop for r in bought if not _is_bill_shop(data, r.shop)})
        if not names:
            return None
        name = rng.choice(names)
        condition, words, label = f"vendor = {t.quoted(name)}", t.shop_words(data.shop(name)), {"shop": name}
    elif what == "category":
        names = sorted(set(_spending(data, Period("two_weeks", "", last.start, this.end, "", ()))))
        if not names:
            return None
        name = rng.choice(names)
        view, amount, condition = "category_spending", "amount", f"category = {t.quoted(name)}"
        words, label = t.category_words(data.catalogue, name), {"category": name}
    on = f" on {label[next(iter(label))]}" if label else ""
    target = (f"SELECT date_trunc('week', receipt_date) AS week, currency, SUM({amount}) AS total_spent, "
              f"SUM({amount}_usd) AS total_spent_usd FROM {view}{t._where(condition, WEEKS_2)} GROUP BY week, currency "
              "ORDER BY week, currency")  # fmt: skip
    return Spec("M11", "sql", f"Whether the user spent more{on} this week (so far) or last week (Monday to Sunday).",
                target, tuple(g for g in (words, this.words, last.words) if g),
                labels={"period": "last_week+this_week", "compared": what, **label})  # fmt: skip


# --- M12 firsts / new ---


def first_visit(data: UserData, rng: random.Random) -> Spec | None:
    shops = sorted(s for s in data.shops if not _is_bill_shop(data, s))
    if not shops:
        return None
    shop = rng.choice(shops)
    target = f"SELECT MIN(receipt_date) AS first_date, COUNT(DISTINCT receipt_id) AS visits FROM receipts WHERE vendor = {t.quoted(shop)}"
    return _spec("M12", f"When the user first {_went(data, shop)} (their first receipt from it), and how many times since; "
                 "no period.", target, None, t.shop_words(data.shop(shop)), FIRST, shape="first", shop=shop)  # fmt: skip


def too_early(data: UserData, p: Period) -> bool:
    """In the user's first month of receipts everything is "new": not asked then (her Q11)."""
    return p.start is None or p.start <= data.first_day + timedelta(days=31)


def new_things(data: UserData, rng: random.Random, kind: str, items: bool) -> Spec | None:
    p = _period(data, kind, rng)
    if p is None or too_early(data, p):
        return None
    first: dict[str, date] = {}
    for r in sorted(data.user.receipts, key=lambda r: r.day):
        for name in ({line.item for line in r.lines} if items else
                     ({r.shop} if not _is_bill_shop(data, r.shop) else set())):  # fmt: skip
            first.setdefault(name, r.day)
    if not any(p.start <= day < p.end for day in first.values()):
        return None
    having = p.sql.replace("receipt_date", "MIN(receipt_date)")
    if items:
        target = (f"SELECT item_name, MIN(receipt_date) AS first_date FROM purchases GROUP BY item_name HAVING {having} "
                  "ORDER BY first_date")
        what = "Which new things the user bought for the first time (never before)"
    else:
        target = (f"SELECT vendor, MIN(receipt_date) AS first_visit FROM category_spending WHERE {not_bills(data)} "
                  f"GROUP BY vendor HAVING {having} ORDER BY first_visit")
        what = "Which new shops or places the user went to for the first time (never before)"
    return _spec("M12", f"{what}, {p.description}.", target, p, NEW, shape="new items" if items else "new shops")


# --- M13 bought only once ---


def only_once(data: UserData, rng: random.Random, kind: str, shops: bool) -> Spec | None:
    p = _period(data, kind, rng) if kind != "none" else periods.no_period()
    if p is None:
        return None
    if shops:
        visits = Counter(r.shop for r in data.receipts_in(p) if not _is_bill_shop(data, r.shop))
        if 1 not in visits.values():
            return None
        target = (f"SELECT vendor, MIN(receipt_date) AS receipt_date FROM category_spending"
                  f"{t._where(not_bills(data), p.sql)} GROUP BY vendor HAVING COUNT(DISTINCT receipt_id) = 1 "
                  "ORDER BY receipt_date")  # fmt: skip
        what = "Which shops or places the user went to only once"
    else:
        times = Counter(name for r in data.receipts_in(p) for name in {line.item for line in r.lines})
        if 1 not in times.values():
            return None
        target = (f"SELECT item_name, MIN(receipt_date) AS receipt_date, MIN(vendor) AS vendor FROM purchases"
                  f"{t._where(p.sql)} GROUP BY item_name HAVING COUNT(DISTINCT receipt_id) = 1 ORDER BY receipt_date")
        what = "Which things the user bought only once"
    return _spec("M13", f"{what}, {p.description}.", target, p if kind != "none" else None, ONCE,
                 shape="shops" if shops else "items")  # fmt: skip


# --- M14 receipt stats ---


def receipt_stats(data: UserData, rng: random.Random, kind: str, smallest: bool) -> Spec | None:
    p = _period(data, kind, rng)
    if p is None:
        return None
    if smallest:
        target = (f"SELECT receipt_date, vendor, currency, total, total_usd FROM receipts{t._where(p.sql)} "
                  "ORDER BY total_usd ASC, receipt_id LIMIT 1")
        return _spec("M14", f"The user's smallest receipt (the lowest total), with its shop and date, {p.description}.",
                     target, p, SMALLEST, RECEIPT, shape="smallest")  # fmt: skip
    target = (f"SELECT currency, COUNT(*) AS receipts, ROUND(AVG(total), 2) AS average_receipt, ROUND(AVG(total_usd), 2) "
              f"AS average_receipt_usd FROM receipts{t._where(p.sql)} GROUP BY currency")
    return _spec("M14", f"How much the user's receipt is on average (and how many receipts), {p.description}.", target,
                 p, AVERAGE, RECEIPT, shape="average")  # fmt: skip


# --- M15 a single day ---


def top_day(data: UserData, rng: random.Random, kind: str) -> Spec | None:
    p = _period(data, kind, rng)
    if p is None:
        return None
    target = (f"SELECT receipt_date, SUM(total_usd) AS total_spent_usd, COUNT(*) AS receipts FROM receipts"
              f"{t._where(p.sql)} GROUP BY receipt_date ORDER BY total_spent_usd DESC LIMIT 1")
    return _spec("M15", f"On which day the user spent the most (one day), {p.description}.", target, p, DAY,
                 batch3.MOST_WORDS, shape="top day")  # fmt: skip


def named_day(data: UserData, rng: random.Random, items: bool) -> Spec | None:
    days = sorted({r.day for r in data.user.receipts if data.today - timedelta(days=60) <= r.day < data.today
                   - timedelta(days=2) and (not items or r.lines)})  # fmt: skip
    if not days:
        return None
    day = rng.choice(days)
    month = periods.named_month(data.today, day.month)
    if items:
        target = (f"SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases WHERE receipt_date = "
                  f"'{day}' ORDER BY vendor")
        what = "What the user bought"
    else:
        target = (f"SELECT currency, SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd FROM receipts WHERE "
                  f"receipt_date = '{day}' GROUP BY currency")
        what = "How much the user spent"
    numbers = (str(day.day),)
    return Spec("M15", "sql", f"{what} on {day.day} {periods.MONTHS[day.month - 1]} (one day, named with its month, no "
                "year).", target, (numbers, month.words),
                labels={"period": f"day_{day.isoformat()}", "shape": "date items" if items else "date"})  # fmt: skip


# --- C10 a quarter ---


def quarter(data: UserData, rng: random.Random) -> Spec:
    which = rng.choice(["Q1", "Q2", "Q3", "Q4", "the first quarter", "the first 3 months (awal 3 eshhor)"])
    return Spec("C10", "clarify", f"How much the user spent in a quarter ({which}), which is not clear (which year, "
                "which months).", None, (QUARTER,), "Ask exactly which months they mean.",
                labels={"period": "quarter", "which": which})  # fmt: skip


# (maker, args, train count); validation: the first want of each template, once.
WANTS = (
    (trend, ("none",), 4), (trend, ("since_start_of_year",), 4), (highest_month, ("since_start_of_year",), 3),
    (highest_month, ("last_6_months",), 3),
    (usual_month, (False,), 7), (usual_month, (True,), 6),
    (latest_receipt, (False,), 7), (latest_receipt, (True,), 4),
    (share, ("last_month", False), 4), (share, ("this_month", False), 2), (share, ("since_start_of_year", False), 3),
    (share, ("last_month", True), 2), (share, ("since_start_of_year", True), 2),
    (shops_together, ("last_month", 2), 5), (shops_together, ("this_month", 2), 3),
    (shops_together, ("since_start_of_year", 2), 2), (shops_together, ("last_month", 3), 3),
    (categories_together, ("last_month", 2), 4), (categories_together, ("this_month", 2), 3),
    (categories_together, ("since_start_of_year", 2), 2), (categories_together, ("last_month", 3), 2),
    (yes_no, ("this_week", "item", "yes"), 2), (yes_no, ("last_week", "item", "yes"), 2),
    (yes_no, ("this_month", "item", "yes"), 1), (yes_no, ("yesterday", "item", "yes"), 1),
    (yes_no, ("this_week", "item", "no"), 1), (yes_no, ("last_week", "item", "no"), 1),
    (yes_no, ("this_month", "item", "no"), 1),
    (yes_no, ("last_week", "shop", "yes"), 2), (yes_no, ("this_month", "shop", "yes"), 2),
    (yes_no, ("yesterday", "shop", "yes"), 1), (yes_no, ("last_week", "shop", "no"), 1),
    (yes_no, ("this_month", "shop", "no"), 1),
    (week_parts, ("none", False), 4), (week_parts, ("since_start_of_year", False), 2),
    (week_parts, ("last_month", False), 2), (week_parts, ("none", True), 3), (week_parts, ("since_start_of_year", True), 2),
    (where_usually, (), 13),
    (price_history, (), 7), (pricier, ("since_start_of_year",), 4), (pricier, ("last_6_months",), 3),
    (week_vs_week, ("all",), 8), (week_vs_week, ("item",), 2), (week_vs_week, ("shop",), 2),
    (week_vs_week, ("category",), 1),
    (first_visit, (), 5), (new_things, ("last_month", False), 1), (new_things, ("since_start_of_year", False), 3),
    (new_things, ("this_month", False), 1), (new_things, ("last_month", True), 2), (new_things, ("this_month", True), 1),
    (only_once, ("none", False), 3), (only_once, ("since_start_of_year", False), 4), (only_once, ("none", True), 4),
    (receipt_stats, ("last_month", False), 3), (receipt_stats, ("this_month", False), 2),
    (receipt_stats, ("since_start_of_year", False), 2), (receipt_stats, ("last_month", True), 3),
    (receipt_stats, ("this_month", True), 1), (receipt_stats, ("since_start_of_year", True), 2),
    (top_day, ("last_month",), 3), (top_day, ("this_month",), 2), (named_day, (False,), 5), (named_day, (True,), 3),
    (quarter, (), 6),
)  # fmt: skip
TEMPLATES = ("M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9", "M10", "M11", "M12", "M13", "M14", "M15")
VALIDATION_WANTS = (
    (trend, ("none",)), (usual_month, (True,)), (latest_receipt, (False,)), (share, ("last_month", False)),
    (shops_together, ("last_month", 2)), (categories_together, ("last_month", 2)),
    (yes_no, ("last_week", "item", "no")), (week_parts, ("none", False)), (where_usually, ()),
    (pricier, ("last_6_months",)), (week_vs_week, ("all",)), (new_things, ("last_month", False)),
    (only_once, ("none", False)), (receipt_stats, ("last_month", False)), (named_day, (False,)), (quarter, ()),
)  # fmt: skip


def plan() -> list[dict]:
    """Every wanted spec, given to the users of its split in turn (a user who cannot make one passes it on)."""
    everyone = users()
    jobs, seen = [], set()
    for split in ("train", "validation"):
        pool = [(n, d) for n, s, d in everyone if s == split]
        wants = WANTS if split == "train" else tuple((maker, args, 1) for maker, args in VALIDATION_WANTS)
        turn = 0
        for index, (maker, args, count) in enumerate(wants):
            for copy in range(count):
                for attempt in range(len(pool) * 3):
                    number, data = pool[(turn + attempt) % len(pool)]
                    spec = maker(data, random.Random(f"{SEED}/{split}/{index}/{copy}/{attempt}"), *args)
                    spec = _hers(spec) if spec is not None else None
                    key = (number, spec.target, spec.description) if spec else None
                    if spec is not None and key not in seen:
                        seen.add(key)
                        jobs.append({"job_id": f"m-{split[0]}-{len(jobs)}", "user": number, "split": split,
                                     "today": data.today.isoformat(), "spec": asdict(spec)})
                        break
                else:
                    raise WordsError(f"{split}: no user can make {maker.__name__}{args}")
                turn += 1
    return [job for job in jobs if job["spec"]["template"] not in DROPPED]


# --- the WRITER's jobs and her review file ---


def writer_jobs(jobs: list[dict]) -> list[dict]:
    data = {n: d for n, _, d in users()}
    out = []
    for job in jobs:
        spec, d = job["spec"], data[job["user"]]
        out.append({"job_id": job["job_id"], "kind": spec["template"], "asks": spec["description"],
                    "must_mention_one_of_each": spec["mentions"], "reply_hint": spec["reply_hint"],
                    "answer": spec["labels"].get("answer"), "speaker": str(gender_of(job["user"])),
                    "user_shops": d.shops, "user_categories": sorted(d.categories), "user_items": d.items})  # fmt: skip
    return out


def write_jobs(jobs: list[dict], out_dir: Path = WRITE_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = writer_jobs(jobs)
    paths = []
    for start in range(0, len(written), PER_FILE):
        path = out_dir / f"jobs-{start // PER_FILE + 1}.json"
        path.write_text(json.dumps(written[start:start + PER_FILE], ensure_ascii=False, indent=1), encoding="utf-8")
        paths.append(path)
    return paths


def _reply(job: dict, spec: Spec, version: dict) -> str | None:
    if spec.kind == "sql":
        return spec.target
    if version["language"] == "english":
        return QUARTER_ENGLISH
    rng = random.Random(f"{SEED}/replies/{job['job_id']}/{version['question']}")
    return "CLARIFY: " + rng.choice(QUARTER_REPLIES)


def version_problems(job: dict, version: dict, held_out: tuple[str, ...] = ()) -> list[str]:
    spec = spec_from(job["spec"])
    reply = _reply(job, spec, version)
    found = problems(Version(version["language"], version["question"], None if spec.kind == "sql" else reply), spec,
                     _catalogue(job["user"]), held_out)  # fmt: skip
    found += [f"rejected spelling {w!r}" for w in REJECTED
              if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", version["question"], re.IGNORECASE)]  # fmt: skip
    if spec.template == "M3" and SAVED.search(version["question"]):
        found.append("M3 is the latest receipt by its date: say \"ekher fatoura\" alone, not the last one saved "
                     f"({SAVED.search(version['question']).group(0)!r})")
    return found


def review(versions: dict[str, list[dict]], jobs: list[dict], held_out: tuple[str, ...] | None = None) -> str:
    """Her review file: the flagged lines first (unsure, or failing a check), with why; then the rest by kind."""
    held_out = build.test_questions(None) if held_out is None else held_out
    by_id = {j["job_id"]: j for j in jobs}
    flagged, rest = [], defaultdict(list)
    for job_id, found in _known(versions, jobs).items():
        job = by_id[job_id]
        numbered = [(f"{n}", v) for n, v in enumerate(found, 1) if not v.get("removed")]  # her numbers kept
        numbered = [(f"{n}{'' if k == 0 else chr(96 + k)}", line) for n, v in numbered
                    for k, line in enumerate(kept_versions([v]))]  # her alternatives: 2a, 2b, ...
        for n, version in numbered:
            why = version_problems(job, version, held_out) + (
                [] if version.get("confident", True) else [version.get("why") or "writer unsure"])
            line = f"- `{job_id}.{n}` ({version['language']}) {version['question']}" + (" (hers)" if version.get("from_her") else "")
            if why:
                flagged.append(f"{line}  ⚠ {'; '.join(why)}  — {job['spec']['description']}")
            else:
                rest[job["spec"]["template"]].append(f"{line}  — {job['spec']['description']}")
    out = ["# New question kinds: questions to review (name only the wrong lines)", "",
           f"## Flagged ({len(flagged)})", "", *flagged, ""]  # fmt: skip
    for template in TEMPLATES:
        out += [f"## {template} ({len(rest[template])})", "", *rest[template], ""]
    return "\n".join(out)


def ft5_questions() -> tuple[str, ...]:
    """Fine-tune 5's test questions (read only to keep them out of training; never copied into data)."""
    from research.evaluation.ft5_sets import question_texts  # noqa: PLC0415

    return tuple(question_texts())


def test_leaks(question: str, tests: tuple[str, ...]) -> list[str]:
    """The test questions this training question would leak (ft5_leak's rule: the same question, or 8 words in a row)."""
    from research.evaluation.ft5_leak import leaks  # noqa: PLC0415

    return leaks(tests, [question, fixed_question(question)]) if tests else []


def kept_versions(found: list[dict]) -> list[dict]:
    """A job's versions as she reviewed them: the removed ones left out, and each of her alternatives an extra line
    in its version's language, marked as hers."""
    out = []
    for version in found:
        if version.get("removed"):
            continue
        out.append(version)
        out += [{"language": version["language"], "question": alternative, "confident": True, "from_her": True}
                for alternative in version.get("her_alternatives") or ()]
    return out


def _known(versions: dict[str, list[dict]], jobs: list[dict]) -> dict[str, list[dict]]:
    """The versions of the planned jobs; a dropped job's versions must all be removed."""
    planned = {j["job_id"] for j in jobs}
    for job_id, found in versions.items():
        if job_id not in planned and not all(v.get("removed") for v in found):
            raise WordsError(f"{job_id}: versions for a job that is not planned")
    if planned - set(versions):
        raise WordsError(f"versions for {len(planned & set(versions))} jobs, planned {len(planned)}")
    return {job_id: found for job_id, found in versions.items() if job_id in planned}


def _versions(write_dir: Path = WRITE_DIR) -> dict[str, list[dict]]:
    found = {}
    for path in sorted(write_dir.glob("versions-*.json")):
        found.update(json.loads(path.read_text(encoding="utf-8")))
    return found


# --- prepare and replay ---


def prepare(jobs_file: Path = JOBS_FILE) -> list[dict]:
    jobs = plan()
    settings = build.load_settings()
    if not settings.readonly_database_url:
        raise ValueError("Prepare requires the configured read-only database role")
    guard, rules = build.SqlGlotGuard(), build.SqlGlotQueryRules()
    data = {number: d for number, _, d in users()}
    for number in sorted({job["user"] for job in jobs}):
        user = data[number].user
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, build.ExpectedAnswersModel([]), user.today, Path(storage))
            user_id = seed_user(services, user)
            try:
                names = services.assistant.prompt_names(user_id)
                for job in (j for j in jobs if j["user"] == number):
                    job["names"] = asdict(names)
                    if job["spec"]["kind"] == "sql":
                        sql = rules.prepare(guard.check(job["spec"]["target"]), names, user.today)
                        result = services.assistant.run_query(user_id, sql)
                        job["rows"] = _rows(result)
                        job["values"] = [[str(v) for v in row] for row in result.rows[:20]]
                    else:
                        job["rows"], job["values"] = None, None
            finally:
                remove_user(services, user_id)
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(job, ensure_ascii=False) + "\n" for job in jobs), encoding="utf-8")
    return jobs


def empty(job: dict) -> bool:
    """No answer: left out, except a yes / no question's planned "no" (her Q6), which is the answer."""
    if job["spec"]["kind"] != "sql" or job["spec"]["labels"].get("answer") == "no":
        return False
    return not job["rows"]


def examples(jobs: list[dict], reviewed: dict[str, list[dict]], held_out: tuple[str, ...] = (),
             leak_tests: tuple[str, ...] = ()) -> tuple[list, dict]:  # fmt: skip
    reviewed = {job_id: found for job_id, found in reviewed.items()
                if any(j["job_id"] == job_id for j in jobs) or not all(v.get("removed") for v in found)}
    if set(reviewed) - {job["job_id"] for job in jobs}:
        raise WordsError("reviewed versions for jobs that are not planned")
    out, left = [], Counter()
    for job in jobs:
        if job["job_id"] not in reviewed:
            left["not reviewed"] += 1
            continue
        if empty(job):
            left["empty answer"] += 1
            continue
        spec = spec_from(job["spec"])
        for version in kept_versions(reviewed[job["job_id"]]):
            if near_duplicate(version["question"], held_out):
                left["near a test question"] += 1
                continue
            if leaked := test_leaks(version["question"], leak_tests):
                left["leaks a fine-tune 5 test question"] += 1
                LEAKED.append((job["job_id"], version["question"], leaked))
                continue
            found = version_problems(job, version)
            if found:
                raise WordsError(f"{job['job_id']}: {version['question']!r}: {'; '.join(found)}")
            labels = {**spec.labels, "template": spec.template, "kind": spec.kind, "language": version["language"],
                      "user": job["user"], "split": job["split"], "spec": job["job_id"], "result_rows": job["rows"],
                      "part": "new_kinds", **({"from_her": True} if version.get("from_her") else {})}  # fmt: skip
            prompt = build_prompt(version["question"], UserNames(**job["names"]), date.fromisoformat(job["today"]), (),
                                  gender=gender_of(job["user"]))  # fmt: skip
            out.append({"messages": [{"role": "user", "content": prompt},
                                     {"role": "assistant", "content": _reply(job, spec, version)}], "labels": labels})
    return out, dict(left)


LEAKED: list[tuple[str, str, list[str]]] = []  # the lines replay left out for leaking, with the leak


def replay(reviewed_file: Path = REVIEWED, jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR,
           held_out: tuple[str, ...] | None = None, leak_tests: tuple[str, ...] | None = None) -> dict:  # fmt: skip
    jobs = [json.loads(line) for line in jobs_file.read_text(encoding="utf-8").splitlines()]
    if [(j["job_id"], j["spec"]) for j in jobs] != [(j["job_id"], j["spec"]) for j in json.loads(json.dumps(plan()))]:
        raise WordsError("the saved jobs are not the plan: prepare again")
    held_out = build.test_questions(None) if held_out is None else held_out
    leak_tests = ft5_questions() if leak_tests is None else leak_tests
    LEAKED.clear()
    found, left = examples(jobs, json.loads(reviewed_file.read_text(encoding="utf-8")), held_out, leak_tests)
    out = {"train": [], "validation": []}
    for example in found:
        out[example["labels"]["split"]].append(example)
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"new_kinds_{split}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {split: dict(sorted(Counter(r["labels"]["template"] for r in rows).items())) for split, rows in out.items()} | {
        "left out": left}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--plan", "--write", "--review", "--prepare", "--replay"):
        mode.add_argument(flag, action="store_true")
    parser.add_argument("--out", type=Path, default=REVIEW_FILE, help="--review: where to write (default: her file)")
    args = parser.parse_args(argv)
    if args.plan or args.write:
        jobs = plan()
        PLAN_FILE.parent.mkdir(parents=True, exist_ok=True)
        PLAN_FILE.write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
        print(len(jobs), "jobs:", dict(Counter((j["split"], j["spec"]["template"]) for j in jobs)))
        if args.write:
            print([p.name for p in write_jobs(jobs)])
    elif args.review:
        args.out.write_text(review(_versions(), plan()), encoding="utf-8")
        print("written", args.out)
    elif args.prepare:
        saved = prepare()
        print(len(saved), "jobs; empty answers:", [j["job_id"] for j in saved if empty(j)])
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
