"""What an item cost per unit, in dollars, on one receipt. Shared by the "Price up" notification (D093) and the
Trends page's price table (D097), so both mean the same by "the price of an item"."""

from decimal import Decimal

from app.domain.receipts.normalization import name_key
from app.domain.receipts.receipt import Receipt
from app.domain.shared.currency import Currency

PRICE_RISE_MIN = Decimal("1.10")  # a rise counts from +10%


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


def unit_prices_usd(receipt: Receipt) -> dict[str, tuple[str, Decimal]]:
    """Per item (same words in any order, as `name_key`), its display name and unit price in USD on this receipt.
    Lines of one item are added up first, so a repeated line counts as one purchase. Lines without a name or a usable
    price are left out."""
    if receipt.currency is None:
        return {}
    sums: dict[str, tuple[str, Decimal, Decimal]] = {}
    for line in receipt.lines:
        name = (line.normalized_name or "").strip()
        total = to_usd(line.line_total, receipt.currency, receipt.lbp_per_usd)
        if not name or total is None or total <= 0 or line.quantity <= 0:
            continue
        key = name_key(name)
        shown, spent, quantity = sums.get(key, (name, Decimal(0), Decimal(0)))
        sums[key] = (shown, spent + total, quantity + line.quantity)
    prices = {}
    for key, (shown, spent, quantity) in sums.items():
        price = unit_price_usd(spent, quantity)
        if price is not None:
            prices[key] = (shown, price)
    return prices
