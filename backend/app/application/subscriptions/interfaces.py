from datetime import date
from typing import Protocol

from app.domain.subscriptions.subscription import (
    Answer,
    Subscription,
    SubscriptionValues,
)


class SubscriptionRepository(Protocol):
    """The current user's subscriptions and their payment answers (row-level security scopes every call)."""

    def list_all(self) -> list[Subscription]:
        """By next payment, then name."""

    def get(self, subscription_id: int) -> Subscription | None: ...

    def add(self, values: SubscriptionValues, anchor_day: int) -> Subscription: ...

    def update(self, subscription_id: int, values: SubscriptionValues, anchor_day: int) -> Subscription | None:
        """None when there is no such subscription for this user."""

    def set_next_payment(self, subscription_id: int, next_payment: date) -> None: ...

    def delete(self, subscription_id: int) -> bool: ...

    def add_payment(self, subscription_id: int, payment_date: date, answer: Answer, receipt_id: int | None) -> bool:
        """Record the answer for one payment date. False when that date was already answered."""

    def answered(self, subscription_id: int, payment_date: date) -> Answer | None: ...
