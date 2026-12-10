"""The last repair batch, chunk B (2026-12-08): the query phrasings ft10 had too few lines for, from her chats of 7
December and all 324 messages typed in the app (reports/ft10_repair_audit.md, T1-T14 and R1-R15).

    python -m research.dataset.ft11_chats --prepare   # every chat through the app (seed, run, remove)
    python -m research.dataset.ft11_chats --review    # -> reports/ft11_chats_review_v2.md (her review)
    python -m research.dataset.ft11_chats --replay    # her reviewed chats -> data/ft11/chats_{train,validation}.jsonl

ft10_chats' pipeline and builders, with these drafts and three more builders:
- twomonths / twomonths_usd: this month against last month, per currency or in dollars (her "aday fara2 masrufe bi hal
  shaher aan l shaher el madi", then "bl dollar aday"); months2 / months2usd: two named months ("2arenle masrufe tabaa
  october bi dec");
- shopcat: the category a shop's receipts are in ("be aya caregory uber mawjudi").
"""

import argparse
import json
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_chats as c
from research.dataset import ft6_words as w
from research.dataset import ft10_chats  # noqa: F401  (registers ft10's builders)
from research.dataset.genders import Forms

RAW_DIR = build.RAW_DIR / "ft11"
DRAFTS = RAW_DIR / "drafts.txt"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
REVIEW_FILE = c.REVIEW_FILE.parent / "ft11_chats_review_v2.md"
PARTS = ("hers",)
TITLES = {"hers": "The last repair batch: your phrasings, with other names and periods"}
# her offers after a bare shock that follows a total (her decision of 2026-12-09: f10-wr-02 / f10-wr-07, "w er hal2ad"
# with nothing asked, get the offer, not the lines); the drafts write the man's form
SHOCK_OFFERS = (Forms("REPLY: Badak nshuf el tafasil sawa?", "REPLY: Badik nshuf el tafasil sawa?",
                        "REPLY: Fina nshuf el tafasil sawa."),
                Forms("REPLY: Fie farjik kif tole3 hal2ad?", "REPLY: Fie farjike kif tole3 hal2ad?",
                        "REPLY: Fina nshuf el tafasil sawa."))
for _forms in SHOCK_OFFERS:
    if _forms not in c.LOCAL_FORMS:
        c.LOCAL_FORMS.append(_forms)

_MONTHS = ("receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '1 month' "
           "AND receipt_date < date_trunc('month', CURRENT_DATE) + INTERVAL '1 month'")  # fmt: skip


def b_twomonths(a, p, s, d):
    """ "aday fara2 masrufe bi hal shaher aan l shaher el madi": both months, each currency on its own row."""
    return ("SELECT date_trunc('month', receipt_date) AS month, currency, SUM(total) AS total_spent, SUM(total_usd) AS "
            f"total_spent_usd FROM receipts WHERE {_MONTHS} GROUP BY month, currency ORDER BY month, currency")


def b_twomonths_usd(a, p, s, d):
    """ "bl dollar aday" after it: one dollar figure for each month."""
    return ("SELECT date_trunc('month', receipt_date) AS month, SUM(total_usd) AS total_spent_usd FROM receipts "
            f"WHERE {_MONTHS} GROUP BY month ORDER BY month")


def _two_named(a: str) -> str:
    """ "2026-10|2026-12" -> the two months' conditions, OR-ed."""
    def month(text: str) -> str:
        year, number = (int(part) for part in text.split("-"))
        after = f"{year + 1}-01" if number == 12 else f"{year}-{number + 1:02d}"
        return f"(receipt_date >= '{text}-01' AND receipt_date < '{after}-01')"
    first, second = a.split("|")
    return f"({month(first)} OR {month(second)})"


def b_months2(a, p, s, d):
    """ "2arenle masrufe tabaa october bi dec": two named months, each currency on its own row."""
    return ("SELECT date_trunc('month', receipt_date) AS month, currency, SUM(total) AS total_spent, SUM(total_usd) AS "
            f"total_spent_usd FROM receipts WHERE {_two_named(a)} GROUP BY month, currency ORDER BY month, currency")


def b_months2usd(a, p, s, d):
    """ "bl dollar aday" after two named months: one dollar figure for each."""
    return ("SELECT date_trunc('month', receipt_date) AS month, SUM(total_usd) AS total_spent_usd FROM receipts "
            f"WHERE {_two_named(a)} GROUP BY month ORDER BY month")


def b_shopcat(a, p, s, d):
    """ "be aya category X mawjud?": the categories the shop's receipts are in."""
    return (f"SELECT category, COUNT(DISTINCT receipt_id) AS receipts FROM category_spending{c._w(w._shop(a, d), p)} "
            "GROUP BY category ORDER BY receipts DESC, category")


def b_paidin(a, p, s, d):
    """ "bas el fwatir li dafa3ta bel lira": receipts PAID in one currency (currency = X), not every receipt's amount
    in that currency (the *_lbp / *_usd builders). The argument is "LBP" or "USD", then optionally "|<shop>",
    "|cat:<category>" or "|item:<item>" (the training had 19 such lines, all lira totals with nothing else)."""
    currency, *rest = a.split("|")
    target = rest[0] if rest else ""
    paid = f"currency = '{currency}'"
    if target.startswith("cat:"):
        return (f"SELECT SUM(amount) AS total_spent FROM category_spending"
                f"{c._w(paid, f'category = {chr(39)}{target[4:]}{chr(39)}', p)}")
    if target.startswith("item:"):
        return f"SELECT SUM(line_total) AS total_spent FROM purchases{c._w(paid, w._item_filter(target[5:], d), p)}"
    if target:
        return f"SELECT SUM(total) AS total_spent FROM receipts{c._w(paid, w._shop(target, d), p)}"
    return f"SELECT SUM(total) AS total_spent FROM receipts{c._w(paid, p)}"


def b_except(a, p, s, d):
    """ "kel masroufe bala el groceries" / "ma 3ada Spinneys": everything but a category (the one training line's shape,
    category <> X) or but a shop. The argument is "cat:<A>[,<B>]" or "shop:<X>"."""
    kind, names = a.split(":", 1)
    listed = [n.strip() for n in names.split(",")]
    if kind == "shop":
        for name in listed:
            w._shop(name, d)
        cond = (f"vendor <> '{listed[0]}'" if len(listed) == 1
                else "vendor NOT IN (" + ", ".join(f"'{n}'" for n in listed) + ")")
        return (f"SELECT currency, SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd FROM receipts"
                f"{c._w(cond, p)} GROUP BY currency")
    cond = (f"category <> '{listed[0]}'" if len(listed) == 1
            else "category NOT IN (" + ", ".join(f"'{n}'" for n in listed) + ")")
    return (f"SELECT currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd FROM category_spending"
            f"{c._w(cond, p)} GROUP BY currency")


def b_catat(a, p, s, d):
    """ "adesh sarafet 3al groceries 3and Spinneys?": one category at one shop. The argument is "<category>|<shop>"."""
    category, shop = a.split("|")
    return (f"SELECT currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd FROM category_spending"
            f"{c._w(f'category = {chr(39)}{category}{chr(39)}', w._shop(shop, d), p)} GROUP BY currency")


def b_whyspentn(a, p, s, d):
    """ "w er ktir def3a": the 10 biggest lines, as whyspent, with how many purchases there were in all (counted before
    the cut to 10), so the answer can say how many times (her ruling of 2026-12-08: name the number, never "ktir
    marrat"). receipt_date breaks ties at the cut, so the same rows come back every time."""
    from research.dataset import ft7_words as w7  # noqa: PLC0415
    from research.dataset.audit_sql_fixes import why_counts  # noqa: PLC0415  (2026-12-10: receipts and total too)

    return why_counts(f"SELECT receipt_date, vendor, item_name, currency, line_total, line_total_usd, COUNT(*) OVER () "
                      f"AS times FROM purchases{c._w(w7._why_condition(a, d), p)} ORDER BY line_total_usd DESC, "
                      f"receipt_date DESC LIMIT {w7.BIGGEST}")


def b_paidtimes(a, p, s, d):
    """ "kam mara def3a bl dollar 3and Spinneys": how many receipts were paid in one currency ("USD" or "LBP", then
    optionally "|<shop>"), counted as visits are."""
    currency, *rest = a.split("|")
    filters = [f"currency = '{currency}'", *(w._shop(rest[0], d) for _ in rest[:1]), p]
    return f"SELECT COUNT(DISTINCT receipt_id) AS times FROM receipts{c._w(*filters)}"


c.BUILDERS.update({"paidin": b_paidin, "except": b_except, "catat": b_catat, "paidtimes": b_paidtimes, "whyspentn": b_whyspentn})
c.WHAT["catat"] = "spent on {a} (category at a shop)"
c.WHAT.update({"paidin": "spent on receipts paid in {a}", "paidtimes": "how many receipts were paid in {a}", "whyspentn": "the 10 biggest lines of {a}, biggest first, and how many purchases in all", "except": "everything except {a}"})
c.BUILDERS.update({"twomonths": b_twomonths, "twomonths_usd": b_twomonths_usd, "months2": b_months2,
                   "months2usd": b_months2usd, "shopcat": b_shopcat})
c.WHAT.update({"twomonths": "this month and last month, each currency", "twomonths_usd": "this month and last month, "
               "in dollars", "months2": "the months {a}, each currency", "months2usd": "the months {a}, in dollars",
               "shopcat": "the category of {a}'s receipts"})  # fmt: skip

# Subscriptions beyond one name's due date (2026-12-09: 70 lines, none in validation, Fitness Lab never asked about).
# A year of a subscription is its amount times how often it repeats in a year (the view's repeats column).
_PER_YEAR = "amount * CASE repeats WHEN 'weekly' THEN 52 WHEN 'monthly' THEN 12 ELSE 1 END"


def b_subnext(a, p, s, d):
    """ "shu awal ishtirak lezem edfa3o?": the subscription due soonest."""
    return "SELECT name, amount, currency, next_payment FROM subscriptions ORDER BY next_payment LIMIT 1"


def b_subsyear(a, p, s, d):
    """ "aday bedfa3 3al subscriptions bel sene?": what every subscription costs over a year, per currency."""
    return f"SELECT currency, SUM({_PER_YEAR}) AS yearly_total, COUNT(*) AS subscriptions FROM subscriptions GROUP BY currency"


def b_subyear(a, p, s, d):
    """ "Netflix aday bykallefne bel sene?": one subscription over a year."""
    return f"SELECT name, currency, {_PER_YEAR} AS yearly_cost FROM subscriptions WHERE name = '{a}'"


c.BUILDERS.update({"subnext": b_subnext, "subsyear": b_subsyear, "subyear": b_subyear})
c.WHAT.update({"subnext": "the subscription due soonest", "subsyear": "what all subscriptions cost in a year",
               "subyear": "what the {a} subscription costs in a year"})


def read_drafts() -> list:
    return c.read_drafts(DRAFTS, PARTS, PARTS)


# chats drafted after her last review: no training line until she approves
UNREVIEWED: tuple[str, ...] = ()  # x-nb41..43 approved 2026-12-08 (reports/ft11_kam_fatura_review.md, no edits)


def write_reviewed(chats: list | None = None, path: Path = REVIEWED) -> int:
    """reviewed.json from the drafts as her edits left them, the unreviewed chats left out. replay then refuses a chat
    whose questions differ from its app-checked job (drafts changed after --prepare)."""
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
    elif args.review:
        c.review(c.read_jobs(JOBS_FILE), REVIEW_FILE, read_drafts(), TITLES, "The last repair batch, chunk B: query "
                 "phrasings")  # fmt: skip
        print("written", REVIEW_FILE)
    else:
        print(write_reviewed(), "reviewed chats")
        print(c.replay(REVIEWED, JOBS_FILE, build.DATA_DIR / "ft11", "chats", "ft11_chats"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
