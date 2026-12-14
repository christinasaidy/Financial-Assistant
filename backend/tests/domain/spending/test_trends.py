"""The Trends page rules (D097, approved 2026-12-14). Expected values are worked out by hand from the rules, not by
running the code. Do not change an expected value to make a test pass."""

from datetime import UTC, date, datetime
from decimal import Decimal

from app.domain.receipts.receipt import Receipt, ReceiptLine
from app.domain.receipts.status import ReceiptStatus
from app.domain.shared.currency import Currency
from app.domain.spending.trends import (
    PriceRiseRow,
    average_usd,
    monthly_trend,
    price_rises,
    window_months,
    window_range,
)

D = Decimal
USD, LBP = Currency.USD, Currency.LBP
TODAY = date(2026, 12, 14)
RATE = D(89500)
_ids = iter(range(1, 10_000))


def receipt(on, currency, total, rate=None, shop="Happy", lines=()) -> Receipt:
    return Receipt(
        id=next(_ids),
        status=ReceiptStatus.CONFIRMED,
        vendor_name=shop,
        receipt_date=on,
        currency=currency,
        total=D(total),
        primary_category_id=None,
        file_path=None,
        created_at=datetime.now(UTC),
        lines=tuple(ReceiptLine(name.upper(), D(amount), D(quantity), normalized_name=name) for name, amount, quantity in lines),
        lbp_per_usd=None if rate is None else D(rate),
    )


def bought(on, name, amount, quantity="1", shop="Happy", currency=USD, rate=None) -> Receipt:
    """A receipt with one line, the whole receipt."""
    return receipt(on, currency, amount, rate, shop, [(name, amount, quantity)])


# --- the window ---


def test_the_window_is_this_month_and_the_five_before_it():
    assert window_months(TODAY) == [(2026, 7), (2026, 8), (2026, 9), (2026, 10), (2026, 11), (2026, 12)]
    assert window_range(TODAY) == (date(2026, 7, 1), date(2027, 1, 1))


def test_the_window_crosses_the_new_year():
    assert window_months(date(2027, 2, 3)) == [(2026, 9), (2026, 10), (2026, 11), (2026, 12), (2027, 1), (2027, 2)]
    assert window_range(date(2027, 2, 3)) == (date(2026, 9, 1), date(2027, 3, 1))


# --- spent per month and the lira share ---

RECEIPTS = [
    receipt(date(2026, 7, 1), USD, "100"),
    receipt(date(2026, 7, 31), USD, "50"),
    receipt(date(2026, 8, 5), USD, "90"),
    receipt(date(2026, 8, 6), LBP, "8950000", rate="89500"),  # 8,950,000 / 89,500 = $100
    receipt(date(2026, 8, 7), LBP, "1000000", rate="100000"),  # its own rate: $10, not $11.17
    receipt(date(2026, 10, 2), USD, "300"),
    receipt(date(2026, 11, 20), USD, "200"),
    receipt(date(2026, 12, 3), LBP, "4475000"),  # no saved rate: today's, 4,475,000 / 89,500 = $50
    receipt(date(2026, 12, 9), USD, "258.65"),
    receipt(date(2026, 6, 30), USD, "9999"),  # before the window
]


def test_each_month_is_in_dollars_at_each_receipts_own_rate():
    months = monthly_trend(RECEIPTS, TODAY, RATE)
    assert [(m.year, m.month, m.total_usd) for m in months] == [
        (2026, 7, D("150.00")),
        (2026, 8, D("200.00")),  # 90 + 100 + 10
        (2026, 9, D("0.00")),
        (2026, 10, D("300.00")),
        (2026, 11, D("200.00")),
        (2026, 12, D("308.65")),  # 50 + 258.65
    ]


def test_the_lira_share_is_the_part_of_the_months_dollars_that_was_paid_in_lira():
    shares = [m.lbp_share for m in monthly_trend(RECEIPTS, TODAY, RATE)]
    # Aug: 110 / 200 = 0.55. Dec: 50 / 308.65 = 0.16200 -> 0.1620. No spending: None. All dollars: 0.
    assert shares == [D("0"), D("0.55"), None, D("0"), D("0"), D("0.1620")]


def test_a_receipt_dated_after_the_window_is_not_counted():
    months = monthly_trend([receipt(date(2027, 1, 1), USD, "70")], TODAY, RATE)
    assert [m.total_usd for m in months] == [D(0)] * 6


# --- the average ---


def test_the_average_leaves_out_the_current_month_and_the_empty_ones():
    months = monthly_trend(RECEIPTS, TODAY, RATE)
    # July 150, August 200, October 300, November 200: 850 / 4 = 212.50. With December in it would be 231.73.
    assert average_usd(months, TODAY) == D("212.50")


def test_there_is_no_average_when_only_the_current_month_has_spending():
    months = monthly_trend([receipt(date(2026, 12, 2), USD, "40")], TODAY, RATE)
    assert average_usd(months, TODAY) is None


def test_there_is_no_average_with_no_spending():
    assert average_usd(monthly_trend([], TODAY, RATE), TODAY) is None


# --- prices ---


def rows(*receipts):
    return price_rises(list(receipts))


def test_the_earliest_purchase_is_compared_with_the_latest_not_with_the_one_before():
    found = rows(
        bought(date(2026, 12, 8), "juice", "1.75"),  # the latest
        bought(date(2026, 7, 2), "juice", "0.65"),  # the earliest
        bought(date(2026, 10, 1), "juice", "3.00"),  # in between: ignored
    )
    # 1.75 / 0.65 = 2.6923 -> up 169%
    assert found == [PriceRiseRow("Juice", "Happy", D("0.65"), D("1.75"), 169, date(2026, 7, 2), date(2026, 12, 8))]


def test_a_rise_of_exactly_ten_percent_counts_and_a_smaller_one_does_not():
    found = rows(
        bought(date(2026, 9, 1), "milk", "2.00"),
        bought(date(2026, 10, 1), "milk", "2.20"),  # +10.0%
        bought(date(2026, 9, 1), "bread", "2.00"),
        bought(date(2026, 10, 1), "bread", "2.19"),  # +9.5%
    )
    assert [(r.item_name, r.percent) for r in found] == [("Milk", 10)]


def test_a_price_that_fell_or_stayed_is_not_listed():
    assert rows(bought(date(2026, 9, 1), "rice", "3"), bought(date(2026, 10, 1), "rice", "2")) == []
    assert rows(bought(date(2026, 9, 1), "rice", "3"), bought(date(2026, 10, 1), "rice", "3")) == []


def test_one_purchase_is_not_enough():
    assert rows(bought(date(2026, 9, 1), "rice", "3")) == []


def test_the_same_item_at_two_shops_is_two_items_and_never_compared_across_shops():
    found = rows(
        bought(date(2026, 9, 1), "rice", "1", shop="Happy"),
        bought(date(2026, 10, 1), "rice", "2", shop="Happy"),
        bought(date(2026, 9, 5), "rice", "5", shop="Kadri"),  # one purchase at Kadri: nothing to compare
        bought(date(2026, 10, 5), "rice", "1", shop="Spinneys"),  # cheap at another shop; Happy's rise stays
    )
    assert [(r.item_name, r.shop_name, r.percent) for r in found] == [("Rice", "Happy", 100)]
    both = rows(
        bought(date(2026, 9, 1), "rice", "1", shop="Happy"),
        bought(date(2026, 10, 1), "rice", "2", shop="Happy"),
        bought(date(2026, 9, 5), "rice", "4", shop="Kadri"),
        bought(date(2026, 10, 5), "rice", "5", shop="Kadri"),  # +25%
    )
    assert [(r.shop_name, r.percent) for r in both] == [("Happy", 100), ("Kadri", 25)]


def test_the_shop_written_with_other_capitals_or_spaces_is_one_shop():
    found = rows(
        bought(date(2026, 9, 1), "rice", "1", shop="happy  store"),
        bought(date(2026, 10, 1), "rice", "2", shop="Happy Store"),
    )
    assert [(r.shop_name, r.percent) for r in found] == [("Happy Store", 100)]  # named as on the latest purchase


def test_the_same_words_in_any_order_are_one_item():
    found = rows(bought(date(2026, 9, 1), "labneh light", "2"), bought(date(2026, 10, 1), "light labneh", "3"))
    assert [(r.item_name, r.percent) for r in found] == [("Light labneh", 50)]


def test_the_price_is_per_unit():
    found = rows(
        bought(date(2026, 9, 1), "eggs", "4.00", quantity="2"),  # $2 each
        bought(date(2026, 10, 1), "eggs", "3.00", quantity="1"),  # $3 each: +50%
    )
    assert [(r.was_usd, r.now_usd, r.percent) for r in found] == [(D("2.00"), D("3.00"), 50)]


def test_a_lira_price_is_in_dollars_at_its_receipts_own_rate():
    found = rows(
        bought(date(2026, 9, 1), "bread", "89500", currency=LBP, rate="89500"),  # $1.00
        bought(date(2026, 10, 1), "bread", "150000", currency=LBP, rate="100000"),  # $1.50
    )
    assert [(r.was_usd, r.now_usd, r.percent) for r in found] == [(D("1.00"), D("1.50"), 50)]


def test_a_lira_price_with_no_saved_rate_is_left_out():
    assert rows(bought(date(2026, 9, 1), "bread", "89500", currency=LBP), bought(date(2026, 10, 1), "bread", "5")) == []


def test_a_receipt_with_no_shop_or_no_date_is_left_out():
    assert rows(bought(date(2026, 9, 1), "rice", "1", shop=None), bought(date(2026, 10, 1), "rice", "2", shop=None)) == []
    assert rows(bought(None, "rice", "1"), bought(date(2026, 10, 1), "rice", "2")) == []


def test_rows_are_sorted_by_percentage_biggest_first_then_by_name():
    found = rows(
        bought(date(2026, 9, 1), "almonds", "10.65"), bought(date(2026, 12, 1), "almonds", "16.10"),  # +51%
        bought(date(2026, 9, 1), "ice cream", "1.20"), bought(date(2026, 12, 1), "ice cream", "4.50"),  # +275%
        bought(date(2026, 9, 1), "tea", "2"), bought(date(2026, 12, 1), "tea", "3"),  # +50%
        bought(date(2026, 9, 1), "salt", "2"), bought(date(2026, 12, 1), "salt", "3"),  # +50%: after salt, before tea
    )  # fmt: skip
    assert [(r.item_name, r.percent) for r in found] == [("Ice cream", 275), ("Almonds", 51), ("Salt", 50), ("Tea", 50)]
