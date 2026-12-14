"""HTTP shapes for spending. Amounts are Decimal, sent as JSON strings to stay exact."""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from app.application.spending.dtos import CurrencySummary, MonthlySummary, Trends
from app.domain.spending.forecast import Forecast


class CategoryAmountOut(BaseModel):
    category_id: int | None
    name: str
    amount: Decimal


class CurrencySummaryOut(BaseModel):
    currency: str
    total: Decimal
    categories: list[CategoryAmountOut]
    adjustments: Decimal
    receipt_count: int

    @classmethod
    def from_summary(cls, summary: CurrencySummary) -> "CurrencySummaryOut":
        return cls(
            currency=summary.currency.value,
            total=summary.total,
            categories=[CategoryAmountOut(**vars(item)) for item in summary.categories],
            adjustments=summary.adjustments,
            receipt_count=summary.receipt_count,
        )


class MonthlySummaryOut(BaseModel):
    month: date
    combined: CurrencySummaryOut
    by_currency: list[CurrencySummaryOut]
    awaiting_review: int
    converted_at_current_rate: int
    current_lbp_per_usd: Decimal

    @classmethod
    def from_summary(cls, summary: MonthlySummary) -> "MonthlySummaryOut":
        return cls(
            month=summary.month,
            combined=CurrencySummaryOut.from_summary(summary.combined),
            by_currency=[CurrencySummaryOut.from_summary(item) for item in summary.by_currency],
            awaiting_review=summary.awaiting_review,
            converted_at_current_rate=summary.converted_at_current_rate,
            current_lbp_per_usd=summary.current_lbp_per_usd,
        )


class DueRowOut(BaseModel):
    name: str
    payment_date: date
    amount: Decimal


class ForecastOut(BaseModel):
    """Where this month should end (D088). month_end = spent + usual_day * days_left + subscriptions_due exactly."""

    month: date
    currency: str
    spent: Decimal
    usual_day: Decimal
    days_left: int
    subscriptions_due: Decimal
    due: list[DueRowOut]
    month_end: Decimal
    history_from: date
    history_months: int

    @classmethod
    def from_forecast(cls, forecast: Forecast) -> "ForecastOut":
        due = [DueRowOut(**vars(row)) for row in forecast.due]
        return cls(**{**vars(forecast), "currency": forecast.currency.value, "due": due})


class TrendMonthOut(BaseModel):
    year: int
    month: int
    total_usd: Decimal
    lbp_share: Decimal | None  # 0 to 1; null in a month with no spending


class PriceRiseOut(BaseModel):
    item_name: str
    shop_name: str
    was_usd: Decimal
    now_usd: Decimal
    percent: int
    first_date: date
    last_date: date


class TrendsOut(BaseModel):
    """The Trends page (D097), in USD. `months` is oldest first and ends with the current month."""

    months: list[TrendMonthOut]
    average_usd: Decimal | None
    price_rises: list[PriceRiseOut]

    @classmethod
    def from_trends(cls, trends: Trends) -> "TrendsOut":
        return cls(
            months=[TrendMonthOut(**vars(item)) for item in trends.months],
            average_usd=trends.average_usd,
            price_rises=[PriceRiseOut(**vars(item)) for item in trends.price_rises],
        )
