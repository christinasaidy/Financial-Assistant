from datetime import date
from typing import Protocol

from app.domain.subscriptions.subscription import (
    Answer,
    Payment,
    Subscription,
    SubscriptionValues,
)


class SubscriptionRepository(Protocol):
    """The current user's subscriptions and their payment answers (row-level security scopes every call)."""

    def list_all(self) -> list[Subscription]:
        """By next payment, then name."""

    def get(self, subscription_id: int) -> Subscription | None: ...

    def add(self, values: SubscriptionValues, anchor_day: int) -> Subscription: ...

    def payments(self, subscription_id: int, limit: int) -> list[Payment]:
        """Its answered payment dates, newest first."""

    def paid_with(self, receipt_id: int) -> int | None:
        """The subscription whose payment is this receipt, if any."""

    def paid_receipt_ids(self) -> set[int]:
        """Every receipt saved as a subscription's payment (the forecast adds those on their own dates instead)."""

    def update(self, subscription_id: int, values: SubscriptionValues, anchor_day: int) -> Subscription | None:
        """None when there is no such subscription for this user."""

    def set_next_payment(self, subscription_id: int, next_payment: date) -> None: ...

    def delete(self, subscription_id: int) -> bool: ...

    def add_payment(self, subscription_id: int, payment_date: date, answer: Answer, receipt_id: int | None) -> bool:
        """Record the answer for one payment date. False when that date was already answered."""

    def answered(self, subscription_id: int, payment_date: date) -> Answer | None: ...
