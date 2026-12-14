from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.api.container import Container
from app.api.dependencies import get_container, get_current_user_id
from app.api.spending.schemas import ForecastOut, MonthlySummaryOut, TrendsOut
from app.domain.shared.currency import Currency

router = APIRouter(prefix="/spending", tags=["spending"])


@router.get("/summary", response_model=MonthlySummaryOut)
def monthly_summary(
    month: Annotated[str | None, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$", examples=["2026-10"])] = None,
    currency: Literal["USD", "LBP"] = "USD",
    user_id: int = Depends(get_current_user_id),
    container: Container = Depends(get_container),
) -> MonthlySummaryOut:
    """Spending for one month (default: this month). `combined` is everything converted into `currency`,
    each receipt at its own saved rate; `by_currency` has the exact amounts per currency."""
    if month is None:
        today = date.today()
        year, month_number = today.year, today.month
    else:
        year, month_number = (int(part) for part in month.split("-"))
    summary = container.spending.monthly_summary(user_id, year, month_number, Currency(currency))
    return MonthlySummaryOut.from_summary(summary)


@router.get("/forecast", response_model=ForecastOut | None)
def forecast(
    currency: Literal["USD", "LBP"] = "USD",
    user_id: int = Depends(get_current_user_id),
    container: Container = Depends(get_container),
) -> ForecastOut | None:
    """Where this month's spending should end (D088), in `currency`; null in the user's first month."""
    result = container.spending.forecast(user_id, Currency(currency))
    return ForecastOut.from_forecast(result) if result else None


@router.get("/trends", response_model=TrendsOut)
def trends(
    user_id: int = Depends(get_current_user_id),
    container: Container = Depends(get_container),
) -> TrendsOut:
    """The Trends page (D097), in USD: this month and the 5 before it, the items that cost at least 10% more at the
    same shop than the first time in that period, and the share paid in lira."""
    return TrendsOut.from_trends(container.spending.trends(user_id))
