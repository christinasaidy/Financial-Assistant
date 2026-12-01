from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

from app.application.receipts.dtos import ConfirmReceiptRequest
from app.application.receipts.receipt_service import KNOWN_NAMES_LIMIT, ReceiptService
from app.application.shared.unit_of_work import UnitOfWork, UnitOfWorkFactory
from app.domain.receipts.normalization import (
    MAX_NAME_WORDS,
    match_known_name,
    normalize_product_name,
)
from app.domain.receipts.receipt import ReceiptLine
from app.domain.subscriptions.errors import (
    InvalidSubscription,
    PaymentAlreadyAnswered,
    SubscriptionNotFound,
)
from app.domain.subscriptions.subscription import (
    CATEGORY_NAME,
    MAX_PAYMENTS_SHOWN,
    Answer,
    Payment,
    Subscription,
    SubscriptionValues,
    following_payment,
    is_payment_date,
    monthly_share,
    reminder,
    renewal_question,
    upcoming_payment,
    validated,
)

# A payment left unanswered still gets its question, but no more than this many per subscription at once (a weekly
# one not opened for months would otherwise fill the list).
MAX_MISSED_QUESTIONS = 4


@dataclass(frozen=True)
class SubscriptionList:
    subscriptions: list[Subscription]  # by next payment
    monthly_shares: dict[int, Decimal]  # what each costs a month, in its own currency
    category_id: int | None  # the shared Subscriptions category, which a new one starts in
    lbp_per_usd: Decimal  # today's rate, for "≈ $" and the monthly total


@dataclass(frozen=True)
class SubscriptionOverview:
    """The subscriptions as of today, read without changing anything (for the assistant)."""

    subscriptions: list[Subscription]  # next_payment is the first payment from today on; by next payment
    monthly_shares: dict[int, Decimal]  # what each costs a month, in its own currency
    category_names: dict[int, str]
    lbp_per_usd: Decimal  # today's rate, as the Subscriptions page converts with


@dataclass(frozen=True)
class SubscriptionDetail:
    """One subscription with what its page shows (D072)."""

    subscription: Subscription
    monthly_share: Decimal
    category_name: str | None
    payments: list[Payment]  # newest first, at most MAX_PAYMENTS_SHOWN
    lbp_per_usd: Decimal


class SubscriptionService:
    """Subscriptions entered by hand (D065): add, change and remove them, keep their next payment date current, send
    the reminder and the day's question as in-app notifications, and save a "Yes" as a receipt.

    Nothing runs on a timer: `list` and `check_due` bring every subscription up to date whenever the app asks, and
    each notification has a key so it is sent once however often that happens."""

    def __init__(
        self,
        uow: UnitOfWorkFactory,
        receipts: ReceiptService,
        default_lbp_per_usd: Decimal,
        today: Callable[[], date] = date.today,
    ) -> None:
        self._uow = uow
        self._receipts = receipts
        self._default_lbp_per_usd = default_lbp_per_usd
        self._today = today

    def list(self, user_id: int) -> SubscriptionList:
        with self._uow(user_id) as work:
            self._bring_up_to_date(work)
            subscriptions = work.subscriptions.list_all()
            category = _subscriptions_category(work)
        return SubscriptionList(
            subscriptions=subscriptions,
            monthly_shares={item.id: monthly_share(item.amount, item.repeats) for item in subscriptions},
            category_id=category,
            lbp_per_usd=self._default_lbp_per_usd,
        )

    def overview(self, user_id: int, today: date | None = None) -> SubscriptionOverview:
        """The subscriptions with their next payment from `today` (the service's today by default) on. Unlike `list`
        it saves nothing and sends no notification: reading them (the assistant does) must not change them."""
        today = today or self._today()
        with self._uow(user_id) as work:
            stored = work.subscriptions.list_all()
            categories = {item.id: item.name for item in work.categories.list_all()}
        current = sorted((replace(item, next_payment=upcoming_payment(item, today)) for item in stored),
                         key=lambda item: (item.next_payment, item.name.lower()))  # fmt: skip
        return SubscriptionOverview(
            subscriptions=current,
            monthly_shares={item.id: monthly_share(item.amount, item.repeats) for item in current},
            category_names=categories,
            lbp_per_usd=self._default_lbp_per_usd,
        )

    def detail(self, user_id: int, subscription_id: int) -> SubscriptionDetail:
        """One subscription for its own page (D072), brought up to date first, with its answered payments."""
        with self._uow(user_id) as work:
            stored = work.subscriptions.get(subscription_id)
            if stored is None:
                raise SubscriptionNotFound
            self._send_due(work, stored)
            current = work.subscriptions.get(subscription_id)
            assert current is not None
            payments = work.subscriptions.payments(subscription_id, MAX_PAYMENTS_SHOWN)
            categories = {item.id: item.name for item in work.categories.list_all()}
        return SubscriptionDetail(
            subscription=current,
            monthly_share=monthly_share(current.amount, current.repeats),
            category_name=categories.get(current.category_id) if current.category_id is not None else None,
            payments=payments,
            lbp_per_usd=self._default_lbp_per_usd,
        )

    def check_due(self, user_id: int) -> None:
        """Move passed payment dates on and send what is due (called before the notifications are listed)."""
        with self._uow(user_id) as work:
            self._bring_up_to_date(work)

    def create(self, user_id: int, values: SubscriptionValues) -> Subscription:
        values = validated(values)
        with self._uow(user_id) as work:
            _check_category(work, values.category_id)
            subscription = work.subscriptions.add(values, values.next_payment.day)
            self._send_due(work, subscription)
        return subscription

    def create_paid(
        self, user_id: int, values: SubscriptionValues, description: str | None = None, request_key: str | None = None
    ) -> tuple[Subscription, int]:
        """Something paid today (or earlier) that repeats, added by hand (D072): its first payment, on
        `values.next_payment`, is saved as a receipt and the subscription is made with it, in one transaction, so it
        shows in Coming up from its next payment on. Returns the subscription and the receipt.

        `request_key` is the app's one-time key: a Save sent twice (its answer lost on a bad connection) returns what
        the first one made instead of a second receipt and subscription."""
        values = validated(values)
        paid_on = values.next_payment
        if paid_on > self._today():
            raise InvalidSubscription("A payment that repeats is added on the day it is paid, or after")
        with self._uow(user_id) as work:
            _check_category(work, values.category_id)
            known_names = work.receipts.known_item_names(KNOWN_NAMES_LIMIT, MAX_NAME_WORDS)
        line_text = (description or "").strip() or values.name
        item_name = match_known_name(normalize_product_name(line_text), known_names)
        request = ConfirmReceiptRequest(
            vendor_name=values.name,
            receipt_date=paid_on,
            currency=values.currency.value,
            total=values.amount,
            primary_category_id=values.category_id,
            lines=[ReceiptLine(description=line_text, line_total=values.amount, normalized_name=item_name)],
            request_key=request_key,
        )
        made: list[Subscription] = []

        def make(work: UnitOfWork, receipt_id: int) -> None:
            subscription = work.subscriptions.add(values, paid_on.day)
            work.subscriptions.add_payment(subscription.id, paid_on, Answer.PAID, receipt_id)
            work.subscriptions.set_next_payment(
                subscription.id, following_payment(paid_on, subscription.repeats, subscription.anchor_day)
            )
            made.append(subscription)

        receipt_id = self._receipts.create_manual(user_id, request, then=make).receipt.id
        with self._uow(user_id) as work:
            subscription_id = made[0].id if made else work.subscriptions.paid_with(receipt_id)
            current = work.subscriptions.get(subscription_id) if subscription_id is not None else None
            if current is not None:
                self._send_due(work, current)
        if current is None:  # the first Save made a receipt only (an older app), or the subscription was removed since
            raise SubscriptionNotFound
        return current, receipt_id

    def update(self, user_id: int, subscription_id: int, values: SubscriptionValues) -> Subscription:
        values = validated(values)
        with self._uow(user_id) as work:
            _check_category(work, values.category_id)
            current = work.subscriptions.get(subscription_id)
            if current is None:
                raise SubscriptionNotFound
            # A new next payment date sets the day a monthly one returns to; otherwise it keeps the old one.
            anchor = values.next_payment.day if values.next_payment != current.next_payment else current.anchor_day
            subscription = work.subscriptions.update(subscription_id, values, anchor)
            assert subscription is not None
            self._send_due(work, subscription)
        return subscription

    def delete(self, user_id: int, subscription_id: int) -> None:
        """Removes the subscription and its answers. Payments already saved stay, as receipts."""
        with self._uow(user_id) as work:
            if not work.subscriptions.delete(subscription_id):
                raise SubscriptionNotFound

    def answer(
        self, user_id: int, subscription_id: int, payment_date: date, answer: Answer, amount: Decimal | None = None
    ) -> int | None:
        """The answer to "Did it renew?" for one payment date. Yes saves the payment as a receipt (at `amount` when
        the price changed) and returns its id; no saves nothing. A date can be answered once, and only a date the
        subscription was due on that has come."""
        with self._uow(user_id) as work:
            subscription = work.subscriptions.get(subscription_id)
            if subscription is None:
                raise SubscriptionNotFound
            _check_payment_date(subscription, payment_date, self._today())
            if work.subscriptions.answered(subscription_id, payment_date) is not None:
                raise PaymentAlreadyAnswered
            known_names = work.receipts.known_item_names(KNOWN_NAMES_LIMIT, MAX_NAME_WORDS)

        if answer is Answer.SKIPPED:
            with self._uow(user_id) as work:
                self._record(work, subscription, payment_date, Answer.SKIPPED, None)
            return None

        paid = subscription.amount if amount is None else amount
        # The item name the user already has for it, as a scanned line gets ("anghami plus" for "Plus Anghami").
        item_name = match_known_name(normalize_product_name(subscription.name), known_names)
        request = ConfirmReceiptRequest(
            vendor_name=subscription.name,
            receipt_date=payment_date,
            currency=subscription.currency.value,
            total=paid,
            primary_category_id=subscription.category_id,
            lines=[ReceiptLine(description=subscription.name, line_total=paid, normalized_name=item_name)],
        )
        # The receipt and the answer are saved together: answering twice at once cannot save two payments.
        view = self._receipts.create_manual(
            user_id, request, then=lambda work, receipt_id: self._record(work, subscription, payment_date, Answer.PAID, receipt_id)
        )
        return view.receipt.id

    def _record(
        self, work: UnitOfWork, subscription: Subscription, payment_date: date, answer: Answer, receipt_id: int | None
    ) -> None:
        if not work.subscriptions.add_payment(subscription.id, payment_date, answer, receipt_id):
            raise PaymentAlreadyAnswered
        current = work.subscriptions.get(subscription.id)
        if current is not None and current.next_payment <= payment_date:
            work.subscriptions.set_next_payment(
                subscription.id, following_payment(payment_date, current.repeats, current.anchor_day)
            )
        work.notifications.record_answer(f"subscription_renewal:{subscription.id}:{payment_date.isoformat()}", answer.value)

    def _bring_up_to_date(self, work: UnitOfWork) -> None:
        for subscription in work.subscriptions.list_all():
            self._send_due(work, subscription)

    def _send_due(self, work: UnitOfWork, subscription: Subscription) -> None:
        """Ask about every payment date that has come and is not answered (the last few), move the next payment past
        the dates that have gone, and remind the user of the next one when it is near."""
        today = self._today()
        payment, missed = subscription.next_payment, []
        while payment < today:
            if work.subscriptions.answered(subscription.id, payment) is None:
                missed.append(payment)
            payment = following_payment(payment, subscription.repeats, subscription.anchor_day)
        for day in missed[-MAX_MISSED_QUESTIONS:]:
            question = renewal_question(subscription, day, today)
            if question is not None:
                work.notifications.add(question)
        if payment != subscription.next_payment:
            work.subscriptions.set_next_payment(subscription.id, payment)
        if payment == today and work.subscriptions.answered(subscription.id, payment) is None:
            question = renewal_question(subscription, payment, today)
            if question is not None:
                work.notifications.add(question)
        due = reminder(subscription, payment, today)
        if due is not None:
            work.notifications.add(due)


def _subscriptions_category(work: UnitOfWork) -> int | None:
    return next((item.id for item in work.categories.list_all() if item.name == CATEGORY_NAME), None)


def _check_category(work: UnitOfWork, category_id: int | None) -> None:
    if category_id is not None and category_id not in {item.id for item in work.categories.list_all()}:
        raise InvalidSubscription("Unknown category")


def _check_payment_date(subscription: Subscription, payment_date: date, today: date) -> None:
    """Only a payment date of this subscription that has come can be answered."""
    if payment_date > today:
        raise InvalidSubscription("This payment has not come yet")
    if not is_payment_date(subscription, payment_date):
        raise InvalidSubscription("The subscription was not due on that date")
