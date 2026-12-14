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
    # by price, as "a8la ishtirak" (ORDER BY amount DESC LIMIT 1) does: the cheapest one, or every one dearest first
    # (the full audit, A11, 2026-12-09: these were ordered by the next payment)
    "subscheap": lambda a, p, s, d: bs.SUBSCRIPTIONS_SQL.replace("ORDER BY next_payment", "ORDER BY amount LIMIT 1"),
    "subsbyprice": lambda a, p, s, d: bs.SUBSCRIPTIONS_SQL.replace("ORDER BY next_payment", "ORDER BY amount DESC"),
})  # fmt: skip
c.WHAT.update({"budgets": "this month's budget (for {a}, or every one) with spent and remaining",
               "budgetslm": "last month's budget (for {a}, or every one) with spent and remaining",
               "budgetsused": "the budgets used up this month", "budgethist": "{a}'s budget month by month",
               "subs": "every subscription with its price and next payment",
               "subsdue": lambda a: f"the subscriptions due in the next {a} days" if a else "the subscriptions due by the end of this month",
               "subsmonthly": "what the monthly subscriptions add up to",
               "subscheap": "the cheapest subscription", "subsbyprice": "every subscription, dearest first"})  # fmt: skip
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


def b_biggestitems(a, p, s, d):
    """ "shu aktar she dafa3et 3ley masari be hal fatura?" after the biggest receipt: that receipt's items, dearest
    first (her friend's chat, 2026-12-06)."""
    biggest = f"SELECT receipt_id FROM receipts{c._w(p)} ORDER BY total_usd DESC LIMIT 1"
    return (f"SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases WHERE receipt_id = ({biggest}) "
            "ORDER BY line_total_usd DESC")  # fmt: skip


def b_lastatitems(a, p, s, d):
    """ "shu jebet bi hay el fatura?" after the last receipt from a shop: that receipt's items, dearest first."""
    last = f"SELECT receipt_id FROM receipts{c._w(w._shop(a, d))} ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1"
    return (f"SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases WHERE receipt_id = ({last}) "
            "ORDER BY line_total_usd DESC")  # fmt: skip


def b_prevatitems(a, p, s, d):
    """ "la2 yali abla" after the last receipt from a shop: the receipt before it, its items dearest first."""
    prev = (f"SELECT receipt_id FROM receipts{c._w(w._shop(a, d))} ORDER BY receipt_date DESC, receipt_id DESC "
            "LIMIT 1 OFFSET 1")
    return (f"SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases WHERE receipt_id = ({prev}) "
            "ORDER BY line_total_usd DESC")  # fmt: skip


def b_biggestat(a, p, s, d):
    """ "adesh sarafet 3and X?" then "shu aghla fatoura honik?": the biggest receipt from that shop, same period."""
    return (f"SELECT receipt_date, vendor, currency, total, total_usd FROM receipts{c._w(w._shop(a, d), p)} "
            "ORDER BY total_usd DESC LIMIT 1")


def b_biggestatitems(a, p, s, d):
    """ ... then "shu kein fiha?": that receipt's items, dearest first."""
    biggest = f"SELECT receipt_id FROM receipts{c._w(w._shop(a, d), p)} ORDER BY total_usd DESC LIMIT 1"
    return (f"SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases WHERE receipt_id = ({biggest}) "
            "ORDER BY line_total_usd DESC")  # fmt: skip


def _one_receipt(a, p, d):
    """The receipt a follow-up points at: "big" the biggest of the period, "last:<shop>" a shop's last one."""
    if a.startswith("last:"):
        return (f"SELECT receipt_id FROM receipts{c._w(w._shop(a[5:], d))} "
                "ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")
    return f"SELECT receipt_id FROM receipts{c._w(p)} ORDER BY total_usd DESC LIMIT 1"


def b_itemsofcheap(a, p, s, d):
    """ "shu arkhas shi bi hal fatoura?": the items of the receipt pointed at, cheapest first (her call, 2026-12-06:
    a follow-up on one receipt need not be about the dearest)."""
    return (f"SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases "
            f"WHERE receipt_id = ({_one_receipt(a, p, d)}) ORDER BY line_total_usd")


def b_itemcount(a, p, s, d):
    """ "kam gharad ken fiha?": how many lines the receipt pointed at has (2026-12-06)."""
    return f"SELECT COUNT(*) AS items FROM purchases WHERE receipt_id = ({_one_receipt(a, p, d)})"


def b_iteminreceipt(a, p, s, d):
    """ "adesh dafa3et 3al X bi hay el fatoura?" / "fi delivery fiha?": one item on the receipt pointed at.
    The argument is "<receipt>|<item>"."""
    which, item = a.split("|")
    return (f"SELECT item_name, currency, line_total FROM purchases WHERE receipt_id = ({_one_receipt(which, p, d)}) "
            f"AND item_name = '{item}'")


def b_receiptof(a, p, s, d):
    """ "aymta kenet hal fatoura?" / "bel lira dafa3ta?": the receipt pointed at, its date, shop, currency and total."""
    return (f"SELECT receipt_date, vendor, currency, total FROM receipts "
            f"WHERE receipt_id = ({_one_receipt(a, p, d)})")


def b_smallestat(a, p, s, d):
    """ "adesh sarafet 3and X?" then "shu arkhas fatoura honik?": the smallest receipt from that shop, same period."""
    return (f"SELECT receipt_date, vendor, currency, total, total_usd FROM receipts{c._w(w._shop(a, d), p)} "
            "ORDER BY total_usd LIMIT 1")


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


def b_biggestpay(a, p, s, d):
    """ "aktar mara def3a 3alaya aal tyeb": the single biggest line paid for it (held-out S7f's form, 2026-12-07:
    ft10 read "mara" as ekher mara, 718 lines against 1)."""
    return (f"SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases"
            f"{c._w(w._item_filter(a, d), p)} ORDER BY line_total_usd DESC, receipt_date DESC LIMIT 1")


def b_dearesttime(a, p, s, d):
    """ "aghla mara jebt X": the purchase where its price (per piece, compared in dollars) was highest."""
    return (f"SELECT receipt_date, vendor, item_name, currency, {w.PRICE} AS price FROM purchases"
            f"{c._w(w._item_filter(a, d), p)} ORDER BY line_total_usd / quantity DESC, receipt_date DESC LIMIT 1")


def b_cheapesttime(a, p, s, d):
    """ "arkhas mara shtarayt X": the purchase where its price was lowest (held-out S7d's form)."""
    return (f"SELECT receipt_date, vendor, item_name, currency, {w.PRICE} AS price FROM purchases"
            f"{c._w(w._item_filter(a, d), p)} ORDER BY line_total_usd / quantity, receipt_date DESC LIMIT 1")


def b_risers(a, p, s, d):
    """ "shu ghele aktar shi hal sene?": the 3 things whose price rose most, first price against the latest in the
    period (prompt kind M10b's shape; held-out K24, which ft10 read as "the dearest thing")."""
    unit_price = ("AVG(CASE WHEN size_unit IN ('g', 'ml') THEN COALESCE(unit_price, line_total / quantity) / size_amount "
                  "* 1000 WHEN size_unit = 'pcs' THEN COALESCE(unit_price, line_total / quantity) / size_amount ELSE "
                  "COALESCE(unit_price, line_total / quantity) END)")
    key = "item_name, currency, unit"
    return (f"WITH d AS (SELECT item_name, currency, COALESCE(size_unit, '') AS unit, receipt_date, {unit_price} AS price "
            f"FROM purchases{c._w(p)} GROUP BY 1, 2, 3, 4), "
            f"f AS (SELECT DISTINCT ON ({key}) {key}, receipt_date AS first_date, price AS first_price FROM d "
            f"ORDER BY {key}, receipt_date), "
            f"l AS (SELECT DISTINCT ON ({key}) {key}, receipt_date AS last_date, price AS last_price FROM d "
            f"ORDER BY {key}, receipt_date DESC) "
            # the prices and the change, or the answer cannot say how much (the full audit, A4, 2026-12-09)
            "SELECT f.item_name, f.currency, f.unit, f.first_date, ROUND(f.first_price, 2) AS first_price, l.last_date, "
            "ROUND(l.last_price, 2) AS last_price, ROUND(100.0 * (l.last_price - f.first_price) / f.first_price, 1) "
            "AS percent_change FROM f JOIN l ON f.item_name = l.item_name AND "
            "f.currency = l.currency AND f.unit = l.unit WHERE l.last_price > f.first_price "
            "ORDER BY (l.last_price - f.first_price) / f.first_price DESC LIMIT 3")


c.BUILDERS.update({"biggestpay": b_biggestpay, "dearesttime": b_dearesttime, "cheapesttime": b_cheapesttime,
                   "risers": b_risers})
c.WHAT.update({"biggestpay": "the single biggest payment for {a}", "dearesttime": "the time {a} cost the most",
               "cheapesttime": "the time {a} cost the least", "risers": "the 3 things whose price went up most"})
c.BUILDERS.update({"budgetperweek": b_budgetperweek, "shopsince": b_shopsince})
c.WHAT.update({"budgetperweek": "what is left of the {a} budget per week until the month ends",
               "shopsince": "the first receipt from {a}, and how many since"})
c.BUILDERS.update({"budgetwhen": b_budgetwhen, "budgetsmon": b_budgetsmon, "budgetsweek": b_budgetsweek,
                   "budgetpct": b_budgetpct, "budgetclosest": b_budgetclosest, "budgetperday": b_budgetperday,
                   "budgetmonthsover": b_budgetmonthsover, "budgetvs": b_budgetvs, "subone": b_subone,
                   "subtop": lambda a, p, s, d: "SELECT name, amount, currency, next_payment FROM subscriptions "
                                                "ORDER BY amount DESC LIMIT 1",
                   "lastcatreceipt": b_lastcatreceipt, "biggestitems": b_biggestitems,
                   "lastatitems": b_lastatitems, "prevatitems": b_prevatitems, "biggestat": b_biggestat,
                   "biggestatitems": b_biggestatitems,
                   "itemsofcheap": b_itemsofcheap, "smallestat": b_smallestat,
                   "itemcount": b_itemcount, "iteminreceipt": b_iteminreceipt, "receiptof": b_receiptof})  # fmt: skip
c.WHAT.update({"budgetwhen": "when and on which receipt the budget went over ({a})",
               "budgetsmon": "the budgets of that month ({a})", "budgetsweek": "the budgets that went over that week",
               "budgetpct": "the share of the budget used ({a})", "budgetclosest": "the budget closest to running out",
               "budgetperday": "what is left of the {a} budget per day until the month ends",
               "budgetmonthsover": "the months the {a} budget went over", "budgetvs": "the {a} budget this month and last",
               "subone": "the {a} subscription and its next payment", "subtop": "the priciest subscription",
               "lastcatreceipt": "the items of the latest {a} receipt, dearest first",
               "biggestitems": "the items of the biggest receipt, dearest first",
               "lastatitems": "the items of the last receipt from {a}, dearest first",
               "prevatitems": "the items of the receipt from {a} before the last one, dearest first",
               "biggestat": "the biggest receipt from {a}", "biggestatitems": "the items of the biggest receipt from {a}",
               "itemsofcheap": "the items of that receipt ({a}), cheapest first", "smallestat": "the smallest receipt from {a}",
               "itemcount": "how many things were on that receipt ({a})", "iteminreceipt": "one item on that receipt ({a})",
               "receiptof": "that receipt ({a}): its date, shop, currency and total"})  # fmt: skip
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
    """Her decision (2026-12-05, again 2026-12-06): no sentence is kept out of training because a test set has it, "the
    actual test is the chatting". Only the tweets (held-out B) stay out, for their unknown licence."""
    from research.evaluation.ft5_leak import leaks, near_copies  # noqa: PLC0415

    tweets = tweet_questions()
    found: dict[str, list[str]] = {}
    for question in questions:
        why = [f"tweet: {hit}" for hit in leaks(tweets, [question])]
        why += [f"tweet spelling copy: {hit}" for hit in near_copies(tweets, [question])]
        if why:
            found[question] = why
    return found


def tweet_questions() -> list[str]:
    """The questions of held-out B (the tweets, outside the repo), or [] when they are not on this machine."""
    from research.dataset import ft7_mix as m7  # noqa: PLC0415

    files = m7.BLIND_FILES
    m7.BLIND_FILES = ("held_out_b.json",)
    try:
        return m7.blind_questions(m7.BLIND)
    finally:
        m7.BLIND_FILES = files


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
