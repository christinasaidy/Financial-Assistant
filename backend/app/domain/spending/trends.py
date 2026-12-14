"""The Trends page (D097, approved 2026-12-14): six months of spending, which items got dearer, how much was paid in lira.

- The window is the current month and the 5 before it. Only confirmed receipts count, in the month of the date
  printed on them, like budgets and Home.
- Money is in USD: every receipt at its own saved rate (a receipt with no saved rate takes today's, like Home).
- The average is over the complete months that have any spending. The current month is partial, so it is left out.
- A price rise: the same item (same words, any order) at the same shop, bought at least twice in the window; its unit
  price on the earliest purchase against the latest, kept when at least 10% higher (the "Price up" rule, D093).

Pure rules only: the caller finds the receipts.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.domain.receipts.prices import is_price_rise, unit_prices_usd
from app.domain.receipts.receipt import Receipt
from app.domain.shared.currency import Currency
from app.domain.spending.summary import CENT, convert_receipt

WINDOW_MONTHS = 6
_WHOLE = Decimal(1)
_SHARE = Decimal("0.0001")


@dataclass(frozen=True)
class TrendMonth:
    year: int
    month: int
    total_usd: Decimal  # rounded to cents
    lbp_share: Decimal | None  # 0..1, the part of the month's spending paid on receipts in pounds; None with no spending


@dataclass(frozen=True)
class PriceRiseRow:
    item_name: str  # the item's name on its latest purchase, first letter upper case
    shop_name: str  # as on its most recent receipt
    was_usd: Decimal  # unit price on the earliest purchase in the window, rounded to cents
    now_usd: Decimal  # unit price on the latest one
    percent: int  # whole percent, rounded half up
    first_date: date
    last_date: date


def window_months(today: date) -> list[tuple[int, int]]:
    """(year, month) of the 6 months ending with today's, oldest first."""
    index = today.year * 12 + today.month - 1
    months = [divmod(index - back, 12) for back in range(WINDOW_MONTHS - 1, -1, -1)]
    return [(year, month + 1) for year, month in months]


def window_range(today: date) -> tuple[date, date]:
    """The first day of the oldest month and the first day after the current one (end is exclusive)."""
    (first_year, first_month), (last_year, last_month) = window_months(today)[0], window_months(today)[-1]
    end = date(last_year + 1, 1, 1) if last_month == 12 else date(last_year, last_month + 1, 1)
    return date(first_year, first_month, 1), end


def monthly_trend(
    receipts: Sequence[Receipt], today: date, fallback_lbp_per_usd: Decimal
) -> list[TrendMonth]:
    """One entry per window month, oldest first. Months with no spending have total 0 and no share."""
    totals: dict[tuple[int, int], Decimal] = defaultdict(Decimal)
    lbp: dict[tuple[int, int], Decimal] = defaultdict(Decimal)
    for receipt in receipts:
        if receipt.receipt_date is None or receipt.total is None or receipt.currency is None:
            continue
        key = (receipt.receipt_date.year, receipt.receipt_date.month)
        amount = convert_receipt(receipt, Currency.USD, fallback_lbp_per_usd).total or Decimal(0)
        totals[key] += amount
        if receipt.currency is Currency.LBP:
            lbp[key] += amount
    months = []
    for year, month in window_months(today):
        total = totals[(year, month)]
        share = (lbp[(year, month)] / total).quantize(_SHARE, ROUND_HALF_UP) if total > 0 else None
        months.append(TrendMonth(year, month, total.quantize(CENT, ROUND_HALF_UP), share))
    return months


def average_usd(months: Sequence[TrendMonth], today: date) -> Decimal | None:
    """The average of the complete months that have any spending (the current month is left out), or None."""
    complete = [m.total_usd for m in months if (m.year, m.month) != (today.year, today.month) and m.total_usd > 0]
    if not complete:
        return None
    return (sum(complete, Decimal(0)) / len(complete)).quantize(CENT, ROUND_HALF_UP)


@dataclass(frozen=True)
class _Purchase:
    on: date
    receipt_id: int
    unit_usd: Decimal
    item_name: str
    shop_name: str


def price_rises(receipts: Sequence[Receipt]) -> list[PriceRiseRow]:
    """Items that cost at least 10% more on their latest purchase than on their earliest, per shop, biggest rise
    first. An item bought at two shops is two items. Receipts with no shop or no date are left out."""
    purchases: dict[tuple[str, str], list[_Purchase]] = defaultdict(list)
    for receipt in receipts:
        shop = " ".join((receipt.vendor_name or "").split())
        if not shop or receipt.receipt_date is None:
            continue
        for key, (shown, unit) in unit_prices_usd(receipt).items():
            purchases[(shop.casefold(), key)].append(_Purchase(receipt.receipt_date, receipt.id, unit, shown, shop))
    rows = []
    for found in purchases.values():
        if len(found) < 2:
            continue
        found.sort(key=lambda p: (p.on, p.receipt_id))
        first, last = found[0], found[-1]
        if not is_price_rise(first.unit_usd, last.unit_usd):
            continue
        percent = ((last.unit_usd / first.unit_usd - 1) * 100).quantize(_WHOLE, ROUND_HALF_UP)
        name = last.item_name
        rows.append((
            last.unit_usd / first.unit_usd,
            PriceRiseRow(
                name[:1].upper() + name[1:],
                last.shop_name,
                first.unit_usd.quantize(CENT, ROUND_HALF_UP),
                last.unit_usd.quantize(CENT, ROUND_HALF_UP),
                int(percent),
                first.on,
                last.on,
            ),
        ))  # fmt: skip
    rows.sort(key=lambda pair: (-pair[0], pair[1].item_name.casefold(), pair[1].shop_name.casefold()))
    return [row for _, row in rows]
