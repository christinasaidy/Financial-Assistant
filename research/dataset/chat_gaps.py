"""Batch 5: the chat turns the audits found missing (her answers of 2026-11-23; raw/batch5/chat_gaps/decisions.md).

    python -m research.dataset.chat_gaps --plan      # -> raw/batch5/chat_gaps/plan.json (the chats to write)
    python -m research.dataset.chat_gaps --prepare   # seed each user, run every new turn's SQL as the app would
    python -m research.dataset.chat_gaps --review    # the WRITER's versions -> raw/batch5/chat_gaps_review.md
    python -m research.dataset.chat_gaps --replay    # her reviewed versions -> data/batch5/chat_gaps_{split}.jsonl

Every chat starts with one of her approved lines (batches 3-4, part 4's N7) and its own gold reply; the new turns
are the WRITER's, reviewed by her; every new SQL is built by code from the earlier turn's own pieces, so it looks
exactly like a standalone one. The last turn of a chat is its example (the earlier ones are its history).

- G1A, after a comparison (N7: one item / shop / category, this month against last month; T13: an item at two shops),
  a new item, shop or category ("w 3al groceries?", "w el labneh?"): the same comparison, the filter replaced;
- G1B, a new side ("w ma3 Bou Khalil?", "w ma3 aylul?"): ADDED as a third side (her Q1);
- G1K, "w 3al akel?" after a comparison: akel is eating out or groceries ("idk", her), so ask which (genders.AKEL);
- G2A, "honik / la 3endon" = the one shop the nearest earlier turn filtered on, also when a turn without a shop came
  in between (her Q4); G2C, "honik" after a turn that named two shops: CLARIFY naming them, her pharmacy forms (Q3);
- G2B, "3and el tene / el tene" = the other of two shops named earlier (Q5); G2N, with no pair earlier: the place
  question back; G2M, "w bi kanoun el tene?" stays a month (Q5's contrasts);
- G3, back to an older turn: "w el <item> <period>?" takes what it leaves out from the turn that named the item
  (Q6), and "berja3 la awal su2al" (her forms, Q7) asks the first question again, with anything new replacing its
  part; "mnerja3 la ekher su2al sa2altek ye" (back to the last question) only after a refused turn in between;
- G4, "hedek el mat3am / that restaurant" = the restaurant, fast food or cafe the nearest earlier turn named;
  G4N, with none earlier, and G4S, after a shop that is not one: the stored question back (her Q8).
Her rule for every new line: no English-style topic fronting ("tawouk, mn 3and aya ma7al ...?"); a time first is
fine.
"""

import argparse
import json
import random
import re
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import date
from pathlib import Path

from app.domain.assistant.prompt import Exchange, UserNames, build_prompt

from research.dataset import batch5, build, periods
from research.dataset import templates as t
from research.dataset.answers_build import REJECTED
from research.dataset.checks import near_duplicate
from research.dataset.genders import AKEL, FORMS, PHARMACIES
from research.dataset.rerender import read_prompt
from research.dataset.users import gender_of, remove_user, seed_user

RAW_DIR = build.RAW_DIR / "batch5" / "chat_gaps"
PLAN_FILE = RAW_DIR / "plan.json"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
VERSIONS_FILE = RAW_DIR / "versions.json"  # the WRITER's lines
REVIEWED = RAW_DIR / "reviewed.json"  # her reviewed lines (replay reads only these)
REVIEW_FILE = build.RAW_DIR / "batch5" / "chat_gaps_review.md"
SAMPLE_FILE = build.RAW_DIR / "batch5" / "chat_gaps_sample30.md"
DATA_DIR = build.DATA_DIR / "batch5"
SEED = "fyp-dataset/batch5-chat-gaps"
COUNTS = {"train": {"G1A-N7": 4, "G1A-T13": 2, "G1B-N7": 3, "G1B-T13": 3, "G2A": 4, "G2A-older": 2, "G2C": 2,
                    "G2B": 5, "G2N": 1, "G2M": 1, "G3": 5, "G3-back": 2, "G3-back-period": 1, "G3-last": 2,
                    "G4": 5, "G4N": 1, "G4S": 1, "G1K-N7": 5},
          "validation": {"G1A-N7": 1, "G1B-N7": 1, "G2A": 1, "G2B": 1, "G3-back-period": 1, "G4N": 1}}  # fmt: skip
EATING_OUT = ("restaurant", "fast_food", "cafe")  # "hedek el mat3am" points to one of these (her Q8: else ask back)
RESTAURANT_BACK, RESTAURANT_BACK_ENGLISH = "CLARIFY: ayya ma7al bel zabt?", "CLARIFY: Which restaurant do you mean?"
AKEL_ENGLISH = "CLARIFY: Do you mean eating out or groceries?"
# Her form of the comparison (her note on b5-cg-t-6.1): her line, approved as she wrote it; X an item or category
# the user bought in both months, in a word from her approved lines. English: the WRITER's line.
HER_FORMS = ("aya shaher sarafet aktar 3al {x}, heda aw li ablo?", "aya shaher dafa3et aktar 7a2 {x}, heda aw li ablo?",
             "aya shaher dafa3et aktar 3al {x}, heda aw li ablo?")
HER_ITEMS = (("item", "bread", "khebez"), ("item", "laban", "laban"), ("item", "coffee", "2ahwe"), ("item", "fuel", "benzine"),
             ("item", "tawouk", "tawouk"), ("item", "sushi", "sushi"), ("item", "manakish", "mana2ish"),
             ("item", "tuna", "ton"), ("item", "olives", "zaytoun"), ("item", "feta", "feta"),
             ("category", "Groceries", "groceries"), ("category", "Shopping", "shopping"),
             ("category", "Transport", "transport"), ("category", "Dining", "mata3em"))
# Her edits of her-form first turns in her review (chat_gaps_review_more.md, 2026-11-23): chat -> {line: her line}
HER_FIRST_EDITS = {
    "b5-cg-h-0": {"aya shaher dafa3et aktar 7a2 khebez, heda aw li ablo?": "aya shaher dafa3et aktar 7a2 khobez, heda aw li ablo?",
                  "aya shaher dafa3et aktar 3al khebez, heda aw li ablo?": "aya shaher dafa3et aktar 3al khebz, heda aw li ablo?"},
    "b5-cg-h-7": {"aya shaher dafa3et aktar 7a2 tawouk, heda aw li ablo?":
                  "aya shaher dafa3et aktar 7a2 tawouk, hayda shaher aw li ablo?",
                  "aya shaher dafa3et aktar 3al tawouk, heda aw li ablo?": "aya shaher dafa3et aktar 3al tawouk, ekher shaher aw halae?"},
}  # fmt: skip
MORE = {"G1A": 3, "G1B": 3, "G1K": 2}  # her-form chats (train), ids b5-cg-h-N  # "akel" (food) is either (her "idk", 2026-11-23)
VERSIONS = ("arabizi", "arabizi", "arabizi", "english")  # 3 Arabizi or mixed, 1 English, as part 1
N7_SPAN = ("receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '1 month' "
           "AND receipt_date < date_trunc('month', CURRENT_DATE) + INTERVAL '1 month'")  # fmt: skip
NEW_PERIODS = ("this_month", "last_month", "this_week", "last_week")
PLACE_BACK, PLACE_BACK_ENGLISH = FORMS[10].man, "CLARIFY: Which shop do you mean?"  # "aya mahal azdak?"
_ARABIC = re.compile(r"[؀-ۿ]")
# Her fronting rule (2026-11-23): what may come before the first comma or colon of an Arabizi line.
_OPENER = re.compile(r"^(tab|ok|okay|merci|ya3ne|bas|bs|w|la2|eh|"
                     r"(el|hal|he|heda|hayda|hay|haydik|haydi|ekher|mn|men)\b.*\b(shaher|sene|jemaa|jem3a|osbou3|"
                     r"eshhor|shhour|madi|madye|mara2|ata3|mar2it|abla|hala2|halla2)|berja3 la awal su2al)$", re.I)  # fmt: skip
_QUESTION_FIRST = re.compile(r"^(aday|adday|adey|adesh|adeysh|addesh|2adesh|adde|shu|sho|aya|bi aya|aymta|wen|wain|"
                             r"wayn|kam|kif|2ele|3edele|samile|farjine|how|what|which|when|where|did|and|w )", re.I)  # fmt: skip


class ChatGapError(ValueError):
    """A plan, a written line or a reviewed line that does not fit."""


# --- the first turns: her approved lines ---


def _n7_rows(data_dir: Path = build.DATA_DIR) -> dict[str, list[dict]]:
    """Part 4's N7 lines (one item / shop / category, this month against last month), by spec."""
    found = defaultdict(list)
    for split in ("train", "validation"):
        for line in (data_dir / "batch5" / f"kinds_{split}.jsonl").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row["labels"]["template"] == "N7" and row["labels"]["kind"] == "sql":
                found[row["labels"]["spec"]].append(row)
    return found


def _first_from_n7(rows: list[dict]) -> dict:
    labels = rows[0]["labels"]
    what = labels["compared"]
    return {"who": "stored", "spec": labels["spec"], "template": "N7", "reply": rows[0]["messages"][1]["content"],
            "versions": [[r["labels"]["language"], read_prompt(r["messages"][0]["content"]).question] for r in rows],
            "compared": what, "name": labels[what], "user": labels["user"], "split": labels["split"]}  # fmt: skip


def _first_from_stored(s: batch5.Stored) -> dict:
    return {"who": "stored", "spec": s.spec, "template": s.template, "reply": s.target,
            "versions": [list(v) for v in s.versions], "user": s.user}  # fmt: skip


# --- the SQL of the new turns, from the earlier turn's own pieces ---


def _n7_target(compared: str, name: str, span: str) -> str:
    view, amount, condition = {"item": ("purchases", "line_total", t.item_is(name)),
                               "shop": ("receipts", "total", f"vendor = {t.quoted(name)}"),
                               "category": ("category_spending", "amount", f"category = {t.quoted(name)}")}[compared]
    return (f"SELECT date_trunc('month', receipt_date) AS month, currency, SUM({amount}) AS total_spent, "
            f"SUM({amount}_usd) AS total_spent_usd FROM {view}{t._where(condition, span)} "
            "GROUP BY month, currency ORDER BY month, currency")  # fmt: skip


def _t13_parts(stored: batch5.Stored) -> tuple[str, list[str]] | None:
    """A T13 line with no period: its item and its two shops (its gold must be rebuilt exactly from them)."""
    labels = stored.labels
    if labels.get("period") not in (None, "none") or len(labels.get("shops", [])) != 2:
        return None
    unit = _unit_of(stored.target)
    if unit is None or _t13_target(labels["item"], unit, labels["shops"]) != stored.target:
        return None
    return labels["item"], list(labels["shops"])


def _unit_of(sql: str) -> str | None:
    if "size_unit IN ('g', 'ml')" in sql:
        return "g"
    if "size_unit = 'pcs'" in sql:
        return "pcs"
    if "size_amount IS NULL" in sql:
        return "none"
    return None


def _t13_target(item: str, unit: str, shops: list[str]) -> str:
    """templates.t13_compare_shops's SQL for an item, its size unit and its shops (no period)."""
    if unit == "g":
        price, column, condition = f"{t.UNIT_PRICE} / size_amount * 100", "average_price_per_100", "size_unit IN ('g', 'ml')"
    elif unit == "pcs":
        price, column, condition = f"{t.UNIT_PRICE} / size_amount", "average_price_per_piece", "size_unit = 'pcs'"
    else:
        price, column, condition = t.UNIT_PRICE, "average_price", "size_amount IS NULL"
    shops_in = ", ".join(t.quoted(s) for s in shops)
    return (f"SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG({price}), 2) AS {column} FROM purchases"
            f"{t._where(t.item_is(item), f'vendor IN ({shops_in})', condition)} GROUP BY vendor, currency, size_unit")


def _sold_at(data, item: str, unit: str) -> set[str]:
    """The shops that sold the item in that size unit (g / ml together, as T13)."""
    units = {"g": ("g", "ml"), "pcs": ("pcs",), "none": (None,)}[unit]
    return {r.shop for r, line in data.lines if line.item == item and line.size_unit in units}


def _period(name: str, today: date) -> periods.Period:
    return {"this_month": periods.this_month, "last_month": periods.last_month, "this_week": periods.this_week,
            "last_week": periods.last_week}[name](today)  # fmt: skip


def _new_period(data, avoid: str, has, rng: random.Random) -> periods.Period | None:
    """Another of the four everyday periods (not `avoid`, the earlier turn's SQL period) in which `has` holds."""
    options = [_period(n, data.today) for n in NEW_PERIODS]
    options = [p for p in options if p.sql != avoid and has(p)]
    return rng.choice(options) if options else None


def _shop_has(data, shop: str):
    return lambda p: any(r.shop == shop for r in data.receipts_in(p))


def _item_has(data, item: str):
    return lambda p: bool(data.bought(p, item))


# --- the kinds of chat ---


def _g1a_n7(data, first: dict, rng) -> dict | None:
    compared, name = first["compared"], first["name"]
    span_months = (periods.last_month(data.today), periods.this_month(data.today))
    if compared == "item":
        pool = {line.item for p in span_months for line in data.bought(p) if not batch5._is_bill(data, line.item)} - {name}
    elif compared == "shop":
        pool = {r.shop for p in span_months for r in data.receipts_in(p) if not batch5._is_bill(data, r.shop)} - {name}
    else:
        shared = set(data.catalogue.default_categories) | set(data.user.private_categories)
        pool = ({line.category or r.category for p in span_months for r in data.receipts_in(p) for line in r.lines}
                & shared) - {name, "Tax, discounts & rounding", "Uncategorized"}  # fmt: skip
    if not pool:
        return None
    other = rng.choice(sorted(pool))
    return {"who": "new", "kind": "sql", "reply": _n7_target(compared, other, N7_SPAN),
            "say": f"And on {other}? (the same two months)", "labels": {"new": other, "compared": compared}}


def _g1b_n7(data, first: dict, rng) -> dict | None:
    compared, name = first["compared"], first["name"]
    months = []
    for back in (2, 3, 4):
        month = (data.today.month - back - 1) % 12 + 1
        p = periods.named_month(data.today, month)
        if p.start < data.first_day:
            continue
        if compared == "item":
            ok = bool(data.bought(p, name))
        elif compared == "shop":
            ok = any(r.shop == name for r in data.receipts_in(p))
        else:
            ok = any((line.category or r.category) == name for r in data.receipts_in(p) for line in r.lines)
        if ok:
            months.append((month, p))
    if not months:
        return None
    month, p = rng.choice(months)
    return {"who": "new", "kind": "sql", "reply": _n7_target(compared, name, f"(({N7_SPAN}) OR ({p.sql}))"),
            "say": f"And {periods.MONTHS[month - 1]} too? (added as a third month)",
            "labels": {"added_month": month, "compared": compared}}  # fmt: skip


def _g1a_t13(data, first: dict, parts, rng) -> dict | None:
    item, shops = parts
    options = []
    for other in data.items:
        if other == item:
            continue
        for unit in ("g", "pcs", "none"):
            if set(shops) <= _sold_at(data, other, unit):
                options.append((other, unit))
    if not options:
        return None
    other, unit = rng.choice(sorted(options))
    return {"who": "new", "kind": "sql", "reply": _t13_target(other, unit, shops),
            "say": f"And {other}? (the same two shops)", "labels": {"new": other}}


def _g1b_t13(data, first: dict, parts, rng) -> dict | None:
    item, shops = parts
    unit = _unit_of(first["reply"])
    third = sorted(_sold_at(data, item, unit) - set(shops))
    if not third:
        return None
    shop = rng.choice(third)
    return {"who": "new", "kind": "sql", "reply": _t13_target(item, unit, [*shops, shop]),
            "say": f"And at {shop} too? (added as a third shop)", "labels": {"added_shop": shop}}


def _measure_target(measure: str, shop: str, period_sql: str) -> str:
    return batch5._target("receipts", measure, f"vendor = {t.quoted(shop)}", period_sql)


NOT_A_PLACE = ("taxi", "delivery", "utility", "subscription")  # "honik" (there) is a place: not a ride or delivery app


def _a_place(data, shop: str | None) -> bool:
    return bool(shop) and not batch5._is_bill(data, shop) and data.shop(shop).kind not in NOT_A_PLACE


def _g2a(data, first: batch5.Stored, rng) -> dict | None:
    shop = batch5._shop_name(first.what)
    if not _a_place(data, shop):
        return None
    other = "times" if batch5._measure(first) == "money" else "money"
    p = _new_period(data, first.period, _shop_has(data, shop), rng)
    if p is None:
        return None
    said = "how many times they went there" if other == "times" else "how much they spent there"
    return {"who": "new", "kind": "sql", "reply": _measure_target(other, shop, p.sql),
            "say": f"And {said} ('honik'), {p.description}", "labels": {"shop": shop, "period": p.kind}}


def _plain_turn(stored: list[batch5.Stored], first: batch5.Stored, rng, item_ok: bool) -> batch5.Stored | None:
    """Another of the user's approved lines with no shop (a total, or an item), to come in between."""
    pool = [s for s in stored if s.spec != first.spec and batch5._usable(s) and not batch5._shop_name(s.what)
            and (item_ok or not batch5._item_name(s.what))]  # fmt: skip
    return rng.choice(pool) if pool else None


def _g2a_older(data, first, stored, rng) -> tuple[dict, dict] | None:
    shop = batch5._shop_name(first.what)
    middle = _plain_turn(stored, first, rng, item_ok=True)
    if not _a_place(data, shop) or middle is None:
        return None
    p = _new_period(data, "", _shop_has(data, shop), rng)
    if p is None:
        return None
    measure = "times" if batch5._measure(first) == "money" else "money"  # never turn 1 asked again
    said = "how many times they went" if measure == "times" else "how much they spent"
    return (_first_from_stored(middle),
            {"who": "new", "kind": "sql", "reply": _measure_target(measure, shop, p.sql),
             "say": f"And {said} 'there' ({shop}, from two turns back), {p.description}",
             "labels": {"shop": shop, "period": p.kind}})  # fmt: skip


def _g2b(data, first: dict, parts, rng) -> tuple[dict, dict] | None:
    _, shops = parts
    one, other = rng.sample(shops, 2)
    measure = rng.choice(("money", "times"))
    p = _new_period(data, "", lambda q: _shop_has(data, one)(q) and _shop_has(data, other)(q), rng)
    if p is None:
        return None
    said = "how much they spent at" if measure == "money" else "how many times they went to"
    return ({"who": "new", "kind": "sql", "reply": _measure_target(measure, one, p.sql),
             "say": f"{said.capitalize()} {one}, {p.description}", "labels": {"shop": one, "period": p.kind}},
            {"who": "new", "kind": "sql", "reply": _measure_target(measure, other, p.sql),
             "say": f"And at the other one ('3and el tene': {other})", "labels": {"shop": other}})  # fmt: skip


def _g4(kind: str, data, first: batch5.Stored, rng, stored: list[batch5.Stored]) -> dict | tuple[dict, dict] | None:
    """Her ruling (2026-11-23): "hedek el mat3am / cafe" points back to a place named a few turns EARLIER (right after
    it, people say honik / 3endon), so another of her approved lines comes in between: one with no shop, or a refused
    one. The ask-back cases keep two turns."""
    shop = batch5._shop_name(first.what)
    eating = bool(shop) and data.shop(shop).kind in EATING_OUT
    if kind == "G4":
        if not eating:
            return None
        middle = _refused_turn(stored, rng) if rng.random() < 0.4 else _plain_turn(stored, first, rng, item_ok=True)
        turn = _g2a(data, first, rng)
        if middle is None or turn is None:
            return None
        turn["say"] = turn["say"].replace("('honik')", "('hedek el mat3am / cafe': that place, two turns back)")
        return _first_from_stored(middle), turn
    back = {"who": "new", "kind": "clarify", "reply": RESTAURANT_BACK, "english_reply": RESTAURANT_BACK_ENGLISH,
            "labels": {}}  # fmt: skip
    if kind == "G4N" and not shop and batch5._item_name(first.what) is None:
        return {**back, "say": "How much / how often at 'that restaurant', with no restaurant earlier: ask which"}
    if kind == "G4S" and shop and not eating and not batch5._is_bill(data, shop):
        return {**back, "say": f"How much / how often at 'that restaurant', after {shop} (not a restaurant): ask which"}
    return None


def _g2m(data, first: batch5.Stored, rng) -> dict | None:
    item = batch5._item_name(first.what)
    january = periods.named_month(data.today, 1)
    if not item or data.today.month == 1 or january.start < data.first_day or not data.bought(january, item):
        return None
    return {"who": "new", "kind": "sql", "reply": batch5._target(first.view, batch5._measure(first), first.what,
                                                                 january.sql),
            "say": "And in January ('kanoun el tene': a month, not 'the other one')", "labels": {"month": 1}}  # fmt: skip


def _refused_turn(stored: list[batch5.Stored], rng) -> batch5.Stored | None:
    pool = [s for s in stored if s.kind == "unsupported"]
    return rng.choice(sorted(pool, key=lambda s: s.spec)) if pool else None


def _g3(data, first, stored, rng, back: str | None) -> tuple[dict, dict] | None:
    item = batch5._item_name(first.what)
    middle = _refused_turn(stored, rng) if back == "last" else _plain_turn(stored, first, rng, item_ok=False)
    if not item or middle is None or batch5._is_bill(data, item):
        return None
    middle = _first_from_stored(middle)
    if back == "same":
        return middle, {"who": "new", "kind": "sql", "reply": first.target,
                        "say": "Back to my first question ('berja3 la awal su2al'): asked again", "labels": {}}
    p = _new_period(data, first.period, _item_has(data, item), rng)
    if p is None:
        return None
    reply = batch5._target(first.view, batch5._measure(first), first.what, p.sql)
    say = {"period": f"Back to my first question ('berja3 la awal su2al'), but {p.description}",
           "last": f"Back to the last question asked ('mnerja3 la ekher su2al'; a refused turn in between), but {p.description}",
           None: f"And {item} (from two turns back), {p.description}: the first turn's measure"}[back]
    return middle, {"who": "new", "kind": "sql", "reply": reply, "say": say, "labels": {"item": item, "period": p.kind}}


def plan(stored=None, data_dir: Path = build.DATA_DIR) -> list[dict]:
    """The chats, in a fixed order; each first turn is used once per kind of chat, users in turn."""
    stored = stored or batch5.load_stored()
    n7 = [_first_from_n7(rows) for _, rows in sorted(_n7_rows(data_dir).items())]
    jobs = []
    for split, users in (("train", batch5.TRAIN), ("validation", batch5.VALIDATION)):
        rng = random.Random(f"{SEED}/{split}")
        turn = 0
        for kind, count in COUNTS[split].items():
            used = set()
            for index in range(count):
                job = None
                for _ in range(len(users) * 2):
                    number = users[turn % len(users)]
                    turn += 1
                    job = _job(kind, number, split, stored, n7, used, rng)
                    if job:
                        break
                if job is None:
                    raise ChatGapError(f"{split}: no first turn allows a {kind} chat")
                job["job_id"] = f"b5-cg-{split[0]}-{len(jobs)}"
                used.add(job["turns"][0]["spec"])
                jobs.append(job)
    return jobs + her_form_jobs()


def _bought_both(data, compared: str, name: str) -> bool:
    for p in (periods.last_month(data.today), periods.this_month(data.today)):
        if compared == "item" and not data.bought(p, name):
            return False
        if compared == "category" and not any((line.category or r.category) == name for r in data.receipts_in(p)
                                              for line in r.lines):  # fmt: skip
            return False
    return True


def her_form_jobs() -> list[dict]:
    """Chats whose first turn is her own form of the comparison, then the usual G1 follow-ups."""
    rng = random.Random(f"{SEED}/her-form")
    users = list(batch5.TRAIN)
    jobs, turn = [], 0
    for gap, count in MORE.items():
        for _ in range(count):
            job = None
            for _ in range(len(users)):
                number = users[turn % len(users)]
                turn += 1
                data = batch5.user_data(number)
                options = [(c, n, w) for c, n, w in HER_ITEMS if _bought_both(data, c, n)]
                if not options:
                    continue
                compared, name, word = rng.choice(options)
                usable = HER_FORMS if compared == "item" else tuple(f for f in HER_FORMS if "7a2" not in f)  # "7a2" is a price
                forms = [usable[(len(jobs) + k) % len(usable)].format(x=word) for k in range(3)]
                edits = HER_FIRST_EDITS.get(f"b5-cg-h-{len(jobs)}", {})
                forms = [edits.get(f, f) for f in forms]
                on = name.lower() if compared == "category" else name
                first = {"who": "stored", "spec": f"her-form-{len(jobs)}", "template": "N7", "her_form": True,
                         "reply": _n7_target(compared, name, N7_SPAN), "compared": compared, "name": name,
                         "user": number, "split": "train",
                         "versions": [["arabizi", f] for f in forms] + [["english", f"Did I spend more on {on} this month or last month?"]]}
                if gap == "G1K":
                    if name in ("Dining", "Groceries"):
                        continue
                    follow = {"who": "new", "kind": "clarify", "reply": AKEL.man, "english_reply": AKEL_ENGLISH,
                              "labels": {}, "say": "And on 'akel' (food): eating out or groceries? Ask which"}
                else:
                    follow = (_g1a_n7 if gap == "G1A" else _g1b_n7)(data, first, rng)
                if follow:
                    job = {"gap": gap, "kind": f"{gap}-her", "user": number, "split": "train",
                           "today": data.today.isoformat(), "turns": [first, follow], "job_id": f"b5-cg-h-{len(jobs)}"}
                    break
            if job is None:
                raise ChatGapError(f"no user allows a {gap} chat in her form")
            jobs.append(job)
    return jobs


def _job(kind: str, number: int, split: str, stored, n7, used: set, rng) -> dict | None:
    data = batch5.user_data(number)
    mine = sorted(stored[number], key=lambda s: s.spec)
    rng.shuffle(mine)
    gap = kind.split("-")[0]
    if gap in ("G4N", "G4S"):
        gap = "G4"
    base = {"gap": kind.split("-")[0], "kind": kind, "user": number, "split": split, "today": data.today.isoformat()}
    if kind.endswith("N7"):
        for first in [f for f in n7 if f["user"] == number and f["spec"] not in used]:
            if gap == "G1K":
                if first["name"] in ("Dining", "Groceries"):  # already one of the two
                    continue
                return {**base, "turns": [first, {"who": "new", "kind": "clarify", "reply": AKEL.man,
                                                  "english_reply": AKEL_ENGLISH, "labels": {},
                                                  "say": "And on 'akel' (food): eating out or groceries? Ask which"}]}
            turn = (_g1a_n7 if gap == "G1A" else _g1b_n7)(data, first, rng)
            if turn:
                return {**base, "turns": [first, turn]}
        return None
    for s in mine:
        if s.spec in used:
            continue
        if kind in ("G1A-T13", "G1B-T13", "G2C", "G2B"):
            parts = _t13_parts(s) if s.template == "T13" else None
            if parts is None:
                continue
            first = _first_from_stored(s)
            if kind == "G2C":
                x, y = parts[1]
                clarify = {"who": "new", "kind": "clarify", "reply": PHARMACIES.man.format(x=x, y=y),
                           "english_reply": f"CLARIFY: {x} or {y}?", "labels": {"shops": parts[1]},
                           "say": f"And how much they spent / how often they went 'there' (two shops earlier: ask which)"}
                return {**base, "turns": [first, clarify]}
            if kind == "G2B":
                found = _g2b(data, first, parts, rng)
                if found:
                    return {**base, "turns": [first, *found]}
                continue
            turn = (_g1a_t13 if kind == "G1A-T13" else _g1b_t13)(data, first, parts, rng)
            if turn:
                return {**base, "turns": [first, turn]}
            continue
        if not batch5._usable(s):
            continue
        if kind in ("G2A", "G2A-older", "G2N") and batch5._shop_name(s.what):
            if kind == "G2A" and (turn := _g2a(data, s, rng)):
                return {**base, "turns": [_first_from_stored(s), turn]}
            if kind == "G2A-older" and (found := _g2a_older(data, s, stored[number], rng)):
                return {**base, "turns": [_first_from_stored(s), *found]}
            if kind == "G2N":
                back = {"who": "new", "kind": "clarify", "reply": PLACE_BACK, "english_reply": PLACE_BACK_ENGLISH,
                        "say": "And at the other one ('3and el tene'), with only one shop earlier: ask which shop",
                        "labels": {}}  # fmt: skip
                return {**base, "turns": [_first_from_stored(s), back]}
        if gap == "G4" and (found := _g4(kind, data, s, rng, stored[number])):
            return {**base, "turns": [_first_from_stored(s), *(found if isinstance(found, tuple) else (found,))]}
        if kind == "G2M" and batch5._item_name(s.what) and (turn := _g2m(data, s, rng)):
            return {**base, "turns": [_first_from_stored(s), turn]}
        if gap == "G3" and batch5._item_name(s.what):
            back = {"G3": None, "G3-back": "same", "G3-back-period": "period", "G3-last": "last"}[kind]
            if found := _g3(data, s, stored[number], rng, back):
                return {**base, "turns": [_first_from_stored(s), *found]}
    return None


# --- prepare: every new SQL through the app ---


def prepare(jobs_file: Path = JOBS_FILE) -> list[dict]:
    jobs = plan()
    settings = build.load_settings()
    if not settings.readonly_database_url:
        raise ValueError("Prepare requires the configured read-only database role")
    guard, rules = build.SqlGlotGuard(), build.SqlGlotQueryRules()
    for number in sorted({j["user"] for j in jobs}):
        user = batch5.user_data(number).user
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, build.ExpectedAnswersModel([]), user.today, Path(storage))
            user_id = seed_user(services, user)
            try:
                names = services.assistant.prompt_names(user_id)
                for job in (j for j in jobs if j["user"] == number):
                    job["names"] = asdict(names)
                    for turn in job["turns"]:
                        if turn["kind" if "kind" in turn else "who"] == "sql":
                            result = services.assistant.run_query(user_id, rules.prepare(guard.check(turn["reply"]),
                                                                                         names, user.today))  # fmt: skip
                            turn["rows"] = sum(1 for row in result.rows if any(v not in (None, 0) for v in row))
            finally:
                remove_user(services, user_id)
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in jobs), encoding="utf-8")
    return jobs


def load_jobs(jobs_file: Path = JOBS_FILE) -> list[dict]:
    return [json.loads(line) for line in jobs_file.read_text(encoding="utf-8").splitlines()]


def kept(jobs: list[dict]) -> list[dict]:
    """The chats whose last turn has an answer (an empty one is left out, as in every part)."""
    return [j for j in jobs if j["turns"][-1]["kind"] != "sql" or j["turns"][-1].get("rows", 0) > 0]


# --- the written lines and their checks ---


def fronted(question: str) -> bool:
    """Her rule: an Arabizi line must not start with a topic before a comma or colon ("tawouk, mn wen ...?")."""
    found = re.match(r"^([^,:?]+)[,:]", question)
    if not found or len(found.group(1).split()) > 5:
        return False
    head = re.sub(r"^((tab|tayeb|ok|okay|merci|w|bas|bs)\s+)+", "", found.group(1).strip(), flags=re.IGNORECASE)
    return not (_OPENER.match(head) or _QUESTION_FIRST.match(head))


def line_problems(language: str, question: str) -> list[str]:
    found = []
    if language not in ("arabizi", "mixed", "english"):
        found.append(f"unknown language {language!r}")
    if not question.strip() or len(question) > 300:
        found.append("blank or too long")
    if _ARABIC.search(question):
        found.append("Arabic script")
    found += [f"rejected spelling {w!r}" for w in REJECTED
              if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", question, re.IGNORECASE)]  # fmt: skip
    if language != "english" and fronted(question):
        found.append("a topic first (her no-fronting rule)")
    return found


def _new_turns(job: dict) -> list[dict]:
    return [t_ for t_ in job["turns"] if t_["who"] == "new"]


def _stored_question(turn: dict, n: int, language: str) -> tuple[str, str]:
    """The stored version a version uses: English for the English one, otherwise the Arabizi / mixed ones in turn."""
    def usable(v) -> bool:  # an approved version with a spelling rejected since is not used
        return not any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", v[1], re.IGNORECASE) for w in REJECTED)

    if language == "english":
        found = [v for v in turn["versions"] if v[0] == "english" and usable(v)]
    else:
        found = [v for v in turn["versions"] if v[0] != "english" and usable(v)]
    language, question = found[n % len(found)]
    return language, question


def check_versions(jobs: list[dict], versions: dict) -> None:
    by_id = {j["job_id"]: j for j in jobs}
    if set(versions) != set(by_id):
        raise ChatGapError(f"versions for {sorted(set(versions) ^ set(by_id))[:5]} do not match the plan")
    for job_id, found in versions.items():
        job = by_id[job_id]
        head = found[: len(VERSIONS)]
        if len(head) != len(VERSIONS) or [v["language"] == "english" for v in head] != [x == "english" for x in VERSIONS] \
                or any(v["language"] == "english" for v in found[len(VERSIONS):]):
            raise ChatGapError(f"{job_id}: {len(VERSIONS)} versions, the last one English (more after it only in Arabizi)")
        for v in found:
            if len(v["lines"]) != len(_new_turns(job)):
                raise ChatGapError(f"{job_id}: a line for each new turn")
            for line in v["lines"]:
                if bad := line_problems(v["language"], line):
                    raise ChatGapError(f"{job_id}: {line!r}: {bad}")


def review(jobs: list[dict], versions: dict) -> str:
    """Her review file: the flagged lines first (unsure, with why), each with the chat it sits in; then the rest."""
    by_id = {j["job_id"]: j for j in jobs}
    flagged, rest = [], defaultdict(list)
    for job_id, found in versions.items():
        job = by_id[job_id]
        for n, v in enumerate(found):
            chat = []
            news = iter(v["lines"])
            for turn in job["turns"]:
                if turn["who"] == "stored":
                    chat.append(f"_{_stored_question(turn, n, v['language'])[1]}_ (yours)")
                else:
                    chat.append(f"**{next(news)}**")
            meaning = " / ".join(t_["say"] for t_ in _new_turns(job))
            entry = f"- `{job_id}.{n + 1}` ({v['language']}) {'  →  '.join(chat)}  — {meaning}"
            if not v.get("confident", True):
                flagged.append(f"{entry}  ⚠ {v.get('why', 'writer unsure')}")
            else:
                rest[job["gap"]].append(entry)
    out = ["# Chat gaps G1-G4: lines to review (name only the wrong ones)", "",
           "Each line is a chat: your approved first turn in _italics_, then the new turns in **bold**, then what the",
           "new turns mean. Every new line follows your rule: no topic first (\"tawouk, mn wen ...?\"); a time first is fine.",
           "", f"## Flagged ({len(flagged)})", "", *flagged, ""]  # fmt: skip
    names = {"G1A": "After a comparison, a new subject", "G1B": "After a comparison, a third side",
             "G1K": "After a comparison, 'w 3al akel?': ask which",
             "G2A": "honik / there = the one shop named earlier", "G2C": "honik after two shops: ask which",
             "G2B": "3and el tene = the other of two shops", "G2N": "el tene with no pair earlier: ask which",
             "G2M": "kanoun el tene stays a month", "G3": "Back to an older turn",
             "G4": "hedek el mat3am = the restaurant named earlier", "G4N": "hedek el mat3am with none earlier: ask which",
             "G4S": "hedek el mat3am after a shop that is not a restaurant: ask which"}  # fmt: skip
    for gap, title in names.items():
        if rest[gap]:
            out += [f"## {title} ({len(rest[gap])})", "", *rest[gap], ""]
    return "\n".join(out)


def sample30(jobs: list[dict], versions: dict) -> str:
    """30 unflagged Arabizi / mixed lines (seeded, spread over the kinds of chat), for her 5-minute check."""
    by_id = {j["job_id"]: j for j in jobs}
    pool = defaultdict(list)
    for job_id, found in versions.items():
        for n, v in enumerate(found):
            if v["language"] != "english" and v.get("confident", True):
                for line in v["lines"]:
                    pool[by_id[job_id]["kind"]].append((f"{job_id}.{n + 1}", line, by_id[job_id]))
    rng = random.Random(f"{SEED}/sample30")
    picked, kinds = [], sorted(pool)
    while len(picked) < 30 and any(pool.values()):
        for kind in kinds:
            if pool[kind] and len(picked) < 30:
                lines = sorted(pool[kind], key=lambda x: (x[0], x[1]))
                choice = lines[rng.randrange(len(lines))]
                pool[kind].remove(choice)
                picked.append(choice)
    out = ["# Chat gaps: 30 lines to check", "",
           "For each line: **Would someone actually type this?** (wrong = unnatural, not only misspelled). Name only "
           "the wrong ones.", ""]  # fmt: skip
    out += [f"- `{k}` {line} — {' / '.join(t_['say'] for t_ in _new_turns(job))}" for k, line, job in picked]
    return "\n".join(out) + "\n"


# --- replay: her reviewed lines -> examples ---


def examples(jobs: list[dict], reviewed: dict) -> list[dict]:
    check_versions(jobs, reviewed)
    out = []
    for job in kept(jobs):
        names = UserNames(**job["names"])
        for n, v in enumerate(reviewed[job["job_id"]]):
            english = v["language"] == "english"
            history, news = [], iter(v["lines"])
            questions = []
            for turn in job["turns"]:
                if turn["who"] == "stored":
                    questions.append(_stored_question(turn, n, v["language"])[1])
                else:
                    questions.append(next(news))
            replies = [turn.get("english_reply", turn["reply"]) if english else turn["reply"] for turn in job["turns"]]
            history = tuple(Exchange(q, r) for q, r in zip(questions[:-1], replies[:-1]))
            prompt = build_prompt(questions[-1], names, date.fromisoformat(job["today"]), history,
                                  gender=gender_of(job["user"]))  # fmt: skip
            last = job["turns"][-1]
            labels = {"template": job["kind"].split("-")[0], "kind": last["kind"], "language": v["language"],
                      "user": job["user"], "split": job["split"], "spec": f"{job['job_id']}.{n + 1}",
                      "result_rows": last.get("rows"), "history": len(history), "history_role": "dependent",
                      "first_spec": job["turns"][0]["spec"], "part": "chat_gaps", "chat_kind": job["kind"]}  # fmt: skip
            out.append({"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": replies[-1]}],
                        "labels": labels})
    return out


def replay(reviewed_file: Path = REVIEWED, jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR,
           held_out: tuple[str, ...] | None = None) -> dict:  # fmt: skip
    jobs = load_jobs(jobs_file)
    planned = plan()
    if [(j["job_id"], [x["reply"] for x in j["turns"]]) for j in jobs] != [
            (j["job_id"], [x["reply"] for x in j["turns"]]) for j in planned]:  # fmt: skip
        raise ChatGapError("the saved jobs are not the plan: prepare again")
    reviewed = json.loads(reviewed_file.read_text(encoding="utf-8"))
    held_out = build.test_questions(None) if held_out is None else held_out
    out, near = {"train": [], "validation": []}, 0
    for example in examples(jobs, reviewed):
        if near_duplicate(read_prompt(example["messages"][0]["content"]).question, held_out):
            near += 1
            continue
        out[example["labels"]["split"]].append(example)
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, found in out.items():
        (out_dir / f"chat_gaps_{split}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in found), encoding="utf-8")  # fmt: skip
    return {split: dict(sorted(Counter(r["labels"]["chat_kind"] for r in found).items())) for split, found in out.items()} | {
        "empty, left out": [j["job_id"] for j in jobs if j not in kept(jobs)], "near test questions, dropped": near}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--plan", "--prepare", "--review", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.plan:
        jobs = plan()
        PLAN_FILE.parent.mkdir(parents=True, exist_ok=True)
        PLAN_FILE.write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
        print(len(jobs), "chats:", dict(Counter((j["split"], j["kind"]) for j in jobs)))
    elif args.prepare:
        saved = prepare()
        print(len(saved), "chats; empty last turns:", [j["job_id"] for j in saved if j not in kept(saved)])
    elif args.review:
        jobs, versions = load_jobs(), json.loads(VERSIONS_FILE.read_text(encoding="utf-8"))
        check_versions(jobs, versions)
        REVIEW_FILE.write_text(review(jobs, versions), encoding="utf-8")
        SAMPLE_FILE.write_text(sample30(jobs, versions), encoding="utf-8")
        print("written", REVIEW_FILE, "and", SAMPLE_FILE)
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
