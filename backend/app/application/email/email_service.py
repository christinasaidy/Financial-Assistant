"""Emailing the user a summary of a month (2026-12-01, look E1): asked for in the Standard assistant.

Only ever to the address the user signed in with (from their profile): no tool, model or request can name another.
The figures come from the services behind the app's screens (Home's spending, the Budgets screen, the Subscriptions
page), so the email says what the app says. At most `daily_limit` a day per user, in the assistant's time zone.
"""

import logging
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.application.budgets.budget_service import BudgetService
from app.application.email.interfaces import EmailSender
from app.application.shared.unit_of_work import UnitOfWorkFactory
from app.application.spending.spending_service import SpendingService
from app.application.subscriptions.subscription_service import SubscriptionService
from app.domain.email.errors import (
    EmailLimitReached,
    EmailNotSent,
    FutureMonth,
    NoEmailAddress,
    NothingToSend,
)
from app.domain.email.month_summary import (
    BudgetLine,
    CategoryLine,
    ComingPayment,
    MonthSummary,
    ShopLine,
    month_name,
    render,
)
from app.domain.shared.currency import Currency
from app.domain.spending.summary import month_range

logger = logging.getLogger(__name__)

KIND = "month_summary"
TOP_SHOPS = 4
COMING_UP = 2


@dataclass(frozen=True)
class SentSummary:
    month: date
    total_usd: Decimal
    receipt_count: int


class EmailService:
    def __init__(
        self,
        uow: UnitOfWorkFactory,
        spending: SpendingService,
        budgets: BudgetService,
        subscriptions: SubscriptionService | None,
        sender: EmailSender,
        daily_limit: int,
        time_zone: str,
    ) -> None:
        self._uow = uow
        self._spending = spending
        self._budgets = budgets
        self._subscriptions = subscriptions
        self._sender = sender
        self._daily_limit = daily_limit
        self._time_zone = time_zone

    def send_month_summary(self, user_id: int, year: int, month: int, today: date) -> SentSummary:
        start, _ = month_range(year, month)
        if start > today:
            raise FutureMonth()
        with self._uow(user_id) as work:
            address, first_name = work.profile.contact()
            sent_today = work.emails.count_today(self._time_zone)
        if not address:
            raise NoEmailAddress()
        if sent_today >= self._daily_limit:
            raise EmailLimitReached(self._daily_limit)

        summary = self._summary(user_id, start, today, first_name)
        email = render(summary)
        try:
            provider_id = self._sender.send(address, email.subject, email.html, email.text)
        except EmailNotSent as exc:
            logger.warning("A summary email was not sent: %s", exc.detail)
            raise
        with self._uow(user_id) as work:
            work.emails.add(KIND, start, provider_id)
        return SentSummary(start, summary.total_usd, summary.receipt_count)

    def _summary(self, user_id: int, start: date, today: date, first_name: str | None) -> MonthSummary:
        figures = self._spending.monthly_summary(user_id, start.year, start.month, Currency.USD)
        if figures.combined.receipt_count == 0:
            raise NothingToSend(month_name(start))
        before = date(start.year - (start.month == 1), (start.month - 2) % 12 + 1, 1)
        previous = self._spending.monthly_summary(user_id, before.year, before.month, Currency.USD)
        paid = {entry.currency: entry.total for entry in figures.by_currency}

        statuses = self._budgets.list_for_month(user_id, start.year, start.month)
        budgets = tuple(BudgetLine(s.category_name, s.currency, s.limit_amount, s.spent) for s in statuses)
        with_budget = {s.category_name for s in statuses}
        others = tuple(CategoryLine(c.name, c.amount) for c in figures.combined.categories
                       if c.name not in with_budget and c.amount > 0)  # fmt: skip

        shops = tuple(ShopLine(shop.name, shop.receipts, shop.amount)
                      for shop in self._spending.top_shops(user_id, start.year, start.month, TOP_SHOPS))  # fmt: skip

        coming: tuple[ComingPayment, ...] = ()
        if self._subscriptions is not None:
            overview = self._subscriptions.overview(user_id, today)
            coming = tuple(ComingPayment(item.name, item.next_payment, item.amount, item.currency)
                           for item in overview.subscriptions[:COMING_UP])  # fmt: skip

        return MonthSummary(
            first_name=first_name,
            month=start,
            total_usd=figures.combined.total,
            paid_usd=paid.get(Currency.USD, Decimal(0)),
            paid_lbp=paid.get(Currency.LBP, Decimal(0)),
            lbp_per_usd=figures.current_lbp_per_usd,
            receipt_count=figures.combined.receipt_count,
            previous_total_usd=previous.combined.total if previous.combined.receipt_count else None,
            budgets=budgets,
            other_categories=others,
            shops=shops,
            coming_up=coming,
        )
