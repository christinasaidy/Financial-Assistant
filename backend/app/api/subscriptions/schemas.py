"""HTTP shapes for subscriptions (D065). Amounts are Decimal, sent as JSON strings to stay exact."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.domain.shared.currency import Currency
from app.domain.subscriptions.subscription import (
    Answer,
    Repeats,
    Subscription,
    SubscriptionValues,
)


class SubscriptionIn(BaseModel):
    name: str
    amount: Decimal
    currency: Literal["USD", "LBP"] = "USD"
    repeats: Literal["weekly", "monthly", "yearly"] = "monthly"
    next_payment: date
    category_id: int | None = None
    remind_days: Literal[0, 1, 2] | None = 2  # null: no reminder

    def to_values(self) -> SubscriptionValues:
        return SubscriptionValues(
            name=self.name,
            amount=self.amount,
            currency=Currency(self.currency),
            repeats=Repeats(self.repeats),
            next_payment=self.next_payment,
            category_id=self.category_id,
            remind_days=self.remind_days,
        )


class SubscriptionOut(BaseModel):
    id: int
    name: str
    amount: Decimal
    currency: str
    repeats: str
    next_payment: date
    category_id: int | None
    remind_days: int | None
    monthly_share: Decimal  # what it costs a month, in its own currency (a weekly one 52/12 times, a yearly one /12)
    created_at: datetime

    @classmethod
    def from_subscription(cls, item: Subscription, monthly_share: Decimal) -> "SubscriptionOut":
        return cls(
            id=item.id,
            name=item.name,
            amount=item.amount,
            currency=item.currency.value,
            repeats=item.repeats.value,
            next_payment=item.next_payment,
            category_id=item.category_id,
            remind_days=item.remind_days,
            monthly_share=monthly_share.quantize(Decimal("0.01")),
            created_at=item.created_at,
        )


class SubscriptionListOut(BaseModel):
    subscriptions: list[SubscriptionOut]  # by next payment
    category_id: int | None  # the Subscriptions category, which a new one starts in
    lbp_per_usd: Decimal  # today's rate, for "≈ $" and the monthly total


class PaymentIn(BaseModel):
    payment_date: date
    answer: Literal["paid", "skipped"]
    amount: Decimal | None = None  # a changed price; the subscription's amount when left out

    @property
    def answer_value(self) -> Answer:
        return Answer(self.answer)


class PaymentOut(BaseModel):
    receipt_id: int | None  # the receipt saved for a "paid" answer
