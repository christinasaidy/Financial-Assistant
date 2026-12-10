"""The thin-rule batch (2026-12-08): more examples for the long prompt's rules that had ~50 or fewer training lines, so
a model trained on the short prompt learns them from examples instead of the prompt (her direction of 2026-12-08: what
the model needs is taught by the data, not a long prompt). Counts: research_notes/rule_count.py.

    python -m research.dataset.ft11_rules --prepare   # every chat through the app (seed, run, remove)
    python -m research.dataset.ft11_rules --review    # -> reports/ft11_rules_review.md (her review, Arabizi lines)
    python -m research.dataset.ft11_rules --replay    # her reviewed chats -> data/ft11/rules_{train,validation}.jsonl

ft10_chats' pipeline and builders (with ft11_chats'), and these builders, each in the shape the existing training lines
and the long prompt's rule already give it:
- pervisit: "how much do I usually pay per visit at <shop>" (R24, s-t-46's form);
- avgreceipt: "my average receipt" (R35, m-t-173's form);
- smallest: "the smallest receipt" (R35, b5-rare-t-94 / smallestat's form);
- onceitems: "what did I buy only once", with its date and vendor (R34, m-t-159's form: the rule asks for both);
- samebrand: "for the same brand, cheaper at A or B" (R41, b3-32-6 / b3-38-5's form);
- didbuy / didgo: a yes / no question, its count and last date (R29, "did i buy tissues this week?"'s form).
"""

import argparse
import json
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_chats as c
from research.dataset import ft6_words as w
from research.dataset import ft11_chats  # noqa: F401  (registers ft10's and ft11's builders)
from research.dataset import templates as t

RAW_DIR = build.RAW_DIR / "ft11_rules"
DRAFTS = RAW_DIR / "drafts.txt"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
REVIEW_FILE = c.REVIEW_FILE.parent / "ft11_rules_review.md"
REVIEW_FILE_2 = c.REVIEW_FILE.parent / "ft11_rules_review_3.md"  # the current round (rounds 1-2 keep her edits)
PARTS = ("rules",)
TITLES = {"rules": "The thin rules: more examples for the rules the short prompt no longer states"}


def b_pervisit(a, p, s, d):
    return ("SELECT currency, ROUND(AVG(total), 2) AS average_per_visit, ROUND(AVG(total_usd), 2) AS "
            f"average_per_visit_usd, COUNT(*) AS visits FROM receipts{w._w(w._shop(a, d), p)} GROUP BY currency")


def b_avgreceipt(a, p, s, d):
    return ("SELECT currency, COUNT(*) AS receipts, ROUND(AVG(total), 2) AS average_receipt, ROUND(AVG(total_usd), 2) "
            f"AS average_receipt_usd FROM receipts{w._w(p)} GROUP BY currency")


def b_smallest(a, p, s, d):
    return f"SELECT receipt_date, vendor, currency, total, total_usd FROM receipts{w._w(p)} ORDER BY total_usd LIMIT 1"


def b_onceitems(a, p, s, d):
    return (f"SELECT item_name, MIN(receipt_date) AS receipt_date, MIN(vendor) AS vendor FROM purchases{w._w(p)} "
            "GROUP BY item_name HAVING COUNT(DISTINCT receipt_id) = 1 ORDER BY receipt_date")


def b_samebrand(a, p, s, d):
    """arg 'item>Shop A,Shop B'."""
    item, shops = a.split(">")
    names = [x.strip() for x in shops.split(",")]
    if len(names) != 2:
        raise w.DraftError(f"samebrand {a!r}: two shops")
    for name in names:
        w._shop(name, d)  # raises when the user has no receipt from it
    vendors = f"vendor IN ({', '.join(t.quoted(n) for n in names)})"
    unit, where = w._unit(item, d), w._item_filter(item, d)
    if unit in ("g", "ml"):
        price, basis = f"{w.PRICE} / size_amount * 100", "size_unit IN ('g', 'ml')"
    elif unit == "pcs":
        price, basis = f"{w.PRICE} / size_amount", "size_unit = 'pcs'"
    else:
        price, basis = w.PRICE, "size_amount IS NULL"
    inner = " AND ".join(x for x in (where, vendors, basis, p) if x)
    return (f"SELECT brand, vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG({price}), 2) AS average_price FROM "
            f"purchases WHERE {inner} AND brand IN (SELECT brand FROM purchases WHERE {inner} GROUP BY brand HAVING "
            "COUNT(DISTINCT vendor) = 2) GROUP BY brand, vendor, currency")


def b_didbuy(a, p, s, d):
    return (f"SELECT COUNT(DISTINCT receipt_id) AS times, MAX(receipt_date) AS last_date FROM purchases"
            f"{w._w(w._item_filter(a, d), w._shop(s, d) if s else '', p)}")


def b_didgo(a, p, s, d):
    return (f"SELECT COUNT(DISTINCT receipt_id) AS visits, MAX(receipt_date) AS last_date FROM receipts"
            f"{w._w(w._shop(a, d), p)}")


# --- her additions of 2026-12-08 (reports/ft11_rules_review.md): prices across shops and years ---


def _price(item: str, d) -> tuple[str, str, str]:
    """The unit price, the lines it is fair on and the column name, by the item's size (R16): per 100 g / ml, per
    piece, or the unit price for items with no size."""
    unit = w._unit(item, d)
    if unit in ("g", "ml"):
        return f"{w.PRICE} / size_amount * 100", "size_unit IN ('g', 'ml')", "average_price_per_100"
    if unit == "pcs":
        return f"{w.PRICE} / size_amount", "size_unit = 'pcs'", "average_price_per_piece"
    return w.PRICE, "size_amount IS NULL", "average_price"


def _what(arg: str, d) -> tuple[str, list[str], list[str]]:
    """'item[@brand][>Shop A,Shop B]' -> the item, its filters (item, brand, shops) and the shops named."""
    what, _, shops = arg.partition(">")
    item, _, brand = what.partition("@")
    filters = [w._item_filter(item, d)]
    if brand:
        if not any(line.brand == brand for _, line in d.lines if line.item == item):
            raise w.DraftError(f"user {d.user.number} never bought {item} of {brand}")
        filters.append(f"brand = {t.quoted(brand)}")
    names = sorted(x.strip() for x in shops.split(",")) if shops else []
    for name in names:
        w._shop(name, d)
    if names:  # after the item, as the stored lines write it (b3-39-5: item, shops, size, brand)
        filters.insert(1, f"vendor IN ({', '.join(t.quoted(n) for n in names)})")
    return item, filters, names


def b_twoshops(a, p, s, d):
    """ "el lambe philips arkhas 3and Bou Khalil aw Happy?": each named shop's average price (b3-39-5's form)."""
    item, filters, names = _what(a, d)
    if len(names) < 2:
        raise w.DraftError(f"twoshops {a!r}: name the shops")
    price, basis, name = _price(item, d)
    item_filter, shops, *brand = filters
    return (f"SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG({price}), 2) AS {name} FROM purchases"
            f"{w._w(item_filter, shops, basis, *brand, p)} GROUP BY vendor, currency, size_unit")


def b_shopdiff(a, p, s, d):
    """ "fare2 el se3r tab3 X bayn A w B", "X nafs el se3r bi A w B?", "byefro2 se3r X bayn ma7al w ma7al": each shop's
    average price and how much more it is than the cheapest (R48: the difference is computed in the query; 0 = the same
    price). Every shop it was bought at when none is named."""
    item, filters, _ = _what(a, d)
    price, basis, name = _price(item, d)
    return (f"SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG({price}), 2) AS {name}, "
            f"ROUND(AVG({price}) - MIN(AVG({price})) OVER (PARTITION BY currency), 2) AS more_than_cheapest FROM "
            f"purchases{w._w(*filters, basis, p)} GROUP BY vendor, currency ORDER BY currency, {name}, vendor")


def b_everyshop(a, p, s, d):
    """ "shefle se3r X bi kel el supermarkets": every shop it was bought at, cheapest first (R38), a brand if named."""
    item, filters, _ = _what(a, d)
    price, basis, name = _price(item, d)
    return (f"SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG({price}), 2) AS {name} FROM purchases"
            f"{w._w(*filters, basis, p)} GROUP BY vendor, currency ORDER BY {name}, vendor")


def b_cheapkilo(a, p, s, d):
    """ "kilo el djej arkhas 3and min?": per kilo (or litre) because the question says so (R16), cheapest first."""
    unit = w._unit(a, d)
    if unit not in ("g", "ml"):
        raise w.DraftError(f"{a}: no kilo or litre size")
    per = "kilo" if unit == "g" else "litre"
    return (f"SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG({w.PRICE} / size_amount * 1000), 2) AS "
            f"average_price_per_{per} FROM purchases{w._w(w._item_filter(a, d), f'size_unit = {t.quoted(unit)}', p)} "
            f"GROUP BY vendor, currency ORDER BY average_price_per_{per}, vendor")


def b_yearprice(a, p, s, d):
    """ "fara2 se3r X bayn last year w this year (bi <shop>)?": one row per year (R11, her option A for two periods),
    per kilo or litre when it has a size in g or ml (R32)."""
    item, filters, _ = _what(a, d)
    unit = w._unit(item, d)
    if unit in ("g", "ml"):
        price, basis = f"{w.PRICE} / size_amount * 1000", f"size_unit = {t.quoted(unit)}"
        name = f"average_price_per_{'kilo' if unit == 'g' else 'litre'}"
    else:
        price, basis, name = w.PRICE, "", "average_price"
    shop = w._shop(s, d) if s else ""
    years = "receipt_date >= date_trunc('year', CURRENT_DATE) - INTERVAL '1 year'"
    return (f"SELECT date_trunc('year', receipt_date) AS year, currency, COUNT(*) AS purchase_count, ROUND(AVG({price}), "
            f"2) AS {name} FROM purchases{w._w(*filters, shop, basis, years)} GROUP BY year, currency ORDER BY year, "
            "currency")


def b_avgreceiptkind(a, p, s, d):
    """ "fwatire mn el supermarkets adey kenet 3am tkun": the average receipt of the shops of a kind (R7: supermarkets
    are the vendors of Groceries spending)."""
    # the receipts of the period that have that kind's lines. Measured on user 27, last year: an all-time vendor list of
    # category_spending took 18.8 s and counted every receipt of any shop that ever sold one grocery (30 LBP receipts);
    # category_spending by receipt_id 4.9 s (the app's limit). The period inside the purchases subquery took 0.2 s then,
    # and on 2026-12-10 hit the app's statement timeout twice in a row (5 s); the period on the receipts, with the
    # subquery on the category only, 1.6 s and the same 18 + 16 (ft12_gaps.b_biggestcat had the same timeout)
    kind = f"receipt_id IN (SELECT receipt_id FROM purchases WHERE category = {t.quoted(a)})"
    return ("SELECT currency, COUNT(*) AS receipts, ROUND(AVG(total), 2) AS average_receipt, ROUND(AVG(total_usd), 2) "
            f"AS average_receipt_usd FROM receipts{w._w(p, kind)} GROUP BY currency")


c.BUILDERS.update({"twoshops": b_twoshops, "shopdiff": b_shopdiff, "everyshop": b_everyshop, "cheapkilo": b_cheapkilo,
                   "yearprice": b_yearprice, "avgreceiptkind": b_avgreceiptkind})
c.WHAT.update({"twoshops": "the price of {a} at each shop", "shopdiff": "the price of {a} at each shop, and how much "
               "more than the cheapest", "everyshop": "the price of {a} at every shop, cheapest first", "cheapkilo":
               "the price per kilo of {a} at every shop, cheapest first", "yearprice": "the price of {a}, last year and "
               "this year", "avgreceiptkind": "the average receipt of the {a} shops"})  # fmt: skip


c.BUILDERS.update({"pervisit": b_pervisit, "avgreceipt": b_avgreceipt, "smallest": b_smallest,
                   "onceitems": b_onceitems, "samebrand": b_samebrand, "didbuy": b_didbuy, "didgo": b_didgo})
c.WHAT.update({"pervisit": "the average receipt at {a}, per visit", "avgreceipt": "the average receipt",
               "smallest": "the smallest receipt", "onceitems": "things bought only once, with date and shop",
               "samebrand": "the same brand's price at both shops ({a})", "didbuy": "times {a} was bought, and the "
               "last date", "didgo": "visits to {a}, and the last date"})  # fmt: skip


def read_drafts() -> list:
    return c.read_drafts(DRAFTS, PARTS, PARTS)


# her review of reports/ft11_rules_review.md (round 1, 2026-12-08): 198 chats, 17 lines edited, her added lines below
REVIEWED_BY_HER = True
# round 2 (reports/ft11_rules_review_2.md) reviewed 2026-12-08: "shu howe el fare2" -> "shu el fare2" (r-x15, r-x16).
# round 3 (reports/ft11_rules_review_3.md): the 8 copies of one sentence on several users rewritten as other sentences
# and items, and 4 lines that repeated a question already in the mix; reviewed 2026-12-08, no edits
UNREVIEWED: tuple[str, ...] = ()  # chats drafted but not yet approved by her stay out of reviewed.json


def write_reviewed(chats: list | None = None, path: Path = REVIEWED) -> int:
    if not REVIEWED_BY_HER:
        raise c.DraftError("the thin-rule batch waits for her review (reports/ft11_rules_review.md)")
    chats = read_drafts() if chats is None else chats
    reviewed = {chat.id: [turn.question for turn in chat.turns] for chat in chats if chat.id not in UNREVIEWED}
    path.write_text(json.dumps(reviewed, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(reviewed)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--review", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.prepare:
        jobs = c.prepare(read_drafts(), JOBS_FILE)
        failed = [job for job in jobs if not job["passed"]]
        print(len(jobs), "chats;", len(failed), "not passed")
        for job in failed:
            bad = next((t for t in job["turns"] if not t["outcome"]["passed"]), job["turns"][-1])
            print(" ", job["id"], bad["question"], "->", bad["outcome"])
    elif args.review:  # round 2: only the chats she has not seen (round 1's file has her edits: never rewritten)
        drafts = [chat for chat in read_drafts() if chat.id in UNREVIEWED]
        jobs = [job for job in c.read_jobs(JOBS_FILE) if job["id"] in UNREVIEWED]
        c.review(jobs, REVIEW_FILE_2, drafts, TITLES, "The thin rules, round 3: the repeated lines rewritten")
        print("written", REVIEW_FILE_2)
    else:
        print(write_reviewed(), "reviewed chats")
        print(c.replay(REVIEWED, JOBS_FILE, build.DATA_DIR / "ft11", "rules", "ft11_rules"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
