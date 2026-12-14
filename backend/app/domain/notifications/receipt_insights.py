"""The two checks made when a receipt is confirmed for the first time (D093, approved 2026-12-14).

- Price up: an item at a shop costs at least 10% more per unit than the last earlier time it was bought there.
  Prices are compared in USD (each receipt at its own saved rate). At most one notification per receipt: the line
  with the biggest rise.
- Unusual total: a receipt's USD total is at least 3 times the median USD total of the user's earlier receipts at
  that shop, and there are at least 3 of those.

Pure rules only: the caller finds the earlier purchases and converts the amounts to USD.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.domain.notifications.notification import NewNotification, NotificationKind
from app.domain.shared.currency import Currency

PRICE_RISE_MIN = Decimal("1.10")  # a rise counts from +10%
UNUSUAL_MIN_RECEIPTS = 3  # earlier receipts at the shop needed before "unusual" means anything
UNUSUAL_FACTOR = Decimal(3)  # times the shop's median total

_WHOLE = Decimal(1)
_CENT = Decimal("0.01")


@dataclass(frozen=True)
class PriceRise:
    item_name: str  # as stored, the display form
    new_unit_usd: Decimal
    previous_unit_usd: Decimal
    previous_date: date

    @property
    def ratio(self) -> Decimal:
        return self.new_unit_usd / self.previous_unit_usd


def to_usd(amount: Decimal, currency: Currency, lbp_per_usd: Decimal | None) -> Decimal | None:
    """The amount in dollars at the receipt's own rate, or None when it is in pounds and no usable rate is saved."""
    if currency is Currency.USD:
        return amount
    if lbp_per_usd is None or lbp_per_usd <= 0:
        return None
    return amount / lbp_per_usd


def unit_price_usd(line_total_usd: Decimal, quantity: Decimal) -> Decimal | None:
    """What one unit cost, or None when there is nothing to compare (no quantity, no price)."""
    if quantity <= 0 or line_total_usd <= 0:
        return None
    return line_total_usd / quantity


def is_price_rise(previous_unit_usd: Decimal, new_unit_usd: Decimal) -> bool:
    """At least 10% above the previous unit price."""
    return previous_unit_usd > 0 and new_unit_usd >= previous_unit_usd * PRICE_RISE_MIN


def biggest_price_rise(candidates: Sequence[PriceRise]) -> PriceRise | None:
    """The candidate with the biggest percentage rise among those that count; the first listed wins a tie."""
    best: PriceRise | None = None
    for candidate in candidates:
        if not is_price_rise(candidate.previous_unit_usd, candidate.new_unit_usd):
            continue
        if best is None or candidate.ratio > best.ratio:
            best = candidate
    return best


def price_rise_notification(receipt_id: int, shop_name: str, rise: PriceRise) -> NewNotification:
    percent = ((rise.ratio - 1) * 100).quantize(_WHOLE, ROUND_HALF_UP)
    was_on = f"{rise.previous_date.day} {rise.previous_date:%b}"
    item = rise.item_name[:1].upper() + rise.item_name[1:]  # stored names are lower case; a sentence starts upper
    return NewNotification(
        NotificationKind.PRICE_RISE,
        title="Price up",
        body=(
            f"{item} at {shop_name} is up {percent}%: {_dollars(rise.new_unit_usd)}, "
            f"was {_dollars(rise.previous_unit_usd)} on {was_on}."
        ),
        dedup_key=f"price_rise:{receipt_id}",
        data={"receipt_id": receipt_id},
    )


def median(values: Sequence[Decimal]) -> Decimal:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def unusual_receipt_notification(
    receipt_id: int, shop_name: str, total_usd: Decimal, earlier_totals_usd: Sequence[Decimal]
) -> NewNotification | None:
    """A notification when the total is at least 3 times the median of at least 3 earlier totals at the shop."""
    if len(earlier_totals_usd) < UNUSUAL_MIN_RECEIPTS:
        return None
    usual = median(earlier_totals_usd)
    if usual <= 0 or total_usd < usual * UNUSUAL_FACTOR:
        return None
    times = (total_usd / usual).quantize(_WHOLE, ROUND_HALF_UP)
    return NewNotification(
        NotificationKind.UNUSUAL_RECEIPT,
        title="Check total",
        body=f"{_dollars_whole(total_usd)} at {shop_name}, about {times} times your usual there. Check the total?",
        dedup_key=f"unusual_receipt:{receipt_id}",
        data={"receipt_id": receipt_id},
    )


def _dollars(amount: Decimal) -> str:
    return f"${amount.quantize(_CENT, ROUND_HALF_UP):,.2f}"


def _dollars_whole(amount: Decimal) -> str:
    """Whole dollars from $10, else dollars and cents (like `format_money`, which drops cents only when exact)."""
    if amount >= 10:
        return f"${amount.quantize(_WHOLE, ROUND_HALF_UP):,}"
    return _dollars(amount)
