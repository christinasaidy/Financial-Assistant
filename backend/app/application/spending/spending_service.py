from collections.abc import Callable
from datetime import date
from decimal import Decimal

from app.application.shared.unit_of_work import UnitOfWorkFactory
from app.application.spending.dtos import (
    CategoryAmount,
    CurrencySummary,
    MonthlySummary,
    Trends,
)
from app.domain.receipts.status import ReceiptStatus
from app.domain.shared.currency import Currency
from app.domain.spending.forecast import (
    DuePayment,
    Forecast,
    forecast,
    history_window,
    payment_dates_left,
)
from app.domain.spending.summary import (
    Breakdown,
    ShopSpending,
    breakdown,
    combined_breakdown,
    month_range,
    rounded,
    top_shops,
)
from app.domain.spending.trends import (
    average_usd,
    monthly_trend,
    price_rises,
    window_range,
)

UNCATEGORIZED = "Uncategorized"


class SpendingService:
    """Read-only spending figures for the Home screen and the category chart."""

    def __init__(
        self, uow: UnitOfWorkFactory, default_lbp_per_usd: Decimal, today: Callable[[], date] = date.today
    ) -> None:
        self._uow = uow
        self._default_lbp_per_usd = default_lbp_per_usd  # only for receipts that have no saved rate
        self._today = today

    def monthly_summary(self, user_id: int, year: int, month: int, display_currency: Currency) -> MonthlySummary:
        start, end = month_range(year, month)
        with self._uow(user_id) as work:
            receipts = work.receipts.list_confirmed_between(start, end)
            awaiting_review = work.receipts.count_with_status(ReceiptStatus.NEEDS_REVIEW)
            names = {category.id: category.name for category in work.categories.list_all()}

        def summarize(result: Breakdown) -> CurrencySummary:
            result = rounded(result)
            categories = [
                CategoryAmount(category_id, names.get(category_id, UNCATEGORIZED), amount)
                for category_id, amount in result.by_category.items()
            ]
            categories.sort(key=lambda item: (-item.amount, item.name))
            return CurrencySummary(result.currency, result.total, categories, result.adjustments, result.receipt_count)

        per_currency = [breakdown(receipts, currency) for currency in Currency]
        return MonthlySummary(
            month=start,
            combined=summarize(combined_breakdown(receipts, display_currency, self._default_lbp_per_usd)),
            by_currency=[summarize(result) for result in per_currency if result.receipt_count],
            awaiting_review=awaiting_review,
            converted_at_current_rate=sum(
                1 for r in receipts if r.lbp_per_usd is None and r.currency not in (None, display_currency)
            ),
            current_lbp_per_usd=self._default_lbp_per_usd,
        )

    def forecast(self, user_id: int, display_currency: Currency) -> Forecast | None:
        """Where this month should end (D088); None in the user's first month, when there is no usual day yet."""
        today = self._today()
        start, end = month_range(today.year, today.month)
        with self._uow(user_id) as work:
            window = history_window(today, work.receipts.first_confirmed_date())
            if window is None:
                return None
            this_month = work.receipts.list_confirmed_between(start, end)
            history = work.receipts.list_confirmed_between(*window)
            paid = work.subscriptions.paid_receipt_ids()
            due = [
                DuePayment(subscription.name, day, subscription.amount, subscription.currency)
                for subscription in work.subscriptions.list_all()
                for day in payment_dates_left(subscription, today)
                if work.subscriptions.answered(subscription.id, day) is None
            ]
        return forecast(today, this_month, history, window, paid, due, display_currency, self._default_lbp_per_usd)

    def top_shops(self, user_id: int, year: int, month: int, limit: int) -> list[ShopSpending]:
        """The month's shops with the most confirmed spending, in dollars, largest first (the summary email)."""
        start, end = month_range(year, month)
        with self._uow(user_id) as work:
            receipts = work.receipts.list_confirmed_between(start, end)
        return top_shops(receipts, Currency.USD, self._default_lbp_per_usd, limit)

    def trends(self, user_id: int) -> Trends:
        """Six months of spending, the items that got dearer and the lira share (D097), in dollars."""
        today = self._today()
        with self._uow(user_id) as work:
            receipts = work.receipts.list_confirmed_between(*window_range(today))
        months = monthly_trend(receipts, today, self._default_lbp_per_usd)
        return Trends(months, average_usd(months, today), price_rises(receipts))
