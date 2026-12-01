"""Subscriptions entered by hand (D065, decided with Christina on 2026-12-01).

- A subscription repeats every week, month or year from its next payment date. A monthly one keeps the day of
  the month it was set on: the 31st falls on the last day of shorter months and comes back to the 31st after.
- Before a payment the user is reminded (on the day, 1 or 2 days before, or not at all), and on the day asked
  "Did it renew?". Yes saves the payment as a receipt, so totals, budgets and the assistant count it; no adds
  nothing. Either answer is given once per payment date.
- When a payment date passes, the next one becomes the next date; a payment left unanswered can still be answered.
"""

import calendar
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum

from app.domain.notifications.notification import (
    NewNotification,
    NotificationKind,
    format_money,
)
from app.domain.receipts.receipt import MAX_AMOUNT
from app.domain.shared.currency import Currency
from app.domain.shared.decimals import MONEY_PLACES, fits
from app.domain.subscriptions.errors import InvalidSubscription

MAX_NAME_LENGTH = 80
REMIND_DAYS = (0, 1, 2)  # on the day, 1 day before, 2 days before; None = no reminder
DEFAULT_REMIND_DAYS = 2
CATEGORY_NAME = "Subscriptions"  # the shared default category new subscriptions start in (exact spelling, D065)
WEEKS_PER_MONTH = Decimal(52) / Decimal(12)


class Repeats(StrEnum):
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    YEARLY = "yearly"


class Answer(StrEnum):
    PAID = "paid"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class SubscriptionValues:
    """What the user enters for a subscription."""

    name: str
    amount: Decimal
    currency: Currency
    repeats: Repeats
    next_payment: date
    category_id: int | None
    remind_days: int | None


@dataclass(frozen=True)
class Subscription:
    id: int
    name: str
    amount: Decimal
    currency: Currency
    repeats: Repeats
    next_payment: date
    anchor_day: int  # the day of the month a monthly or yearly subscription keeps
    category_id: int | None
    remind_days: int | None
    created_at: datetime


@dataclass(frozen=True)
class Payment:
    """One answered payment date (D072, the subscription's page): paid, with its receipt and what it cost, or
    skipped."""

    payment_date: date
    answer: Answer
    receipt_id: int | None
    amount: Decimal | None  # the receipt's total: the price may have changed since
    currency: Currency | None


MAX_PAYMENTS_SHOWN = 24  # two years of a monthly one on its page


def validated(values: SubscriptionValues) -> SubscriptionValues:
    """The values with the name tidied, or InvalidSubscription saying what is wrong."""
    name = " ".join(values.name.split())
    if not name:
        raise InvalidSubscription("Give the subscription a name")
    if len(name) > MAX_NAME_LENGTH:
        raise InvalidSubscription(f"The name can be at most {MAX_NAME_LENGTH} characters")
    try:
        currency = Currency(values.currency)
    except ValueError:
        raise InvalidSubscription("Currency must be USD or LBP") from None
    places = 0 if currency is Currency.LBP else MONEY_PLACES
    if not fits(values.amount, places):
        raise InvalidSubscription(
            "Pound amounts are whole numbers" if currency is Currency.LBP else "The amount can have at most 2 decimals"
        )
    if not 0 < values.amount <= MAX_AMOUNT:
        raise InvalidSubscription("The amount must be greater than zero")
    try:
        repeats = Repeats(values.repeats)
    except ValueError:
        raise InvalidSubscription("Repeats must be weekly, monthly or yearly") from None
    if values.remind_days is not None and values.remind_days not in REMIND_DAYS:
        raise InvalidSubscription("Remind me on the day, 1 day or 2 days before, or not at all")
    return replace(values, name=name, currency=currency, repeats=repeats)


def _on_day(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def upcoming_payment(subscription: Subscription, today: date) -> date:
    """The first payment date from today on. The stored next payment can be behind until the app brings it up to
    date; this works it out without changing anything (for reading, as the assistant does)."""
    payment = subscription.next_payment
    while payment < today:
        payment = following_payment(payment, subscription.repeats, subscription.anchor_day)
    return payment


def following_payment(payment: date, repeats: Repeats, anchor_day: int) -> date:
    """The payment after `payment`."""
    if repeats is Repeats.WEEKLY:
        return payment + timedelta(days=7)
    if repeats is Repeats.MONTHLY:
        year, month = (payment.year + 1, 1) if payment.month == 12 else (payment.year, payment.month + 1)
        return _on_day(year, month, anchor_day)
    return _on_day(payment.year + 1, payment.month, anchor_day)


def previous_payment(payment: date, repeats: Repeats, anchor_day: int) -> date:
    """The payment before `payment`."""
    if repeats is Repeats.WEEKLY:
        return payment - timedelta(days=7)
    if repeats is Repeats.MONTHLY:
        year, month = (payment.year - 1, 12) if payment.month == 1 else (payment.year, payment.month - 1)
        return _on_day(year, month, anchor_day)
    return _on_day(payment.year - 1, payment.month, anchor_day)


MAX_STEPS_BACK = 600  # ten years of weekly payments


def is_payment_date(subscription: Subscription, day: date) -> bool:
    """Whether `day` is the subscription's next payment or one of the payments before it."""
    payment = subscription.next_payment
    for _ in range(MAX_STEPS_BACK):
        if payment == day:
            return True
        if payment < day:
            return False
        payment = previous_payment(payment, subscription.repeats, subscription.anchor_day)
    return False


def monthly_share(amount: Decimal, repeats: Repeats) -> Decimal:
    """What it costs a month: a weekly one 52/12 times, a yearly one a twelfth."""
    if repeats is Repeats.WEEKLY:
        return amount * WEEKS_PER_MONTH
    if repeats is Repeats.YEARLY:
        return amount / 12
    return amount


def days_word(days: int) -> str:
    return "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"


def _long_date(day: date) -> str:
    return f"{day.strftime('%A')}, {day.day} {day.strftime('%B')}"


def _data(subscription: Subscription, payment: date) -> dict[str, object]:
    return {"subscription_id": subscription.id, "payment_date": payment.isoformat()}


def reminder(subscription: Subscription, payment: date, today: date) -> NewNotification | None:
    """"Your Netflix is due in 2 days", from the chosen number of days before the payment until the day before."""
    if subscription.remind_days is None or subscription.remind_days == 0:
        return None
    days = (payment - today).days
    if not 0 < days <= subscription.remind_days:
        return None
    return NewNotification(
        kind=NotificationKind.SUBSCRIPTION_DUE,
        title=f"Your {subscription.name} is due {days_word(days)}",
        body=f"{format_money(subscription.amount, subscription.currency)} on {_long_date(payment)}.",
        dedup_key=f"subscription_due:{subscription.id}:{payment.isoformat()}",
        data=_data(subscription, payment),
    )


def renewal_question(subscription: Subscription, payment: date, today: date) -> NewNotification | None:
    """"Did Netflix renew today?" on the payment day (D065): the app shows Yes, add it and Not this time on it."""
    if payment > today:
        return None
    return NewNotification(
        kind=NotificationKind.SUBSCRIPTION_RENEWAL,
        title=f"Did {subscription.name} renew{' today' if payment == today else ''}?",
        body=f"{format_money(subscription.amount, subscription.currency)} on {_long_date(payment)}.",
        dedup_key=f"subscription_renewal:{subscription.id}:{payment.isoformat()}",
        data=_data(subscription, payment) | {"amount": str(subscription.amount), "currency": subscription.currency.value},
    )
