"""Fine-tune 6: the cards, long and layered messages in 12 types (her decision, 2026-11-28; research_notes/ft6_steps.md).

    python -m research.dataset.ft6_cards --prepare   # build every gold, run every draft through the app -> jobs.jsonl
    python -m research.dataset.ft6_cards --replay    # her reviewed lines -> data/ft6/cards_{train,validation}.jsonl

The lines are the 47 existing cards and the new ones she reviewed in three chunks (reports/ft6_cards_review.md, 2 and
3): a backstory that is not a filter, one that is, a complaint, a hedge, two questions, a plan, before against now, a
reason, each on its own, a correction, a message that needs a question back, a message to refuse. They are written on
sentence shapes from the seven training exports of her WhatsApp chats (shapes only, never a message).

No prompt rule is added: each kind has one SQL shape, taken from the mix where the mix already has one (each shop on
its own, the last visit, the usual amount a visit, the latest receipt's items, two months side by side).
The drafts use ft6_requests' format, builders, app run and examples; this module adds the shapes below and two
periods ("since:11" = from the latest 1 November that has come, "month:12" = the latest whole December).
"""

import argparse
import json
from datetime import date

from research.dataset import build
from research.dataset import ft6_requests as r
from research.dataset import ft6_words as w
from research.dataset import templates as t

RAW_DIR = build.RAW_DIR / "ft6" / "cards"
DRAFTS = RAW_DIR / "drafts.txt"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
SPEC_PREFIX, CHAT_SPEC_PREFIX = "ft6-cd-", "ft6-ch-cd-"
TYPES = {"c01": "A backstory that is not a filter", "c02": "A backstory whose shop or item is the filter",
         "c03": "A complaint, then a question", "c04": "A hedged question", "c05": "Two questions in one message",
         "c06": "A plan or wish, then a question about the past", "c07": "Before against now",
         "c08": "A reason attached", "c09": "Each one on its own", "c10": "Correcting or going back to an earlier turn",
         "c11": "A message that still needs a question back", "c12": "A message to refuse",
         "cx": "Cards that fit none of the 12 types",
         # chats that start from a card line (2026-11-28): a short follow-up must keep the right thing from a long
         # message; the shock word ("w er", "ayr", ...) alone or with "hal2ad dafa3et?" is a reaction, with a request
         # after it the request is answered (her line "w er hal2ad dafa3et? shefli el shaher li ablo kamen").
         "cf": "A short follow-up after a long message", "cr": "A reaction after an answer",
         "ca": "The answer to a question back",
         # "tayeb" is okay at the start of a message and tasty after a food word, tayeb / taybe by the noun (her
         # ruling and her two lines, 2026-11-28): a comment alone is small talk, with a question after it it is asked.
         "ct": "A comment on food, with or without a question",
         # the openers of her chats that training never used (eza 509 times in the chats, 1 in training; eno, fa,
         # hala2 0): one real opener, then a question in her approved forms; "lek" only after the app did not answer
         # (her note: it is angry emphasis).
         "co": "A message that opens with a connector"}  # fmt: skip
r.PARTS = tuple(dict.fromkeys(r.PARTS + tuple(TYPES)))
r.PART_TITLES.update(TYPES)

_SIDE_BY_SIDE = {"month": "1 month", "year": "1 year", "week": "1 week"}


def _names(arg: str) -> list[str]:
    return [name.strip() for name in arg.split(",") if name.strip()]


def _view(a: str, s: str, d) -> tuple[str, str, str]:
    """What is added up: all receipts (at the shop, if named), a category ("cat:Dining") or items."""
    if not a:
        return "receipts", "total", w._shop(s, d) if s else ""
    if a.startswith("cat:"):
        return "category_spending", "amount", f"category = {t.quoted(a[4:])}"
    return "purchases", "line_total", t._where(w._item_filter(a, d), w._shop(s, d) if s else "")[len(" WHERE "):]


def _two(unit: str, a: str, s: str, d, count: bool) -> str:
    """This month and the one before side by side (the mix's shape, b2-2-1): one row a month and currency. `count`:
    the times instead of the money."""
    view, amount, condition = _view(a, s, d)
    span = (f"receipt_date >= date_trunc('{unit}', CURRENT_DATE) - INTERVAL '{_SIDE_BY_SIDE[unit]}' AND receipt_date < "
            f"date_trunc('{unit}', CURRENT_DATE) + INTERVAL '{_SIDE_BY_SIDE[unit]}'")
    if count:
        return (f"SELECT date_trunc('{unit}', receipt_date) AS {unit}, COUNT(DISTINCT receipt_id) AS times FROM {view}"
                f"{t._where(condition, span)} GROUP BY {unit} ORDER BY {unit}")
    return (f"SELECT date_trunc('{unit}', receipt_date) AS {unit}, currency, SUM({amount}) AS total_spent, "
            f"SUM({amount}_usd) AS total_spent_usd FROM {view}{t._where(condition, span)} GROUP BY {unit}, currency "
            f"ORDER BY {unit}, currency")


def b_months2(a, p, s, d):
    return _two("month", a, s, d, False)


def b_months2n(a, p, s, d):
    return _two("month", a, s, d, True)


def b_years2(a, p, s, d):
    return _two("year", a, s, d, False)


def b_weeks2(a, p, s, d):
    return _two("week", a, s, d, False)


def b_eachshop(a, p, s, d):
    """ "adday sarafet 3and A w 3and B, kel wa7ad la7alo" (the mix's shape, m-t-55)."""
    for name in _names(a):
        w._shop(name, d)
    shops = ", ".join(t.quoted(n) for n in _names(a))
    return (f"SELECT vendor, currency, SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd FROM receipts"
            f"{t._where(f'vendor IN ({shops})', p)} GROUP BY vendor, currency ORDER BY vendor, currency")


def b_eachitem(a, p, s, d):
    names = w._items(a, d)
    return (f"SELECT item_name, currency, SUM(line_total) AS total_spent, SUM(line_total_usd) AS total_spent_usd FROM "
            f"purchases{t._where(t.items_in(names), p)} GROUP BY item_name, currency ORDER BY item_name, currency")


def b_eachvisits(a, p, s, d):
    for name in _names(a):
        w._shop(name, d)
    shops = ", ".join(t.quoted(n) for n in _names(a))
    return (f"SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM receipts{t._where(f'vendor IN ({shops})', p)} "
            "GROUP BY vendor ORDER BY vendor")


def b_lastvisit(a, p, s, d):
    """ "emta ken ekher mara ro7t aa X" (the mix's shape, s-t-1)."""
    return f"SELECT MAX(receipt_date) AS last_time FROM receipts{t._where(w._shop(a, d))}"


def b_usualvisit(a, p, s, d):
    """ "adeysh bedfa3 aadatan 3and X" (the mix's shape, k-t-57)."""
    return ("SELECT currency, ROUND(AVG(total), 2) AS average_per_visit, ROUND(AVG(total_usd), 2) AS "
            f"average_per_visit_usd, COUNT(*) AS visits FROM receipts{t._where(w._shop(a, d))} GROUP BY currency")


def b_lastitems(a, p, s, d):
    """ "shu jebet ekher mara rehet 3a X" (the mix's shape, s-t-26)."""
    return ("SELECT receipt_date, item_name, currency, line_total FROM purchases WHERE receipt_id = (SELECT receipt_id "
            f"FROM receipts{t._where(w._shop(a, d))} ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1)")


def b_usualcat(a, p, s, d):
    """What is usually spent a month on a category: the last 3 complete months / 3 (prompt.py's "usually" rule)."""
    return ("SELECT currency, ROUND(SUM(amount) / 3.0, 2) AS usual_per_month, ROUND(SUM(amount_usd) / 3.0, 2) AS "
            f"usual_per_month_usd FROM category_spending{t._where(f'category = {t.quoted(a)}', w.PERIODS['c3m'])} "
            "GROUP BY currency")


def b_visitsbymonth(a, p, s, d):
    """ "kam marra rehet bi kel shaher": the visits to one shop month by month (the trend's months when none is named)."""
    return (f"SELECT date_trunc('month', receipt_date) AS month, COUNT(DISTINCT receipt_id) AS visits FROM receipts"
            f"{t._where(w._shop(a, d), p or w.PERIODS['trend'])} GROUP BY month ORDER BY month")


def b_shopreceipts(a, p, s, d):
    """Every receipt of one shop on its own ("kel fatoura la7ala"): ft6_requests' receipt list, for that shop."""
    return (f"SELECT receipt_date, vendor, currency, total, total_usd FROM receipts{t._where(w._shop(a, d), p)} "
            "ORDER BY receipt_date")


def b_eachbought(a, p, s, d):
    """What was bought at each of the named shops, shop by shop (ft6_words' boughtat for several shops)."""
    for name in _names(a):
        w._shop(name, d)
    shops = ", ".join(t.quoted(n) for n in _names(a))
    return (f"SELECT vendor, receipt_date, item_name, currency, line_total FROM purchases"
            f"{t._where(f'vendor IN ({shops})', p)} ORDER BY vendor, receipt_date")


def b_pricier(a, p, s, d):
    """ "shu hene el ghrad li zed se3ron aktar shi": the mix's own shape (new_kinds.pricier_target, m-t-130)."""
    from research.dataset.new_kinds import pricier_target  # noqa: PLC0415

    return pricier_target(p)


BUILDERS = {name[2:]: value for name, value in list(globals().items()) if name.startswith("b_") and callable(value)}
WHAT = {"months2": "{a}: this month and the one before, side by side", "months2n": "times {a}: this month and the one before",
        "years2": "{a}: this year and the one before", "weeks2": "{a}: this week and the one before",
        "eachshop": "each of {a}, its own total", "eachitem": "each of {a}, its own total",
        "eachvisits": "the visits to each of {a}", "lastvisit": "when {a} was last visited",
        "usualvisit": "the usual amount a visit at {a}", "lastitems": "the items of the latest receipt from {a}",
        "usualcat": "usual monthly spending on the category {a}", "visitsbymonth": "visits to {a}, month by month",
        "shopreceipts": "every receipt from {a}", "eachbought": "what was bought at each of {a}",
        "pricier": "the items whose price rose the most"}  # fmt: skip
r.BUILDERS.update(BUILDERS)
w.BUILDERS.update(BUILDERS)
r.WHAT.update(WHAT)

_requests_period_sql = r.period_sql


def period_sql(key: str, today: date) -> str:
    """ft6_requests' periods and two named ones: "since:11" (mn awal teshreen el tene la hala2) and "month:12" (a named
    month with no year: the latest one that has come, as prompt.py places a month named without a year)."""
    kind, _, number = key.partition(":")
    if kind in ("since", "month") and number.isdigit():
        month = int(number)
        year = today.year if month <= today.month else today.year - 1
        start = date(year, month, 1)
        if kind == "since":
            return f"receipt_date >= '{start.isoformat()}'"
        end = date(year + (month == 12), month % 12 + 1, 1)
        return f"receipt_date >= '{start.isoformat()}' AND receipt_date < '{end.isoformat()}'"
    return _requests_period_sql(key, today)


r.period_sql = period_sql


def read_drafts():
    return r.read_drafts(DRAFTS)


def prepare() -> list[dict]:
    return r.prepare(read_drafts(), JOBS_FILE, chains=True)  # a correction may reach back two or three turns


def replay() -> dict:
    """Her reviewed lines as training examples: ft6_requests' examples, under the cards' own part and spec names."""
    jobs = r.read_jobs(JOBS_FILE)
    reviewed = json.loads(REVIEWED.read_text(encoding="utf-8"))
    found = r.examples(jobs, reviewed)
    copied = w.test_copies([q for q in reviewed.values() if q])
    if copied:
        raise r.DraftError(f"test copies: {list(copied)[:3]}")
    out = {"train": [], "validation": []}
    for example in found:
        labels = example["labels"]
        labels["part"] = "ft6_cards"
        labels["spec"] = (labels["spec"].replace(r.CHAT_SPEC_PREFIX, CHAT_SPEC_PREFIX, 1)
                          .replace(r.SPEC_PREFIX, SPEC_PREFIX, 1))  # fmt: skip
        out[labels["split"]].append(example)
    w.DATA_DIR.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (w.DATA_DIR / f"cards_{split}.jsonl").write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    return {split: len(rows) for split, rows in out.items()}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.prepare:
        jobs = prepare()
        failed = [j for j in jobs if not j["outcome"]["passed"] or j["screen_found"] != j["screen"]]
        print(len(jobs), "drafts;", len(failed), "not passed")
        for job in failed:
            print(" ", job["id"], job["user"], job["gold"], "->", job["outcome"].get("problems"), "screen",
                  job["screen_found"])
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
