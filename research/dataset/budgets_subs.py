"""Budgets and subscriptions in the training data (her calls of 2026-12-05: "add budgets", "query subscriptions due
soon"; migration 0024 gives the assistant two more views).

- Every synthetic user gets budgets and subscriptions when seeded (`plan`), from their own receipts and with their
  own random stream, so not one receipt (and so not one existing training line) changes:
  - a budget for Groceries, Dining, Shopping, Transport and Household (the categories the old lines ask about), set
    four months before the user's today, its limit drawn around their real monthly spending so some months are over
    and some under; a fifth of them in LBP; for some, a new amount from last month (a budget carries on until changed);
  - a monthly subscription for each subscription service or gym they have receipts from, at the amount they last paid,
    due on its next date after their today.
- The old training lines that refused a budget question (UNSUPPORTED, 148 of them) are sorted (`budget_gold`): setting
  or changing a budget, advice, someone else's or next month's budget stay refused; the rest read the budgets view.
"""

import random
import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

THIS_MONTH = "date_trunc('month', CURRENT_DATE)"
BUDGET_CATEGORIES = ("Groceries", "Dining", "Shopping", "Transport", "Household")
SUBSCRIPTION_SHOPS = ("Netflix", "Shahid", "Anghami", "Spotify", "Fitness Lab")
RATE = Decimal(89500)
WRITTEN = date(2026, 12, 1)  # the month this was written


# --- the queries ---


def budget_sql(category: str | None = None, month: str = THIS_MONTH, used_up: bool = False) -> str:
    where = [f"month = {month}"] + ([f"category = '{category}'"] if category else []) + (["remaining <= 0"] if used_up else [])
    columns = "currency, monthly_limit, spent, remaining" if category else "category, currency, monthly_limit, spent, remaining"
    return f"SELECT {columns} FROM budgets WHERE {' AND '.join(where)}" + ("" if category else " ORDER BY category")


def budget_history_sql(category: str) -> str:
    return (f"SELECT month, currency, monthly_limit, spent, remaining FROM budgets WHERE category = '{category}' "
            "AND month <= date_trunc('month', CURRENT_DATE) ORDER BY month")  # fmt: skip


SUBSCRIPTIONS_SQL = "SELECT name, amount, currency, repeats, next_payment FROM subscriptions ORDER BY next_payment"


def subscriptions_due_sql(within_days: int | None = None) -> str:
    """Due from today: in the next N days, or (None) by the end of this month."""
    end = (f"next_payment <= CURRENT_DATE + {within_days}" if within_days is not None
           else "next_payment < date_trunc('month', CURRENT_DATE) + INTERVAL '1 month'")  # fmt: skip
    return ("SELECT name, amount, currency, next_payment FROM subscriptions WHERE next_payment >= CURRENT_DATE AND "
            f"{end} ORDER BY next_payment")  # fmt: skip


SUBSCRIPTIONS_MONTHLY_SQL = ("SELECT currency, SUM(amount) AS monthly_total, COUNT(*) AS subscriptions FROM subscriptions "
                             "WHERE repeats = 'monthly' GROUP BY currency")  # fmt: skip


# --- each synthetic user's budgets and subscriptions ---


@dataclass(frozen=True)
class PlannedBudget:
    category: str
    month: date  # the first day of the month it applies from
    currency: str
    limit: Decimal


@dataclass(frozen=True)
class PlannedSubscription:
    name: str
    amount: Decimal
    currency: str
    next_payment: date
    category: str


def _month_start(day: date, back: int = 0) -> date:
    month = day.replace(day=1)
    for _ in range(back):
        month = (month - timedelta(days=1)).replace(day=1)
    return month


def _next_month(day: date) -> date:
    following = (day.replace(day=28) + timedelta(days=4)).replace(day=1)
    last = (following.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    return following.replace(day=min(day.day, last.day))


def budget_categories(number: int) -> tuple[str, ...]:
    """The categories the user has a budget on: BUDGET_CATEGORIES, or their own (users.BUDGET_USERS)."""
    from research.dataset.users import BUDGET_USERS  # noqa: PLC0415

    return BUDGET_USERS[number][1] if number in BUDGET_USERS else BUDGET_CATEGORIES


def plan(user) -> tuple[list[PlannedBudget], list[PlannedSubscription]]:
    """`user`: a users.SyntheticUser. The same user always gets the same plan."""
    rng = random.Random(f"fyp-dataset/budgets/{user.number}")
    start = _month_start(user.today, 4)
    complete = [_month_start(user.today, back) for back in (1, 2, 3)]
    budgets = []
    for category in budget_categories(user.number):
        spent = sum((r.total * (1 if r.currency == "USD" else 1 / RATE) for r in user.receipts
                     if r.category == category and _month_start(r.day) in complete), Decimal(0)) / 3  # fmt: skip
        base = max(spent, Decimal(20)) * Decimal(str(rng.uniform(0.6, 1.4)))
        lbp = rng.random() < 0.2
        def rounded(amount: Decimal) -> Decimal:
            step = Decimal(100000) if lbp else Decimal(10)
            value = (amount * (RATE if lbp else 1) / step).quantize(Decimal(1), ROUND_HALF_UP) * step
            return max(value, step)
        budgets.append(PlannedBudget(category, start, "LBP" if lbp else "USD", rounded(base)))
        if rng.random() < 0.3:  # changed last month: the new amount carries on from there
            budgets.append(PlannedBudget(category, _month_start(user.today, 1), "LBP" if lbp else "USD",
                                         rounded(base * Decimal(rng.choice(("0.8", "1.25"))))))  # fmt: skip
    # The view counts a budget's months up to the real month (or the latest one set): a user whose today is later
    # than the month this was written gets the same amounts set again in their own month, so their months exist.
    if _month_start(user.today) > WRITTEN:
        latest = {b.category: b for b in budgets}
        budgets += [PlannedBudget(b.category, _month_start(user.today), b.currency, b.limit) for b in latest.values()]
    subscriptions = []
    for shop in SUBSCRIPTION_SHOPS:
        paid = [r for r in user.receipts if r.shop == shop]
        if not paid:
            continue
        last = max(paid, key=lambda r: r.day)
        due = last.day
        while due <= user.today:
            due = _next_month(due)
        subscriptions.append(PlannedSubscription(shop, last.total, last.currency, due, last.category))
    return budgets, subscriptions


# --- the old lines that refused a budget question ---

_KEEP = re.compile(
    r"\b(set (a|me|my)|can (you|u) set|fik set|put a|7ot|7ott|7otele|hotele|t3melle|ta3melle|t7otle|zid|tse3edne|"
    r"ra2yak|btonsa7ne|kif ba3mel|how can i budget|laptop|lezem khali|refi2te|3amo|el shahr el jay|jeye|just scanned)\b",
    re.I)  # fmt: skip
_CATEGORY = ((re.compile(r"akel barr?a|eating out|mata3em|mat3am|dining", re.I), "Dining"),
             (re.compile(r"shopping", re.I), "Shopping"), (re.compile(r"grocer", re.I), "Groceries"),
             (re.compile(r"benzine|fuel", re.I), "Transport"), (re.compile(r"\bbe[iy]t\b", re.I), "Household"),
             (re.compile(r"\bfood\b|\bakel\b", re.I), "akel"), (re.compile(r"\brent\b|\bajar\b", re.I), "rent"))  # fmt: skip
_GROWING = re.compile(r"3am ykber|growing|going up", re.I)
_MONTHS = {"january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8,
           "september": 9, "october": 10, "november": 11, "december": 12}  # fmt: skip
_AKEL = {"man": ("CLARIFY: azdak akel barra aw ghrad el supermarket?", "CLARIFY: azdak akel bara aw ghrad el supermarket?"),
         "woman": ("CLARIFY: azdik akel bara aw ghrad el supermarket?", "CLARIFY: azdik akel barra aw ghrad el supermarket?"),
         "not given": ("CLARIFY: akel barra aw ghrad el supermarket?", "CLARIFY: akel bara aw ghrad el supermarket?")}  # fmt: skip
# A rent budget when the user has no rent category: her approved man's form (review of 2026-12-05); the woman's and
# the no-gender forms are mine, for her review.
_NO_RENT = {"man": "CLARIFY: ma 3endak budget lal ajar.", "woman": "CLARIFY: ma 3endik budget lal ajar.",
            "not given": "CLARIFY: ma fi budget lal ajar.", "english": "CLARIFY: You don't have a rent budget."}


def budget_gold(question: str, today: date, gender: str, english: bool) -> str | None:
    """The gold an old refused budget question gets now, or None when it stays UNSUPPORTED."""
    if not re.search(r"budget|mizaniye|limit", question, re.I) or _KEEP.search(question):
        return None
    category = next((name for pattern, name in _CATEGORY if pattern.search(question)), None)
    if category == "akel":
        forms = _AKEL.get(gender, _AKEL["not given"])
        return forms[sum(map(ord, question)) % 2]
    if category == "rent":
        return _NO_RENT["english" if english else gender if gender in _NO_RENT else "not given"]
    if category and _GROWING.search(question):
        return budget_history_sql(category)
    named = next((number for name, number in _MONTHS.items() if re.search(rf"\b{name}\b", question, re.I)), None)
    month = THIS_MONTH
    if named is not None:
        year = today.year if named <= today.month else today.year - 1
        month = f"'{date(year, named, 1).isoformat()}'"
    return budget_sql(category, month)
