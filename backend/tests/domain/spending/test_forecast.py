"""The forecast (D088): spent so far + the usual day for every day left + the subscription payments still due.

Which receipts and payments go in (confirmed only, the user's own, answered or not) is the service's and the
database's job, tested in tests/integration/test_spending_flow.py; these tests start from what goes in.
"""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

from app.domain.spending.forecast import (
    DuePayment,
    DueRow,
    forecast,
    history_window,
    payment_dates_left,
)
from app.domain.subscriptions.subscription import Repeats, Subscription
from tests.domain.spending.test_summary import LBP, USD, receipt

RATE = Decimal(89500)
TODAY = date(2026, 12, 14)  # December has 31 days: 17 are left after today
WINDOW = (date(2026, 9, 1), date(2026, 12, 1))  # September to November: 91 days


def on(id_: int, day: date, currency, total, rate=None):
    return replace(receipt(currency, total, rate=rate), id=id_, receipt_date=day)


def subscription(repeats: Repeats, next_payment: date) -> Subscription:
    return Subscription(1, "Netflix", Decimal("9.99"), USD, repeats, next_payment, next_payment.day, None, 2,
                        datetime(2026, 9, 1, tzinfo=UTC))  # fmt: skip


def test_the_usual_day_counts_the_three_months_before_this_one():
    assert history_window(TODAY, date(2025, 1, 5)) == WINDOW


def test_a_newer_user_s_usual_day_starts_on_their_first_receipt():
    assert history_window(TODAY, date(2026, 11, 20)) == (date(2026, 11, 20), date(2026, 12, 1))


def test_in_january_the_three_months_are_last_year_s():
    assert history_window(date(2027, 1, 10), date(2026, 1, 1)) == (date(2026, 10, 1), date(2027, 1, 1))


def test_there_is_no_forecast_in_the_first_month_or_without_receipts():
    assert history_window(TODAY, date(2026, 12, 1)) is None
    assert history_window(TODAY, None) is None


def test_month_end_is_spent_plus_the_usual_day_for_each_day_left_plus_subscriptions_due():
    history = [
        on(1, date(2026, 9, 3), USD, "400.00"),
        on(2, date(2026, 10, 9), LBP, "26850000", rate=RATE),  # $300 at its own rate
        on(3, date(2026, 11, 2), USD, "210.00"),
        on(4, date(2026, 11, 2), USD, "9.99"),  # Netflix's November payment: added on its own date instead
    ]
    this_month = [on(5, date(2026, 12, 3), USD, "150.00"), on(6, date(2026, 12, 10), LBP, "2685000", rate=RATE)]
    due = [DuePayment("Generator", date(2026, 12, 28), Decimal(450000), LBP),
           DuePayment("Netflix", date(2026, 12, 20), Decimal("9.99"), USD)]  # fmt: skip

    result = forecast(TODAY, this_month, history, WINDOW, {4}, due, USD, RATE)

    assert result.spent == Decimal("180.00")
    assert result.usual_day == Decimal("10.00")  # $910 over 91 days
    assert result.days_left == 17
    assert result.subscriptions_due == Decimal("15.02")  # 9.99 + 450,000 LBP at today's rate (5.03)
    assert result.due == (DueRow("Netflix", date(2026, 12, 20), Decimal("9.99")),
                          DueRow("Generator", date(2026, 12, 28), Decimal("5.03")))  # by date; fmt: skip
    assert result.month_end == Decimal("365.02")
    assert (result.month, result.history_from, result.history_months) == (date(2026, 12, 1), date(2026, 9, 1), 3)


def test_a_big_purchase_this_month_counts_once_and_does_not_raise_the_days_left():
    history = [on(1, date(2026, 10, 1), USD, "910.00")]
    usual = forecast(TODAY, [on(2, TODAY, USD, "50.00")], history, WINDOW, set(), [], USD, RATE)
    with_a_sofa = forecast(TODAY, [on(2, TODAY, USD, "50.00"), on(3, TODAY, USD, "800.00")], history, WINDOW, set(), [],
                           USD, RATE)  # fmt: skip
    assert with_a_sofa.month_end - usual.month_end == Decimal("800.00")
    assert with_a_sofa.usual_day == usual.usual_day


def test_the_shown_figures_add_up_exactly():
    history = [on(1, date(2026, 10, 1), USD, "1000.00")]  # 10.989... a day
    result = forecast(TODAY, [on(2, TODAY, USD, "33.33")], history, WINDOW, set(), [], USD, RATE)
    assert result.usual_day == Decimal("10.99")
    assert result.month_end == result.spent + result.usual_day * result.days_left + result.subscriptions_due


def test_a_newer_user_s_usual_day_divides_by_the_days_since_their_first_receipt():
    window = (date(2026, 11, 20), date(2026, 12, 1))  # 11 days
    result = forecast(TODAY, [], [on(1, date(2026, 11, 20), USD, "110.00")], window, set(), [], USD, RATE)
    assert (result.usual_day, result.history_months, result.month_end) == (Decimal("10.00"), 1, Decimal("170.00"))


def test_in_pounds_every_receipt_keeps_its_own_rate():
    history = [on(1, date(2026, 10, 1), USD, "91.00")]  # $1 a day
    result = forecast(TODAY, [on(2, TODAY, LBP, "100000", rate=Decimal(100000))], history, WINDOW, set(), [], LBP, RATE)
    assert (result.spent, result.usual_day) == (Decimal("100000.00"), Decimal("89500.00"))


def test_payment_dates_left_this_month():
    assert payment_dates_left(subscription(Repeats.WEEKLY, TODAY), TODAY) == [
        date(2026, 12, 14), date(2026, 12, 21), date(2026, 12, 28)]  # fmt: skip
    assert payment_dates_left(subscription(Repeats.MONTHLY, date(2026, 12, 20)), TODAY) == [date(2026, 12, 20)]
    # Paid on the 2nd: the next is in January. A date still stored behind today moves on first.
    assert payment_dates_left(subscription(Repeats.MONTHLY, date(2026, 12, 2)), TODAY) == []
    assert payment_dates_left(subscription(Repeats.YEARLY, date(2027, 3, 1)), TODAY) == []
