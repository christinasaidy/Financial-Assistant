"""The "is that a lot?" shape (her ruling, 2026-11-30; ft6_cards.b_usualsofar / b_usualmonth): a follow-up after a total
compares it with the user's usual. The SQL is checked here by the app's guard and checks (no database); the rows come from
the prepare step, which runs it on the seeded user."""

from datetime import date

import pytest
from app.domain.assistant.prompt import Exchange, UserNames
from app.infrastructure.sql.query_rules import SqlGlotQueryRules
from app.infrastructure.sql.sql_guard import SqlGlotGuard

from research.dataset import ft6_cards  # noqa: F401  (registers the builders)
from research.dataset import ft6_requests as r
from research.dataset import ft6_words as w

GUARD, RULES = SqlGlotGuard(), SqlGlotQueryRules()
FOLLOW_UP = "w hayda ktir?"


def _user():
    data = w.user_data(2)
    item = next(i for i in data.items if len(i.split()) == 1)
    shop = next(iter(sorted(data.shops)))
    return data, item, shop


def _names(data):
    return UserNames(items=list(data.items), vendors=list(data.shops), categories=["Groceries", "Dining", "Health"],
                     brands=[])  # fmt: skip


CASES = [("usualsofar", "", ""), ("usualsofar", "cat:Groceries", ""), ("usualsofar", "item", ""), ("usualsofar", "", "shop"),
         ("usualmonth", "", ""), ("usualmonth", "cat:Groceries", ""), ("usualmonth", "item", ""), ("usualmonth", "", "shop")]


@pytest.mark.parametrize("kind, arg, shop", CASES)
def test_the_shape_passes_the_guard_and_the_apps_checks_as_a_follow_up_that_keeps_the_earlier_period(kind, arg, shop):
    data, item, a_shop = _user()
    arg = item if arg == "item" else arg
    shop = a_shop if shop == "shop" else shop
    this_month = kind == "usualsofar"
    what = {"": "my spending", "cat:Groceries": "groceries"}.get(arg, arg)
    earlier = f"How much did I spend on {what}{' at ' + shop if shop else ''} {'this month' if this_month else 'last month'}?"
    builder = "cat" if arg.startswith("cat:") else "item" if arg else "total"
    earlier_sql = r.BUILDERS[builder](arg.removeprefix("cat:"), r.period_sql("tm" if this_month else "lm", data.today),
                                      shop, data)  # fmt: skip
    sql = r.BUILDERS[kind](arg, "", shop, data)
    prepared = RULES.prepare(GUARD.check(sql), _names(data), data.today)
    asked = "\n".join([earlier, FOLLOW_UP])
    RULES.check_dates(sql, asked, data.today)
    RULES.check_meaning(sql, FOLLOW_UP, [Exchange(earlier, earlier_sql)], _names(data), data.today)
    assert "CURRENT_DATE" not in prepared and "usual" in prepared


def test_this_month_so_far_adds_up_the_same_days_of_each_complete_month_and_divides_by_the_months_with_receipts():
    sql = r.BUILDERS["usualsofar"]("", "", "", w.user_data(2))
    assert "FILTER (WHERE receipt_date >= date_trunc('month', CURRENT_DATE)) AS this_month_so_far" in sql
    assert "EXTRACT(DAY FROM receipt_date) <= EXTRACT(DAY FROM CURRENT_DATE)" in sql
    assert "NULLIF((SELECT COUNT(DISTINCT date_trunc('month', receipt_date)) FROM receipts WHERE receipt_date >= " in sql
    assert "this_month_so_far_usd" in sql and "usual_so_far_usd" in sql and sql.endswith("GROUP BY currency")


def test_a_complete_month_is_set_against_the_three_months_before_it_over_3():
    sql = r.BUILDERS["usualmonth"]("", "", "", w.user_data(2))
    assert "AS month_total" in sql and "/ 3.0, 2) AS usual_month" in sql
    assert "receipt_date < date_trunc('month', CURRENT_DATE) - INTERVAL '1 month'" in sql
    assert "receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '4 months' AND" in sql


def test_the_two_shapes_are_not_described_in_the_prompt_because_no_new_prompt_rule_is_added():
    from app.domain.assistant.prompt import INSTRUCTIONS

    assert "so_far" not in INSTRUCTIONS and "usual_month" not in INSTRUCTIONS


def _reference(receipts, today: date) -> tuple[dict, dict]:
    """What the SQL means, from planned receipts (all spending, one currency): this month so far, and the usual for the
    same days of the last 3 complete months over the months that have any receipt."""
    first = today.replace(day=1)
    months = {(first.year * 12 + first.month - k) for k in (1, 2, 3)}
    seen = {(x.day.year * 12 + x.day.month) for x in receipts if (x.day.year * 12 + x.day.month) in months}
    so_far = sum(x.total for x in receipts if x.day >= first)
    same = sum(x.total for x in receipts if (x.day.year * 12 + x.day.month) in months and x.day.day <= today.day)
    return {"so_far": so_far}, {"usual": None if not seen else round(same / len(seen), 2)}


def test_the_reference_computation_of_the_usual_so_far():
    from decimal import Decimal
    from types import SimpleNamespace as N

    today = date(2026, 11, 10)
    receipts = [N(day=date(2026, 11, 3), total=Decimal(10)), N(day=date(2026, 10, 5), total=Decimal(30)),
                N(day=date(2026, 10, 20), total=Decimal(99)), N(day=date(2026, 9, 9), total=Decimal(20)),
                N(day=date(2026, 7, 2), total=Decimal(500))]  # fmt: skip
    this, usual = _reference(receipts, today)
    assert this == {"so_far": 10} and usual == {"usual": Decimal("25.00")}  # (30 + 0) and (20): 50 over 2 months
    assert _reference([], today)[1] == {"usual": None}
