from decimal import Decimal

from app.application.shared.unit_of_work import UnitOfWork
from app.domain.notifications.receipt_insights import (
    PriceRise,
    biggest_price_rise,
    price_rise_notification,
    to_usd,
    unit_price_usd,
    unusual_receipt_notification,
)
from app.domain.receipts.normalization import name_key
from app.domain.receipts.receipt import Receipt
from app.domain.receipts.status import ReceiptStatus


def notify_after_first_confirmation(work: UnitOfWork, receipt_id: int) -> None:
    """The "Price up" and "Check total" checks (D093), run inside the unit of work that confirmed the receipt for the
    first time, so a notification is saved with the confirmation or not at all.

    A check that cannot be made (no shop, no date, a pound amount without a saved rate, no earlier purchase) sends
    nothing; it never stops the confirmation. Anything unexpected is not caught here."""
    receipt = work.receipts.get(receipt_id)
    if receipt is None or receipt.status is not ReceiptStatus.CONFIRMED:
        return
    if not receipt.vendor_name or receipt.receipt_date is None or receipt.currency is None:
        return
    earlier = work.receipts.earlier_confirmed_at_shop(receipt_id)
    if not earlier:
        return

    rise = _biggest_rise(receipt, earlier)
    if rise is not None:
        work.notifications.add(price_rise_notification(receipt_id, receipt.vendor_name, rise))

    total = _total_usd(receipt)
    if total is not None:
        earlier_totals = [usd for usd in map(_total_usd, earlier) if usd is not None]
        unusual = unusual_receipt_notification(receipt_id, receipt.vendor_name, total, earlier_totals)
        if unusual is not None:
            work.notifications.add(unusual)


def _total_usd(receipt: Receipt) -> Decimal | None:
    if receipt.total is None or receipt.currency is None:
        return None
    return to_usd(receipt.total, receipt.currency, receipt.lbp_per_usd)


def _unit_prices_usd(receipt: Receipt) -> dict[str, tuple[str, Decimal]]:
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


def _biggest_rise(receipt: Receipt, earlier_newest_first: list[Receipt]) -> PriceRise | None:
    new_prices = _unit_prices_usd(receipt)
    if not new_prices:
        return None
    candidates: list[PriceRise] = []
    for key, (shown, new_price) in new_prices.items():
        for before in earlier_newest_first:  # the most recent earlier purchase of this item at this shop
            previous = _unit_prices_usd(before).get(key)
            if previous is not None and before.receipt_date is not None:
                candidates.append(PriceRise(shown, new_price, previous[1], before.receipt_date))
                break
    return biggest_price_rise(candidates)
