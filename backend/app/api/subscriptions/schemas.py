"""HTTP shapes for subscriptions (D065). Amounts are Decimal, sent as JSON strings to stay exact."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.application.subscriptions.subscription_service import SubscriptionDetail
from app.domain.merchants.matching import merchant_for
from app.domain.shared.currency import Currency
from app.domain.subscriptions.subscription import (
    Answer,
    Payment,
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


class PaidSubscriptionIn(SubscriptionIn):
    """Something paid that repeats, added by hand (D072): `next_payment` is the day of this first payment."""

    description: str | None = Field(default=None, max_length=200)  # what it was; the receipt's line, else the name
    request_key: str | None = Field(default=None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$")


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
    merchant: str | None = None  # the catalogue merchant it is, for its logo (D078); None keeps the initials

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
            merchant=merchant_for(item.name),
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


class PaymentRecordOut(BaseModel):
    payment_date: date
    answer: str  # paid or skipped
    receipt_id: int | None
    amount: Decimal | None
    currency: str | None

    @classmethod
    def from_payment(cls, payment: Payment) -> "PaymentRecordOut":
        return cls(
            payment_date=payment.payment_date,
            answer=payment.answer.value,
            receipt_id=payment.receipt_id,
            amount=payment.amount,
            currency=payment.currency.value if payment.currency else None,
        )


class SubscriptionDetailOut(BaseModel):
    subscription: SubscriptionOut
    category_name: str | None
    payments: list[PaymentRecordOut]  # newest first
    lbp_per_usd: Decimal

    @classmethod
    def from_detail(cls, detail: "SubscriptionDetail") -> "SubscriptionDetailOut":
        return cls(
            subscription=SubscriptionOut.from_subscription(detail.subscription, detail.monthly_share),
            category_name=detail.category_name,
            payments=[PaymentRecordOut.from_payment(payment) for payment in detail.payments],
            lbp_per_usd=detail.lbp_per_usd,
        )


class PaidSubscriptionOut(BaseModel):
    subscription: SubscriptionOut
    receipt_id: int  # the first payment, saved as a receipt
