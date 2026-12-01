"""The subscription rules of D065: next dates, monthly shares, validation, and the reminder and question wording."""

from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

import pytest

from app.domain.notifications.notification import NotificationKind
from app.domain.shared.currency import Currency
from app.domain.subscriptions.errors import InvalidSubscription
from app.domain.subscriptions.subscription import (
    CATEGORY_NAME,
    Repeats,
    Subscription,
    SubscriptionValues,
    following_payment,
    is_payment_date,
    monthly_share,
    previous_payment,
    reminder,
    renewal_question,
    upcoming_payment,
    validated,
)

MONDAY = date(2026, 11, 30)


def netflix(**changes) -> Subscription:
    item = Subscription(1, "Netflix", Decimal("9.99"), Currency.USD, Repeats.MONTHLY, date(2026, 12, 2), 2, None, 2,
                        datetime(2026, 11, 1))  # fmt: skip
    return replace(item, **changes)


def values(**changes) -> SubscriptionValues:
    item = SubscriptionValues("Netflix", Decimal("9.99"), Currency.USD, Repeats.MONTHLY, date(2026, 12, 2), None, 2)
    return replace(item, **changes)


def test_the_category_is_named_exactly_subscriptions():
    assert CATEGORY_NAME == "Subscriptions"


@pytest.mark.parametrize(
    ("payment", "repeats", "anchor", "following"),
    [
        (date(2026, 12, 2), Repeats.MONTHLY, 2, date(2027, 1, 2)),
        (date(2026, 12, 28), Repeats.WEEKLY, 28, date(2027, 1, 4)),
        (date(2026, 12, 2), Repeats.YEARLY, 2, date(2027, 12, 2)),
        # The 31st falls on the last day of a shorter month and comes back to the 31st after it.
        (date(2027, 1, 31), Repeats.MONTHLY, 31, date(2027, 2, 28)),
        (date(2027, 2, 28), Repeats.MONTHLY, 31, date(2027, 3, 31)),
        (date(2027, 3, 31), Repeats.MONTHLY, 31, date(2027, 4, 30)),
        # A yearly one on 29 February is paid on the 28th in other years, and on the 29th again in a leap year.
        (date(2028, 2, 29), Repeats.YEARLY, 29, date(2029, 2, 28)),
        (date(2031, 2, 28), Repeats.YEARLY, 29, date(2032, 2, 29)),
    ],
)
def test_the_next_payment_date(payment, repeats, anchor, following):
    assert following_payment(payment, repeats, anchor) == following
    assert previous_payment(following, repeats, anchor) == payment


def test_a_payment_date_is_the_next_one_or_one_before_it():
    item = netflix(next_payment=date(2027, 3, 31), anchor_day=31)
    assert is_payment_date(item, date(2027, 3, 31))
    assert is_payment_date(item, date(2027, 2, 28))
    assert is_payment_date(item, date(2027, 1, 31))
    assert not is_payment_date(item, date(2027, 2, 27))
    assert not is_payment_date(item, date(2027, 4, 30))  # after the next one: not come yet


def test_what_it_costs_a_month():
    assert monthly_share(Decimal("9.99"), Repeats.MONTHLY) == Decimal("9.99")
    assert monthly_share(Decimal(12), Repeats.YEARLY) == Decimal(1)
    assert monthly_share(Decimal(3), Repeats.WEEKLY).quantize(Decimal("0.01")) == Decimal("13.00")


def test_values_are_tidied_and_checked():
    assert validated(values(name="  Anghami   Plus ")).name == "Anghami Plus"
    assert validated(values(currency=Currency.LBP, amount=Decimal(800000))).amount == Decimal(800000)
    for wrong, message in [
        (values(name="   "), "Give the subscription a name"),
        (values(name="x" * 81), "at most 80"),
        (values(amount=Decimal(0)), "greater than zero"),
        (values(amount=Decimal("9.999")), "at most 2 decimals"),
        (values(currency=Currency.LBP, amount=Decimal("800000.5")), "whole numbers"),
        (values(remind_days=3), "Remind me"),
    ]:
        with pytest.raises(InvalidSubscription, match=message):
            validated(wrong)


def test_the_reminder_comes_from_the_chosen_days_before_until_the_day_before():
    due = reminder(netflix(), date(2026, 12, 2), MONDAY)
    assert due is not None
    assert due.kind is NotificationKind.SUBSCRIPTION_DUE
    assert (due.title, due.body) == ("Your Netflix is due in 2 days", "$9.99 on Wednesday, 2 December.")
    assert due.dedup_key == "subscription_due:1:2026-12-02"
    assert due.data == {"subscription_id": 1, "payment_date": "2026-12-02"}
    tomorrow = reminder(netflix(), date(2026, 12, 2), date(2026, 12, 1))
    assert tomorrow is not None and tomorrow.title == "Your Netflix is due tomorrow"
    assert reminder(netflix(), date(2026, 12, 2), date(2026, 11, 29)) is None  # 3 days before: too early
    assert reminder(netflix(), date(2026, 12, 2), date(2026, 12, 2)) is None  # the day itself asks instead
    assert reminder(netflix(remind_days=None), date(2026, 12, 2), MONDAY) is None
    assert reminder(netflix(remind_days=0), date(2026, 12, 2), MONDAY) is None
    pounds = reminder(netflix(name="Generator (ishtirak)", amount=Decimal(800000), currency=Currency.LBP,
                              next_payment=date(2026, 12, 1)), date(2026, 12, 1), MONDAY)  # fmt: skip
    assert pounds is not None and pounds.body == "800,000 LBP on Tuesday, 1 December."


def test_the_question_on_the_day_and_after_it():
    today = renewal_question(netflix(), date(2026, 12, 2), date(2026, 12, 2))
    assert today is not None
    assert today.kind is NotificationKind.SUBSCRIPTION_RENEWAL
    assert today.title == "Did Netflix renew today?"
    assert today.data == {"subscription_id": 1, "payment_date": "2026-12-02", "amount": "9.99", "currency": "USD"}
    later = renewal_question(netflix(), date(2026, 12, 2), date(2026, 12, 9))
    assert later is not None and later.title == "Did Netflix renew?"
    assert renewal_question(netflix(), date(2026, 12, 2), MONDAY) is None  # not come yet


@pytest.mark.parametrize(
    ("stored", "anchor", "today", "upcoming"),
    [
        (date(2026, 12, 2), 2, MONDAY, date(2026, 12, 2)),  # still ahead: as stored
        (date(2026, 11, 30), 30, MONDAY, date(2026, 11, 30)),  # today counts as upcoming
        (date(2026, 11, 2), 2, MONDAY, date(2026, 12, 2)),  # passed: the next one
        (date(2026, 8, 2), 2, MONDAY, date(2026, 12, 2)),  # several passed
        (date(2027, 1, 31), 31, date(2027, 2, 3), date(2027, 2, 28)),  # the 31st in February
    ],
)
def test_the_upcoming_payment_is_the_first_from_today_on(stored, anchor, today, upcoming):
    item = netflix(next_payment=stored, anchor_day=anchor)
    assert upcoming_payment(item, today) == upcoming
    assert item.next_payment == stored  # nothing is changed
