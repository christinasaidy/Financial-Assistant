"""Where this month's spending should end (D088, the forecast on Home).

- Spent is every confirmed receipt dated in the month, as Home's total counts it.
- The usual day is everyday spending a day over the three months before this one: what the user spent in them,
  divided by their days. A newer user has fewer months, counted from the day of their first receipt. Payments of the
  user's subscriptions are left out of it, because they are added on their own dates instead.
- The month should end at: spent + the usual day for every day left after today + the subscription payments still
  due this month (from today on, not answered yet; a "Yes" is already a receipt in spent).
- In the user's first month there is no usual day yet, so there is no forecast.
- Every receipt is converted at its own saved rate (today's when it has none), as Home's total is; a subscription
  payment still due is converted at today's rate.

Why the usual day and not this month's own pace (backtest of 2026-12-06 over 6 users, 64 complete months, each
forecast on day 7, 14 and 21 and compared with what the month came to; the rule was fixed before it ran: a way
replaces this month's own pace only if its median error is lower on all three days):

    median error            day 7   day 14   day 21
    this month's pace        56.0%   21.6%    17.2%
    big purchases left out   52.8%   29.0%    11.3%   (over 3x the usual receipt, counted in spent only)
    the usual day            18.7%   18.0%    11.6%

With one or two earlier months the usual day still beat this month's pace on all three days (25.9/21.6/16.4% against
47.0/26.0/18.6%, and 17.7/20.9/13.0% against 50.0/23.3/17.9%). A big one-off purchase needs no rule of its own: it is
in spent, and the usual day comes from earlier months.
"""

import calendar
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.domain.receipts.receipt import Receipt
from app.domain.shared.currency import Currency
from app.domain.shared.exchange_rate import convert
from app.domain.spending.summary import CENT, convert_receipt
from app.domain.subscriptions.subscription import (
    Subscription,
    following_payment,
    upcoming_payment,
)

HISTORY_MONTHS = 3


@dataclass(frozen=True)
class DueRow:
    """A subscription payment still due this month, in the forecast's currency (today's rate), rounded to cents."""

    name: str
    payment_date: date
    amount: Decimal


@dataclass(frozen=True)
class Forecast:
    month: date  # the first day of the month forecast
    currency: Currency
    spent: Decimal  # so far, rounded to cents
    usual_day: Decimal  # everyday spending a day, rounded to cents
    days_left: int  # the days after today
    subscriptions_due: Decimal  # the rows in `due` added up
    due: tuple[DueRow, ...]  # by date, then name
    month_end: Decimal  # spent + usual_day * days_left + subscriptions_due, from the rounded figures, so they add up
    history_from: date  # the first day the usual day counts
    history_months: int  # 1 to 3: the earlier months it comes from


@dataclass(frozen=True)
class DuePayment:
    """A subscription payment still due this month, in the subscription's own currency."""

    name: str
    payment_date: date
    amount: Decimal
    currency: Currency


def payment_dates_left(subscription: Subscription, today: date) -> list[date]:
    """The subscription's payment dates from today to the end of the month (a weekly one can have several). A payment
    before today that was never answered is left out: it waits as a question, and a "Yes" puts it in spent."""
    dates: list[date] = []
    payment = upcoming_payment(subscription, today)
    while payment.year == today.year and payment.month == today.month:
        dates.append(payment)
        payment = following_payment(payment, subscription.repeats, subscription.anchor_day)
    return dates


def history_window(today: date, first_receipt: date | None) -> tuple[date, date] | None:
    """The days the usual day is counted over: the three months before this one, starting no earlier than the user's
    first receipt. None in the user's first month (or with no receipt at all)."""
    start_of_month = today.replace(day=1)
    if first_receipt is None or first_receipt >= start_of_month:
        return None
    year, month = start_of_month.year, start_of_month.month - HISTORY_MONTHS
    if month < 1:
        year, month = year - 1, month + 12
    return max(date(year, month, 1), first_receipt), start_of_month


def months_between(start: date, end: date) -> int:
    """The calendar months that `start` up to `end` (exclusive, a first of the month) touch."""
    return (end.year - start.year) * 12 + end.month - start.month


def _in(currency: Currency, receipts: Iterable[Receipt], fallback_lbp_per_usd: Decimal) -> Decimal:
    total = Decimal(0)
    for receipt in receipts:
        if receipt.total is None or receipt.currency is None:
            continue
        total += convert_receipt(receipt, currency, fallback_lbp_per_usd).total or Decimal(0)
    return total


def forecast(
    today: date,
    this_month: Sequence[Receipt],
    history: Sequence[Receipt],
    window: tuple[date, date],
    subscription_receipt_ids: set[int],
    due: Sequence[DuePayment],
    currency: Currency,
    lbp_per_usd: Decimal,
) -> Forecast:
    """The forecast for today's month. `this_month` and `history` are the confirmed receipts dated in the month and in
    `window`; `lbp_per_usd` is today's rate."""
    start, end = window
    days_in_month = calendar.monthrange(today.year, today.month)[1]
    everyday = [receipt for receipt in history if receipt.id not in subscription_receipt_ids]
    usual_day = (_in(currency, everyday, lbp_per_usd) / (end - start).days).quantize(CENT, ROUND_HALF_UP)
    spent = _in(currency, this_month, lbp_per_usd).quantize(CENT, ROUND_HALF_UP)
    rows = tuple(
        DueRow(payment.name, payment.payment_date,
               convert(payment.amount, payment.currency, currency, lbp_per_usd).quantize(CENT, ROUND_HALF_UP))
        for payment in sorted(due, key=lambda payment: (payment.payment_date, payment.name.casefold()))
    )  # fmt: skip
    subscriptions_due = sum((row.amount for row in rows), Decimal(0)).quantize(CENT)
    days_left = days_in_month - today.day
    return Forecast(
        month=today.replace(day=1),
        currency=currency,
        spent=spent,
        usual_day=usual_day,
        days_left=days_left,
        subscriptions_due=subscriptions_due,
        due=rows,
        month_end=spent + usual_day * days_left + subscriptions_due,
        history_from=start,
        history_months=months_between(start, end),
    )
