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
from datetime import date, timedelta

from research.dataset import build
from research.dataset import ft6_requests as r
from research.dataset import ft6_words as w
from research.dataset import templates as t

RAW_DIR = build.RAW_DIR / "ft6" / "cards"
DRAFTS = RAW_DIR / "drafts.txt"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
SPEC_PREFIX, CHAT_SPEC_PREFIX = "ft6-cd-", "ft6-ch-cd-"
HER_TEST_WORDS = ("tnayneton", "tnaineton")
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
         "co": "A message that opens with a connector",
         # how people really mix English and Arabic (her point, 2026-11-28): written by hand on where English sits in
         # 16,625 mixed chat messages (reports/ft6_mixing_patterns.md), with "tamem" / "fa" before a real request
         "cm": "English and Arabic mixed the way people mix them"}  # fmt: skip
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


def b_usualbought(a, p, s, d):
    """ "shu 3am njib mn X 3adatan": the items on the most receipts from the shop (ft6_words' usualat; ft6_requests
    gives that name to a price shape)."""
    return w.b_usualat(a, p, s, d)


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


def b_priciestall(a, p, s, d):
    """The priciest item of all (per unit, in USD): ft6_words' "priciest" with no item named (her "shu aghla shi jebto
    mn kel fwatire?")."""
    return (f"SELECT item_name, MAX(line_total_usd / quantity) AS price_usd FROM purchases{w._w(p)} "
            "GROUP BY item_name ORDER BY price_usd DESC LIMIT 1")


# Ten kinds the mix did not have (counted 2026-11-28, reports/ft6_cards_review6.md): an amount limit, the second or
# third of a ranking, a total in one currency. Each is a shape the mix already has with one thing added (a limit on
# total_usd, an OFFSET), so no prompt rule is added. Tried, not promised: about ten lines each.
_RECEIPT_ROWS = "SELECT receipt_date, vendor, currency, total, total_usd FROM receipts"


def b_over(a, p, s, d):
    return f"{_RECEIPT_ROWS}{w._w(f'total_usd > {int(a)}', p)} ORDER BY total_usd DESC"


def b_under(a, p, s, d):
    return f"{_RECEIPT_ROWS}{w._w(f'total_usd < {int(a)}', p)} ORDER BY total_usd DESC"


def b_nover(a, p, s, d):
    return f"SELECT COUNT(*) AS receipt_count FROM receipts{w._w(f'total_usd > {int(a)}', p)}"


def b_nunder(a, p, s, d):
    return f"SELECT COUNT(*) AS receipt_count FROM receipts{w._w(f'total_usd < {int(a)}', p)}"


def b_itemsover(a, p, s, d):
    return ("SELECT receipt_date, vendor, item_name, currency, line_total, line_total_usd FROM purchases"
            f"{w._w(f'line_total_usd > {int(a)}', p)} ORDER BY line_total_usd DESC")


def b_nthshop(a, p, s, d):
    return r.BUILDERS["topshop"](a, p, s, d) + f" OFFSET {int(a) - 1}"


def b_nthreceipt(a, p, s, d):
    return r.BUILDERS["receiptsby"](a, p, s, d) + f" LIMIT 1 OFFSET {int(a) - 1}"


def b_nthitem(a, p, s, d):
    return r.BUILDERS["itemsby"](a, p, s, d) + f" LIMIT 1 OFFSET {int(a) - 1}"


def b_itemsunder(a, p, s, d):
    return ("SELECT receipt_date, vendor, item_name, currency, line_total, line_total_usd FROM purchases"
            f"{w._w(f'line_total_usd < {int(a)}', p)} ORDER BY line_total_usd DESC")


def b_nthrest(a, p, s, d):
    """Her chat (2026-11-29): "aktar mataam ekli eendo" -> "w tene aktar?" -> "w l telet?" ..."""
    return r.BUILDERS["toprest"]("1", p, s, d) + f" OFFSET {int(a) - 1}"


def _per_unit(p: str, order: str, a) -> str:
    return (f"SELECT item_name, {'MAX' if order == 'DESC' else 'MIN'}(line_total_usd / quantity) AS price_usd FROM "
            f"purchases{w._w(p)} GROUP BY item_name ORDER BY price_usd {order} LIMIT 1 OFFSET {int(a) - 1}")


def b_nthpriciest(a, p, s, d):
    return _per_unit(p, "DESC", a)


def b_nthcheapest(a, p, s, d):
    return _per_unit(p, "ASC", a)


def b_once(a, p, s, d):
    """ "Something I bought once and never again": the items on one receipt only."""
    return (f"SELECT item_name, MIN(receipt_date) AS bought_on FROM purchases{w._w(p)} GROUP BY item_name "
            "HAVING COUNT(DISTINCT receipt_id) = 1 ORDER BY bought_on DESC")


def b_lastn(a, p, s, d):
    """ "My last 3 receipts": newest first, N of them (the order the mix uses for "the latest receipt")."""
    return f"{_RECEIPT_ROWS}{w._w(w._shop(s, d) if s else '', p)} ORDER BY receipt_date DESC, receipt_id DESC LIMIT {int(a)}"


_LBP_ROWS = "SELECT receipt_date, vendor, currency, total, total_lbp FROM receipts"


def b_overlbp(a, p, s, d):
    return f"{_LBP_ROWS}{w._w(f'total_lbp > {int(a)}', p)} ORDER BY total_lbp DESC"


def b_underlbp(a, p, s, d):
    return f"{_LBP_ROWS}{w._w(f'total_lbp < {int(a)}', p)} ORDER BY total_lbp DESC"


def b_noverlbp(a, p, s, d):
    return f"SELECT COUNT(*) AS receipt_count FROM receipts{w._w(f'total_lbp > {int(a)}', p)}"


def b_topreceiptshop(a, p, s, d):
    """ "aya fatoura kenet el aghla bayneton?" after the receipts of one shop: that shop's biggest receipt."""
    return f"{_RECEIPT_ROWS}{w._w(w._shop(a, d), p)} ORDER BY total_usd DESC LIMIT 1"


def b_catreceiptlist(a, p, s, d):
    """ "farjine fawatir el supermarket taba3 hal jem3a": the receipts with something of that category (the mix's
    shape for the last restaurant: receipt_id IN the category's receipts)."""
    inside = f"receipt_id IN (SELECT receipt_id FROM category_spending WHERE category = {t.quoted(a)})"
    return f"{_RECEIPT_ROWS}{w._w(inside, p)} ORDER BY receipt_date"


def _last_weeks(a) -> str:
    return f"receipt_date > CURRENT_DATE - {int(a) * 7} AND receipt_date <= CURRENT_DATE"  # as the mix's "last 2 weeks"


def b_totalweeks(a, p, s, d):
    """ "adde sarafet ekher 4 jem3at?": the last N weeks up to today."""
    return t.money("receipts", "total", _last_weeks(a))


def b_weekavg(a, p, s, d):
    """ "adde 3am esrof bel jem3a bel motawassit?" (hers, 2026-11-29): the last N weeks' total over N, as the usual
    amount a month is three months' total over three. With no window named, the last 4 weeks."""
    return (f"SELECT currency, ROUND(SUM(total) / {int(a)}.0, 2) AS average_per_week, ROUND(SUM(total_usd) / {int(a)}.0, 2) "
            f"AS average_per_week_usd FROM receipts{t._where(_last_weeks(a))} GROUP BY currency")


def b_catrise(a, p, s, d):
    """ "3a shu zed masroufe aktar shi hal shaher?" (hers): each category this month and the month before, only those that
    rose, the biggest rise first; "aktar shi" keeps the first one (a = "1"). The rounding category is no spending of the user's."""
    this_month = "receipt_date >= date_trunc('month', CURRENT_DATE)"
    span = ("receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '1 month' AND receipt_date < "
            "date_trunc('month', CURRENT_DATE) + INTERVAL '1 month'")
    return (f"SELECT category, SUM(CASE WHEN {this_month} THEN amount_usd ELSE 0 END) AS this_month_usd, "
            f"SUM(CASE WHEN {this_month} THEN 0 ELSE amount_usd END) AS last_month_usd, "
            f"SUM(CASE WHEN {this_month} THEN amount_usd ELSE -amount_usd END) AS change_usd FROM category_spending"
            f"{t._where("category <> 'Tax, discounts & rounding'", span)} GROUP BY category "
            f"HAVING SUM(CASE WHEN {this_month} THEN amount_usd ELSE -amount_usd END) > 0 "  # only what rose
            "ORDER BY change_usd DESC" + (" LIMIT 1" if a == "1" else ""))


def b_totalexcept(a, p, s, d):
    """ "eza ma 7asabna el rent, adde byeb2a?" (hers): the total with one category left out."""
    return t.money("category_spending", "amount", f"category <> {t.quoted(a)}", p)


# "Zero" (her lines, 2026-11-29, reports/ft6_final_batch_review.md part 4): the days of a period with no receipt, the
# categories spent on before but not in a period, and the discount on the receipt just shown. No prompt rule.
_DAYS = {  # a period's first and last day: a period that has not ended stops at today
    w.PERIODS["tm"]: ("date_trunc('month', CURRENT_DATE)", "CURRENT_DATE"),
    w.PERIODS["tw"]: ("date_trunc('week', CURRENT_DATE)", "CURRENT_DATE"),
    w.PERIODS["lm"]: ("date_trunc('month', CURRENT_DATE) - INTERVAL '1 month'",
                      "date_trunc('month', CURRENT_DATE) - INTERVAL '1 day'"),
    w.PERIODS["lw"]: ("date_trunc('week', CURRENT_DATE) - INTERVAL '1 week'",
                      "date_trunc('week', CURRENT_DATE) - INTERVAL '1 day'"),
}


def b_nospenddays(a, p, s, d):
    """ "fi shi yom hal shaher ken masroufe fi sefr?": every day of the period (up to today) with no receipt. The days
    are the period's first day plus 0 to 30: the app's guard refuses generate_series (sql_guard.py: no function in
    FROM, and generate_series is not an allowed function), and a VALUES list passes it."""
    if p not in _DAYS:
        raise w.DraftError(f"no list of days for the period {p!r}")
    first, last = _DAYS[p]
    numbers = ", ".join(f"({n})" for n in range(31))
    return (f"SELECT day FROM (SELECT ({first} + n * INTERVAL '1 day')::date AS day FROM (VALUES {numbers}) AS t(n)) "
            f"AS days WHERE day <= {last} AND day NOT IN (SELECT receipt_date FROM receipts{w._w(p)}) ORDER BY day")


def b_nospendcats(a, p, s, d):
    """ "categories masroufe 3alayon sefr hal shaher": the categories spent on outside the period but not in it (for
    this month or this week, outside is before), the rounding category left out (it is no spending of the user's)."""
    return (f"SELECT DISTINCT category FROM category_spending WHERE category <> {t.quoted(t.TAX_CATEGORY)} AND category "
            f"NOT IN (SELECT category FROM category_spending{w._w(p)}) ORDER BY category")


def _receipt_discount(receipt: str) -> str:
    """The 'Tax, discounts & rounding' amount of one receipt (batch 5's tax shape, on that receipt only)."""
    return t.money("category_spending", "amount", f"category = {t.quoted(t.TAX_CATEGORY)}", f"receipt_id = ({receipt})")


def b_discountlast(a, p, s, d):
    """ "ya3ne el discount 3a hayde el fatoura sefr?" after the latest receipt of a shop (lastreceipt, lastitems): that
    receipt, found the same way."""
    return _receipt_discount(f"SELECT receipt_id FROM receipts{t._where(w._shop(a, d))} ORDER BY receipt_date DESC, "
                             "receipt_id DESC LIMIT 1")


def b_discounttop(a, p, s, d):
    """The same after a shop's biggest receipt (topreceiptshop): that receipt, found the same way."""
    return _receipt_discount(f"SELECT receipt_id FROM receipts{w._w(w._shop(a, d), p)} ORDER BY total_usd DESC LIMIT 1")


def b_ratelast(a, p, s, d):
    """ "Which rate do you use?": the rate saved on the latest receipt (its lira total over its dollar total). Her
    point, 2026-11-29: the app converts dollars and lira, so it cannot refuse to say at which rate."""
    return ("SELECT receipt_date, ROUND(total_lbp / total_usd) AS lbp_per_usd FROM receipts "
            "ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")


def b_rate(a, p, s, d):
    """The rates of the receipts of a period: "at which rate?" after a total in lira or in dollars."""
    return f"SELECT DISTINCT ROUND(total_lbp / total_usd) AS lbp_per_usd FROM receipts{w._w(p)} ORDER BY lbp_per_usd"


def b_twice(a, p, s, d):
    """The same receipt added twice: one shop, one day, one total, more than once."""
    return (f"SELECT receipt_date, vendor, currency, total, COUNT(*) AS times FROM receipts{w._w(p)} "
            "GROUP BY receipt_date, vendor, currency, total HAVING COUNT(*) > 1 ORDER BY receipt_date")


def b_totalusd(a, p, s, d):
    return f"SELECT SUM(total_usd) AS total_spent_usd FROM receipts{w._w(w._shop(s, d) if s else '', p)}"


def b_totallbp(a, p, s, d):
    return f"SELECT SUM(total_lbp) AS total_spent_lbp FROM receipts{w._w(w._shop(s, d) if s else '', p)}"


def _usual_columns(amount: str) -> tuple[str, str]:
    return amount, f"{amount}_usd"


def b_usualsofar(a, p, s, d):
    """ "w hayda ktir?" after this month's total (her ruling, 2026-11-30): this month so far, and the usual amount for the
    same days of the month: each of the last 3 complete months up to today's day of the month, added up, divided by the
    number of those months that have any receipt at all (NULL when none has). Per currency, with the USD value. The view
    and the filter are the earlier turn's: all receipts (at the shop, if named), a category ("cat:Dining") or items."""
    view, amount, condition = _view(a, s, d)
    start = "date_trunc('month', CURRENT_DATE)"
    months = (f"NULLIF((SELECT COUNT(DISTINCT date_trunc('month', receipt_date)) FROM receipts WHERE receipt_date >= "
              f"{start} - INTERVAL '3 months' AND receipt_date < {start}), 0)")
    same_days = f"receipt_date < {start} AND EXTRACT(DAY FROM receipt_date) <= EXTRACT(DAY FROM CURRENT_DATE)"
    columns = []
    for column, name in zip(_usual_columns(amount), ("", "_usd")):
        columns += [f"SUM({column}) FILTER (WHERE receipt_date >= {start}) AS this_month_so_far{name}",
                    f"ROUND(SUM({column}) FILTER (WHERE {same_days}) / {months}, 2) AS usual_so_far{name}"]  # fmt: skip
    window = f"receipt_date >= {start} - INTERVAL '3 months'"
    return f"SELECT currency, {', '.join(columns)} FROM {view}{t._where(condition, window)} GROUP BY currency"


def b_usualmonth(a, p, s, d):
    """ "w hayda ktir?" after a complete past month's total (last month): that month against the usual complete month, the
    3 complete months before it added up and divided by 3 (months with none count as 0: the rule of "how much do I
    usually spend a month"). Per currency, with the USD value."""
    view, amount, condition = _view(a, s, d)
    start = "date_trunc('month', CURRENT_DATE)"
    columns = []
    for column, name in zip(_usual_columns(amount), ("", "_usd")):
        columns += [f"SUM({column}) FILTER (WHERE receipt_date >= {start} - INTERVAL '1 month') AS month_total{name}",
                    f"ROUND(SUM({column}) FILTER (WHERE receipt_date < {start} - INTERVAL '1 month') / 3.0, 2) AS "
                    f"usual_month{name}"]  # fmt: skip
    window = f"receipt_date >= {start} - INTERVAL '4 months' AND receipt_date < {start}"
    return f"SELECT currency, {', '.join(columns)} FROM {view}{t._where(condition, window)} GROUP BY currency"


BUILDERS = {name[2:]: value for name, value in list(globals().items()) if name.startswith("b_") and callable(value)}
WHAT = {"usualsofar": "this month so far against the usual amount for the same days of the last 3 complete months",
        "usualmonth": "last month against the usual complete month (the 3 months before it)",
        "months2": "{a}: this month and the one before, side by side", "months2n": "times {a}: this month and the one before",
        "years2": "{a}: this year and the one before", "weeks2": "{a}: this week and the one before",
        "eachshop": "each of {a}, its own total", "eachitem": "each of {a}, its own total",
        "eachvisits": "the visits to each of {a}", "lastvisit": "when {a} was last visited",
        "usualvisit": "the usual amount a visit at {a}", "lastitems": "the items of the latest receipt from {a}",
        "usualcat": "usual monthly spending on the category {a}", "visitsbymonth": "visits to {a}, month by month",
        "shopreceipts": "every receipt from {a}", "eachbought": "what was bought at each of {a}",
        "pricier": "the items whose price rose the most", "priciestall": "the priciest item of all (per unit)", "over": "the receipts over ${a}",
        "under": "the receipts under ${a}", "nover": "how many receipts over ${a}", "nunder": "how many receipts under ${a}",
        "itemsover": "the items that cost over ${a}", "nthshop": "shop number {a} by money spent",
        "nthreceipt": "receipt number {a} by size", "nthitem": "item number {a} by money spent",
        "twice": "receipts added twice", "totalweeks": "total of the last {a} weeks", "weekavg": "the average a week over the last {a} weeks", "catrise": "the categories by how much they rose against last month", "totalexcept": "the total without the category {a}", "nospenddays": "the days with no receipt", "nospendcats": "the categories spent on before but not in the period", "discountlast": "the tax, discount and rounding amount of the latest receipt from {a}", "discounttop": "the tax, discount and rounding amount of the biggest receipt from {a}","topreceiptshop": "the biggest receipt from {a}", "catreceiptlist": "the receipts with {a} on them", "ratelast": "the rate saved on the latest receipt", "rate": "the rates of the receipts", "lastn": "the last {a} receipts", "overlbp": "the receipts over {a} LBP",
        "underlbp": "the receipts under {a} LBP", "noverlbp": "how many receipts over {a} LBP", "itemsunder": "the items that cost under ${a}",
        "nthrest": "restaurant number {a} by visits", "nthpriciest": "item number {a} by price, priciest first",
        "nthcheapest": "item number {a} by price, cheapest first", "once": "the items bought only once", "totalusd": "the total in dollars only", "totallbp": "the total in lira only", "usualbought": "what is usually bought at {a}"}  # fmt: skip
r.BUILDERS.update(BUILDERS)
w.BUILDERS.update(BUILDERS)
r.WHAT.update(WHAT)

_requests_period_sql = r.period_sql


_SEASONS = {"winter": (12, 3), "spring": (3, 6), "autumn": (9, 12)}  # first month, the month after the last


def _latest(month: int, day: int, today: date) -> date:
    """The latest such day that has come (prompt.py places a month or day named without a year the same way)."""
    found = date(today.year, month, day)
    return found if found <= today else date(today.year - 1, month, day)


def named_dates(key: str, today: date) -> tuple[date, date] | None:
    """The first and last day of a period named in the last cards (2026-11-29): "date:03-12" (12/3, day first as in
    Lebanon), "range:11-01:11-15", "season:winter" (December to February; spring March to May; autumn September to
    November: the latest one that has started, as the mix does for the summer), "q:1" (a quarter of this year),
    "lastq" (the whole quarter before this one)."""
    kind, _, rest = key.partition(":")
    if kind == "date":
        month, day = map(int, rest.split("-"))
        found = _latest(month, day, today)
        return found, found
    if kind == "range":
        first, last = rest.split(":")
        end = _latest(*map(int, last.split("-")), today)
        start = date(end.year, *map(int, first.split("-")))
        return (start if start <= end else date(end.year - 1, start.month, start.day)), end
    if kind == "season":
        first, after = _SEASONS[rest]
        start = _latest(first, 1, today)
        return start, date(start.year + (after < first), after, 1) - timedelta(days=1)
    if kind == "q":
        first = 3 * (int(rest) - 1) + 1
        start = date(today.year, first, 1)
        return start, date(today.year + (first == 10), (first + 3 - 1) % 12 + 1, 1) - timedelta(days=1)
    if key == "lastq":
        this = date(today.year, 3 * ((today.month - 1) // 3) + 1, 1)
        end = this - timedelta(days=1)
        return date(end.year, 3 * ((end.month - 1) // 3) + 1, 1), end
    return None


def period_sql(key: str, today: date) -> str:
    """ft6_requests' periods and two named ones: "since:11" (mn awal teshreen el tene la hala2) and "month:12" (a named
    month with no year: the latest one that has come, as prompt.py places a month named without a year)."""
    if key == "td":  # today ("lyom"), the mix's own shape
        return "receipt_date = CURRENT_DATE"
    if key.startswith("ago:"):  # "abel 3 iyem": that one day, as "yesterday" is written
        return f"receipt_date = CURRENT_DATE - {int(key[4:])}"
    named = named_dates(key, today)
    if named:
        start, end = named
        if start == end:
            return f"receipt_date = '{start.isoformat()}'"
        return f"receipt_date >= '{start.isoformat()}' AND receipt_date < '{(end + timedelta(days=1)).isoformat()}'"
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
    # her decision (2026-11-29): "tnayneton" / "tnaineton" are taught although the test has "w tnayneton?" (a
    # one-word answer has no other wording); the write-up says so
    copied = w.test_copies([q for q in reviewed.values() if q and q not in HER_TEST_WORDS])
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
