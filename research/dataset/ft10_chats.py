"""Fine-tune 10: variants of her own constructions (her decision of 2026-12-05: her sentences are training lines, and
each construction training lacked gets variants, so the model learns the pattern, not the sentence).

    python -m research.dataset.ft10_chats --prepare   # every turn through the app's SQL step -> raw/ft10/jobs.jsonl
    python -m research.dataset.ft10_chats --review    # -> reports/ft10_review.md (the ft9 chats and these, one file)
    python -m research.dataset.ft10_chats --replay    # her reviewed chats -> data/ft10/chats_{train,validation}.jsonl

The writer keeps her words and changes only the names, the period and her own spellings (raw/ft10/brief.md): no new
frames. ft6_chats' draft format; three builders the drafts need are added here, each the training lines' own form.
"""

import argparse
from datetime import timedelta
import json

from research.dataset import build
from research.dataset import ft6_chats as c
from research.dataset import ft6_requests as rq
from research.dataset import ft6_words as w
from research.dataset import ft8_chats as f8
from research.dataset import ft9_chats as f9
from research.dataset.genders import Forms

RAW_DIR = build.RAW_DIR / "ft10"
ARABIZI = RAW_DIR / "drafts_arabizi.txt"
GAPS = RAW_DIR / "drafts_gaps.txt"  # the rule-by-rule check of 2026-12-05: kinds with no lines
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
REVIEW_FILE = c.REVIEW_FILE.parent / "ft10_review.md"
PARTS = ("hers",)
TITLES = {"hers": "Your constructions, with other names and periods"}
FORMS_FILE = RAW_DIR / "forms.json"
for _forms in ([Forms(x["man"], x["woman"], x["not_given"]) for x in json.loads(FORMS_FILE.read_text(encoding="utf-8"))]
               if FORMS_FILE.exists() else []):  # fmt: skip
    if _forms not in c.LOCAL_FORMS:
        c.LOCAL_FORMS.append(_forms)


def b_priciestall(a, p, s, d):
    """ "aktar shi def3a ha2o / priciest thing jebto" with no item named: the training lines' form (S7a)."""
    return (f"SELECT item_name, MAX(line_total_usd / quantity) AS price_usd FROM purchases{c._w(p)} "
            "GROUP BY item_name ORDER BY price_usd DESC LIMIT 1")


def b_lastshop(a, p, s, d):
    """ "aymata ekher mara reht fiya X": the last visit to a shop, the training lines' form."""
    return f"SELECT MAX(receipt_date) AS last_time FROM receipts{c._w(w._shop(a, d), p)}"


SUBSCRIPTIONS = ("Netflix", "Shahid", "Anghami", "Spotify")


def _names(a: str) -> str:
    return ", ".join("'" + n.strip().replace("'", "''") + "'" for n in a.split("|"))


def b_topitems(a, p, s, d):
    """ "which items did I spend the most on" with no number: the top 3 (R21, k-t-26's form)."""
    return (f"SELECT item_name, SUM(line_total_usd) AS total_spent_usd FROM purchases{c._w(w._shop(s, d) if s else '', p)} "
            "GROUP BY item_name ORDER BY total_spent_usd DESC LIMIT 3")


def b_shareshop(a, p, s, d):
    """A shop's share of the spending (R27, m-t-38's form with the shop)."""
    part = f"vendor = '{a.replace(chr(39), chr(39) * 2)}'"
    w._shop(a, d)  # the user's own shop
    return (f"SELECT ROUND(100.0 * SUM(amount_usd) FILTER (WHERE {part}) / SUM(amount_usd), 1) AS share_percent, "
            f"SUM(amount_usd) FILTER (WHERE {part}) AS spent_usd, SUM(amount_usd) AS all_spent_usd FROM category_spending{c._w(p)}")


def b_shareitem(a, p, s, d):
    """An item's share of the spending on items (R27)."""
    part = w._item_filter(a, d)
    return (f"SELECT ROUND(100.0 * SUM(line_total_usd) FILTER (WHERE {part}) / SUM(line_total_usd), 1) AS share_percent, "
            f"SUM(line_total_usd) FILTER (WHERE {part}) AS spent_usd, SUM(line_total_usd) AS all_spent_usd FROM purchases{c._w(p)}")


def b_shopsboth(a, p, s, d):
    """Two shops "together / sawa / bel majmou3": one total (R28)."""
    for shop in a.split("|"):
        w._shop(shop, d)
    return (f"SELECT currency, SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd FROM receipts"
            f"{c._w(f'vendor IN ({_names(a)})', p)} GROUP BY currency")


def b_catsboth(a, p, s, d):
    """Two categories together: one total (R28)."""
    return (f"SELECT currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd FROM category_spending"
            f"{c._w(f'category IN ({_names(a)})', p)} GROUP BY currency")


def b_newitems(a, p, s, d):
    """New things bought in a period: first bought ever in it (R33, m-t-154's form)."""
    having = p.replace("receipt_date", "MIN(receipt_date)")
    return f"SELECT item_name, MIN(receipt_date) AS first_date FROM purchases GROUP BY item_name HAVING {having} ORDER BY first_date"


def b_onceshops(a, p, s, d):
    """Shops visited only once (R34, m-t-165's form): bills and the user's subscriptions left out."""
    subs = [x for x in d.shops if x in SUBSCRIPTIONS]
    leave = "category NOT IN ('Utilities', 'Tax, discounts & rounding')" + (f" AND vendor NOT IN ({_names('|'.join(subs))})" if subs else "")
    if a:  # "mata3em ... mara wehde bas": the restaurants only (her line, 2026-12-05)
        leave = f"category = '{a}'"
    return (f"SELECT vendor, MIN(receipt_date) AS receipt_date FROM category_spending{c._w(leave, p)} GROUP BY vendor "
            "HAVING COUNT(DISTINCT receipt_id) = 1 ORDER BY receipt_date")


def b_lirareceipts(a, p, s, d):
    """The receipts paid in lira (R14, li3-32's form)."""
    lira = "currency = 'LBP'"
    return f"SELECT SUM(total) AS total_spent FROM receipts{c._w(lira, p)}"


def b_lastreceiptat(a, p, s, d):
    """My last receipt from a shop (R26, its fixed form)."""
    return (f"SELECT receipt_date, vendor, currency, total, total_usd FROM receipts{c._w(w._shop(a, d))} "
            "ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")


def b_pharmacies(a, p, s, d):
    """ "el saydaliyet / the pharmacies": every one of the user's (R07, ph-t-12's form): visits."""
    shops = [x for x in d.shops if "pharmacie" in x.lower()]
    if len(shops) < 2:
        raise w.DraftError(f"user {d.user.number} has fewer than two pharmacies")
    return f"SELECT COUNT(DISTINCT receipt_id) AS visits FROM receipts{c._w(f'vendor IN ({_names(chr(124).join(shops))})', p)}"


def b_pharmaciestotal(a, p, s, d):
    """ "adesh sarafet 3al saydaliyet": spending at every one of the user's pharmacies."""
    shops = [x for x in d.shops if "pharmacie" in x.lower()]
    if len(shops) < 2:
        raise w.DraftError(f"user {d.user.number} has fewer than two pharmacies")
    return (f"SELECT currency, SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd FROM receipts"
            f"{c._w(f'vendor IN ({_names(chr(124).join(shops))})', p)} GROUP BY currency")


c.BUILDERS["pharmaciestotal"] = b_pharmaciestotal
c.BUILDERS.update({"priciestall": b_priciestall, "lastshop": b_lastshop, "ghele": rq.b_ghele, "topitems": b_topitems,
                   "shareshop": b_shareshop, "shareitem": b_shareitem, "shopsboth": b_shopsboth, "catsboth": b_catsboth,
                   "newitems": b_newitems, "onceshops": b_onceshops, "lirareceipts": b_lirareceipts,
                   "lastreceiptat": b_lastreceiptat, "pharmacies": b_pharmacies})  # fmt: skip
c.WHAT.update({"priciestall": "the priciest thing bought", "lastshop": "the last visit to {a}",
               "ghele": "how much {a}'s price went up", "topitems": "the 3 items spent most on",
               "shareshop": "{a}'s share of the spending", "shareitem": "{a}'s share of the spending on items",
               "shopsboth": "{a} together, one total", "catsboth": "{a} together, one total",
               "newitems": "things bought for the first time", "onceshops": "shops visited only once",
               "lirareceipts": "the receipts paid in lira", "lastreceiptat": "the last receipt from {a}",
               "pharmacies": "visits to every pharmacy", "pharmaciestotal": "spent at every pharmacy"})  # what the review says each one gives

# Budgets and subscriptions (0024, her calls of 2026-12-05): the views, not receipts. The argument is a category or
# nothing (every budget); the month is the builder's ("budgetslm": last month's).
from research.dataset import budgets_subs as bs  # noqa: E402

_LAST_MONTH = "date_trunc('month', CURRENT_DATE) - INTERVAL '1 month'"
c.BUILDERS.update({
    "budgets": lambda a, p, s, d: bs.budget_sql(a or None),
    "budgetslm": lambda a, p, s, d: bs.budget_sql(a or None, _LAST_MONTH),
    "budgetsused": lambda a, p, s, d: bs.budget_sql(None, used_up=True),
    "budgethist": lambda a, p, s, d: bs.budget_history_sql(a),
    "subs": lambda a, p, s, d: bs.SUBSCRIPTIONS_SQL,
    "subsdue": lambda a, p, s, d: bs.subscriptions_due_sql(int(a) if a else None),
    "subsmonthly": lambda a, p, s, d: bs.SUBSCRIPTIONS_MONTHLY_SQL,
})  # fmt: skip
c.WHAT.update({"budgets": "this month's budget (for {a}, or every one) with spent and remaining",
               "budgetslm": "last month's budget (for {a}, or every one) with spent and remaining",
               "budgetsused": "the budgets used up this month", "budgethist": "{a}'s budget month by month",
               "subs": "every subscription with its price and next payment",
               "subsdue": "the subscriptions due in the next {a} days (none: by the end of this month)",
               "subsmonthly": "what the monthly subscriptions add up to"})  # fmt: skip
# Her friend's chat (2026-12-05): "shu hene haw l 90$?" after a category's total is that category's purchases; "adey
# saref aktar she be 7ayete kela?" is the biggest receipt of all.
c.BUILDERS.update({
    "listcat": lambda a, p, s, d: ("SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases"
                                   f"{c._w(f'category = {chr(39)}{a}{chr(39)}', p)} ORDER BY receipt_date"),
    "biggest": lambda a, p, s, d: f"SELECT receipt_date, vendor, currency, total, total_usd FROM receipts{c._w(p)} "
                                  "ORDER BY total_usd DESC LIMIT 1",
})  # fmt: skip
c.WHAT.update({"listcat": "what was bought in {a}, line by line", "biggest": "the biggest receipt"})
# "shu hene haw l masari?" / "kif sar budget el shopping hl2d?": where the category's money went, receipt by receipt, so it
# adds up to the total (a receipt with no item lines is in it too, unlike "listcat").
c.BUILDERS["catlines"] = lambda a, p, s, d: ("SELECT receipt_date, vendor, currency, SUM(amount) AS amount FROM "
                                            f"category_spending{c._w(f'category = {chr(39)}{a}{chr(39)}', p)} "
                                            "GROUP BY receipt_id, receipt_date, vendor, currency ORDER BY receipt_date")
c.WHAT["catlines"] = "where the {a} money went, receipt by receipt"
# Her budget sentences (review of 2026-12-05): budgets still open, two named together, the ones over most this year,
# and every budget month by month.
c.BUILDERS.update({
    "budgetsleft": lambda a, p, s, d: ("SELECT category, currency, monthly_limit, spent, remaining FROM budgets WHERE "
                                       f"month = {bs.THIS_MONTH} AND remaining > 0 ORDER BY category"),
    "budgets2": lambda a, p, s, d: ("SELECT category, currency, monthly_limit, spent, remaining FROM budgets WHERE "
                                    f"month = {bs.THIS_MONTH} AND category IN ({_names(a)}) ORDER BY category"),
    "budgetsoveryear": lambda a, p, s, d: ("SELECT category, COUNT(*) AS months_over FROM budgets WHERE remaining < 0 "
                                           "AND month >= date_trunc('year', CURRENT_DATE) AND month <= "
                                           f"{bs.THIS_MONTH} GROUP BY category ORDER BY months_over DESC"),
    "budgethistall": lambda a, p, s, d: ("SELECT category, month, currency, monthly_limit FROM budgets WHERE month <= "
                                         f"{bs.THIS_MONTH} ORDER BY category, month"),
})  # fmt: skip
# When and on which receipt a budget went over, other months, percentages, the daily allowance left, months over, one
# subscription by name, the priciest one, and "this receipt" (her "go, anticipate them", 2026-12-05). The argument of
# the month builders is "<category>|<when>": when is tm, lm, ly or a month number (the most recent one up to today).
_OVER_COLUMNS = "category, currency, monthly_limit, spent, went_over_on, went_over_at, went_over_amount"


def _budget_month(when: str, d) -> str:
    if when in ("", "tm"):
        return bs.THIS_MONTH
    if when == "lm":
        return _LAST_MONTH
    number = int(when)
    year = d.today.year if number <= d.today.month else d.today.year - 1
    return f"'{year}-{number:02d}-01'"


def _cat_when(a: str) -> tuple[str, str]:
    category, _, when = a.partition("|")
    return category, when


def b_budgetwhen(a, p, s, d):
    category, when = _cat_when(a)
    month = _budget_month(when, d)
    if category:
        return f"SELECT {_OVER_COLUMNS} FROM budgets WHERE month = {month} AND category = '{category}'"
    return f"SELECT {_OVER_COLUMNS} FROM budgets WHERE month = {month} AND went_over_on IS NOT NULL ORDER BY went_over_on"


def b_budgetsmon(a, p, s, d):
    category, when = _cat_when(a)
    if when == "ly":
        where = ("month >= date_trunc('year', CURRENT_DATE) - INTERVAL '1 year' AND month < date_trunc('year', CURRENT_DATE)"
                 + (f" AND category = '{category}'" if category else ""))  # fmt: skip
        return f"SELECT month, category, currency, monthly_limit, spent, remaining FROM budgets WHERE {where} ORDER BY category, month"
    return bs.budget_sql(category or None, _budget_month(when, d))


def b_budgetsweek(a, p, s, d):
    """ "tkhatayt shi budget el jem3a el madye?": the budgets that went over on a day of that week."""
    week = {"lw": ("date_trunc('week', CURRENT_DATE) - INTERVAL '1 week'", "date_trunc('week', CURRENT_DATE)"),
            "tw": ("date_trunc('week', CURRENT_DATE)", "date_trunc('week', CURRENT_DATE) + INTERVAL '1 week'")}[a or "lw"]
    return (f"SELECT {_OVER_COLUMNS} FROM budgets WHERE went_over_on >= {week[0]} AND went_over_on < {week[1]} "
            "ORDER BY went_over_on")  # fmt: skip


def b_budgetpct(a, p, s, d):
    where = f"month = {bs.THIS_MONTH}" + (f" AND category = '{a}'" if a else "")
    return (f"SELECT category, currency, monthly_limit, spent, ROUND(100.0 * spent / monthly_limit, 1) AS percent_used "
            f"FROM budgets WHERE {where} ORDER BY percent_used DESC")  # fmt: skip


def b_budgetclosest(a, p, s, d):
    return ("SELECT category, currency, monthly_limit, spent, remaining, ROUND(100.0 * spent / monthly_limit, 1) AS "
            f"percent_used FROM budgets WHERE month = {bs.THIS_MONTH} AND remaining > 0 ORDER BY percent_used DESC LIMIT 1")


def b_budgetperday(a, p, s, d):
    days = "((date_trunc('month', CURRENT_DATE) + INTERVAL '1 month')::date - CURRENT_DATE)"
    return (f"SELECT category, currency, remaining, {days} AS days_left, ROUND(remaining / {days}, 2) AS per_day "
            f"FROM budgets WHERE month = {bs.THIS_MONTH} AND category = '{a}'")  # fmt: skip


def b_budgetmonthsover(a, p, s, d):
    return (f"SELECT month, currency, monthly_limit, spent, remaining FROM budgets WHERE category = '{a}' AND remaining < 0 "
            f"AND month <= {bs.THIS_MONTH} ORDER BY month")  # fmt: skip


def b_budgetvs(a, p, s, d):
    return (f"SELECT month, currency, monthly_limit, spent, remaining FROM budgets WHERE category = '{a}' AND month IN "
            f"({_LAST_MONTH}, {bs.THIS_MONTH}) ORDER BY month")  # fmt: skip


def b_subone(a, p, s, d):
    return f"SELECT name, amount, currency, repeats, next_payment FROM subscriptions WHERE name = '{a}'"


def b_lastcatreceipt(a, p, s, d):
    """ "bi hay el groceries receipt 3a shu aktar she dafa3et?": the items of that category's latest receipt in the
    period, dearest first, with its date and shop (so the answer is about that receipt, not the month)."""
    latest = (f"SELECT receipt_id FROM category_spending{c._w(f'category = {chr(39)}{a}{chr(39)}', p)} "
              "ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")  # fmt: skip
    return (f"SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases WHERE receipt_id = ({latest}) "
            "ORDER BY line_total_usd DESC")  # fmt: skip


def b_budgetperweek(a, p, s, d):
    """ "aday byeb2ale budget lal dining per week": what is left, per week until the month ends."""
    days = "((date_trunc('month', CURRENT_DATE) + INTERVAL '1 month')::date - CURRENT_DATE)"
    return (f"SELECT category, currency, remaining, {days} AS days_left, ROUND(remaining * 7 / {days}, 2) AS per_week "
            f"FROM budgets WHERE month = {bs.THIS_MONTH} AND category = '{a}'")  # fmt: skip


def b_shopsince(a, p, s, d):
    """ "aymta balashet edfa3 netflix / adey sarle meshterek netflix": the first receipt from it, and how many since."""
    return f"SELECT MIN(receipt_date) AS first_date, COUNT(DISTINCT receipt_id) AS payments FROM receipts WHERE vendor = '{a}'"


c.BUILDERS.update({"budgetperweek": b_budgetperweek, "shopsince": b_shopsince})
c.WHAT.update({"budgetperweek": "what is left of the {a} budget per week until the month ends",
               "shopsince": "the first receipt from {a}, and how many since"})
c.BUILDERS.update({"budgetwhen": b_budgetwhen, "budgetsmon": b_budgetsmon, "budgetsweek": b_budgetsweek,
                   "budgetpct": b_budgetpct, "budgetclosest": b_budgetclosest, "budgetperday": b_budgetperday,
                   "budgetmonthsover": b_budgetmonthsover, "budgetvs": b_budgetvs, "subone": b_subone,
                   "subtop": lambda a, p, s, d: "SELECT name, amount, currency, next_payment FROM subscriptions "
                                                "ORDER BY amount DESC LIMIT 1",
                   "lastcatreceipt": b_lastcatreceipt})  # fmt: skip
c.WHAT.update({"budgetwhen": "when and on which receipt the budget went over ({a})",
               "budgetsmon": "the budgets of that month ({a})", "budgetsweek": "the budgets that went over that week",
               "budgetpct": "the share of the budget used ({a})", "budgetclosest": "the budget closest to running out",
               "budgetperday": "what is left of the {a} budget per day until the month ends",
               "budgetmonthsover": "the months the {a} budget went over", "budgetvs": "the {a} budget this month and last",
               "subone": "the {a} subscription and its next payment", "subtop": "the priciest subscription",
               "lastcatreceipt": "the items of the latest {a} receipt, dearest first"})  # fmt: skip
c.WHAT.update({"budgetsleft": "the budgets with money left this month", "budgets2": "this month's budgets for {a}",
               "budgetsoveryear": "how many months each budget went over this year",
               "budgethistall": "every budget's limit month by month"})


HER_LINES = build.DATA_DIR / "her" / "lines_train.jsonl"


def her_sentences() -> set[str]:
    """Every question of hers in training (her_lines.py: her own turns and their earlier ones)."""
    import re  # noqa: PLC0415

    found: set[str] = set()
    if HER_LINES.exists():
        for line in HER_LINES.read_text(encoding="utf-8").splitlines():
            found |= set(re.findall(r"^Question: (.*)$", json.loads(line)["messages"][0]["content"], re.M))
    return found


# Forms she wrote herself in reports/ft10_review.md ("kef/kif tghayar ... se3r el benzine?"): kept although one is also a
# question of the repo's sets (its score there is no longer unseen; the report says so).
WRITTEN_IN_HER_REVIEW = frozenset({"kif tghayar se3r el burger?", "kef tghayar se3r el benzine?",
                                   "kif tghayar se3r el benzine?"})


def test_copies(questions: list[str]) -> dict[str, list[str]]:
    """ft8's copy check, against every test question except hers: her sentences are training lines now (her decision
    of 2026-12-05), and these drafts are variants of them on purpose."""
    from research.evaluation.ft5_leak import leaks, near_copies  # noqa: PLC0415

    hers = her_sentences()
    # held-out C is her rewrite of the repo's sets ("kif tghayar se3r el burger?" -> her "kef t8ayar se3r el burger?"):
    # a repo test question that is hers in another spelling, or shares 8 words with one of hers, is the same item
    tests = [q for q in w.test_questions() if q not in hers and not leaks([q], list(hers)) and not near_copies([q], list(hers))]
    found: dict[str, list[str]] = {}
    for question in questions:
        if question in WRITTEN_IN_HER_REVIEW:
            continue
        why = [f"leak: {hit}" for hit in leaks(tests, [question])]
        why += [f"spelling copy: {hit}" for hit in near_copies(tests, [question])]
        if why:
            found[question] = why
    return found


c.test_copies = test_copies  # this batch's review and replay


# Her ruling of 2026-12-05: "bi / mn ekher shaher" is last month, "bi ekher el shaher" the end of the month (asked
# back), "bi ekher shaher el madi" the end of LAST month: its 21st to its last day, written out as dates like the
# other end-of-month lines (e-this, e-named). Period key "elm".
_period_sql = c.period_sql


def period_sql(key: str, today) -> str:
    if key == "elm":
        first = today.replace(day=1)
        start = (first - timedelta(days=1)).replace(day=21)
        return f"receipt_date >= '{start.isoformat()}' AND receipt_date < '{first.isoformat()}'"
    if key in DAYS:  # the meal lines (her call of 2026-12-05: "tghadayt" is any Dining), as prompt.py writes them
        return DAYS[key]
    return _period_sql(key, today)


DAYS = {"td": "receipt_date = CURRENT_DATE", "yd": "receipt_date = CURRENT_DATE - 1"}
_period_words = c.period_words


def period_words(key: str, today) -> str:
    return {"td": "today", "yd": "yesterday", "elm": "the end of last month"}.get(key) or _period_words(key, today)


c.period_words = period_words


c.period_sql = period_sql


def read_drafts() -> list:
    chats = [chat for path in (ARABIZI, GAPS) if path.exists() for chat in c.read_drafts(path, PARTS, PARTS)]  # a first turn may stand alone
    for chat in chats:
        for turn in chat.turns:
            if turn.form == "CLARIFY" and (forms := f8.ask_back_forms("CLARIFY: " + turn.gold.split(";", 1)[1].strip())):
                if forms not in c.LOCAL_FORMS:
                    c.LOCAL_FORMS.append(forms)
    return chats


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
    elif args.review:  # one file: the ft9 chats (her neutral reactions in) and these variants
        jobs = [*c.read_jobs(f9.JOBS_FILE), *c.read_jobs(JOBS_FILE)]
        c.review(jobs, REVIEW_FILE, [*f9.read_drafts(), *read_drafts()], {**f9.TITLES, **TITLES},
                 "Fine-tune 10: the ft9 chats and your constructions")  # fmt: skip
        print("written", REVIEW_FILE)
    else:
        print(c.replay(REVIEWED, JOBS_FILE, build.DATA_DIR / "ft10", "chats", "ft10_chats"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
