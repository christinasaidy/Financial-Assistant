"""The "Price up" and "Check total" rules (D093, approved 2026-12-14). Expected values are worked out by hand from the
rules, not by running the code. Do not change an expected value to make a test pass."""

from datetime import date
from decimal import Decimal

from app.domain.notifications.notification import NotificationKind
from app.domain.notifications.receipt_insights import (
    PriceRise,
    biggest_price_rise,
    median,
    price_rise_notification,
    unusual_receipt_notification,
)
from app.domain.receipts.prices import is_price_rise, to_usd, unit_price_usd
from app.domain.shared.currency import Currency

D = Decimal


def rise(name: str, new: str, previous: str, on: date = date(2026, 12, 2)) -> PriceRise:
    return PriceRise(name, D(new), D(previous), on)


def test_price_rise_wording():
    notification = price_rise_notification(77, "Spinneys", rise("Labneh", "4.20", "3.50"))
    # 4.20 / 3.50 = 1.2, so up 20%
    assert notification.kind is NotificationKind.PRICE_RISE
    assert notification.title == "Price up"
    assert notification.body == "Labneh at Spinneys is up 20%: $4.20, was $3.50 on 2 Dec."
    assert notification.dedup_key == "price_rise:77"
    assert notification.data == {"receipt_id": 77}


def test_price_rise_percent_is_whole_and_money_has_two_decimals():
    # 5 / 3 = 1.6667 -> up 67%
    body = price_rise_notification(1, "Shop", rise("Rice", "5", "3", date(2026, 1, 15))).body
    assert body == "Rice at Shop is up 67%: $5.00, was $3.00 on 15 Jan."


def test_ten_percent_exactly_counts_and_just_under_does_not():
    assert is_price_rise(D("3.50"), D("3.85"))  # 3.50 * 1.10 = 3.85
    assert not is_price_rise(D("3.50"), D("3.84"))
    assert not is_price_rise(D("3.50"), D("3.50"))
    assert not is_price_rise(D("3.50"), D("2.00"))  # a drop is not a rise
    assert not is_price_rise(D("0"), D("2.00"))  # nothing to compare against


def test_only_the_biggest_rise_is_chosen():
    small = rise("Milk", "12", "10")  # +20%
    big = rise("Eggs", "5", "4")  # +25%
    flat = rise("Bread", "1", "1")
    assert biggest_price_rise([small, big, flat]) is big
    assert biggest_price_rise([flat, rise("Tea", "1.05", "1")]) is None
    assert biggest_price_rise([]) is None


def test_the_first_listed_wins_a_tie():
    first, second = rise("A", "12", "10"), rise("B", "6", "5")  # both +20%
    assert biggest_price_rise([first, second]) is first


def test_unit_price_and_conversion():
    assert unit_price_usd(D("10"), D("4")) == D("2.5")
    assert unit_price_usd(D("10"), D("0")) is None
    assert unit_price_usd(D("0"), D("2")) is None
    assert to_usd(D("8950000"), Currency.LBP, D("89500")) == D("100")  # 8,950,000 / 89,500
    assert to_usd(D("12"), Currency.USD, None) == D("12")
    assert to_usd(D("8950000"), Currency.LBP, None) is None


def test_median():
    assert median([D(5), D(1), D(3)]) == D(3)
    assert median([D(10), D(20), D(30), D(40)]) == D(25)


def test_unusual_total_wording():
    # earlier 20, 30, 40 -> median 30; 180 is 6 times
    notification = unusual_receipt_notification(9, "Zaatar w Zeit", D(180), [D(20), D(30), D(40)])
    assert notification is not None
    assert notification.kind is NotificationKind.UNUSUAL_RECEIPT
    assert notification.title == "Check total"
    assert notification.body == "$180 at Zaatar w Zeit, about 6 times your usual there. Check the total?"
    assert notification.dedup_key == "unusual_receipt:9"
    assert notification.data == {"receipt_id": 9}


def test_unusual_needs_three_earlier_receipts():
    assert unusual_receipt_notification(1, "Shop", D(1000), [D(10), D(10)]) is None
    assert unusual_receipt_notification(1, "Shop", D(1000), []) is None
    assert unusual_receipt_notification(1, "Shop", D(1000), [D(10), D(10), D(10)]) is not None


def test_unusual_threshold_is_exactly_three_times_the_median():
    earlier = [D(40), D(50), D(60)]  # median 50
    assert unusual_receipt_notification(1, "Shop", D(150), earlier) is not None  # exactly 3 times
    assert unusual_receipt_notification(1, "Shop", D("149.99"), earlier) is None


def test_unusual_uses_the_median_not_the_average():
    # median 10 (the average is 340): 30 is 3 times the median, so it is unusual
    assert unusual_receipt_notification(1, "Shop", D(30), [D(10), D(10), D(1000)]) is not None
    # even number of earlier receipts: median of 10, 20, 30, 40 is 25; 74.99 is below 75
    assert unusual_receipt_notification(1, "Shop", D("74.99"), [D(10), D(20), D(30), D(40)]) is None
    assert unusual_receipt_notification(1, "Shop", D(75), [D(10), D(20), D(30), D(40)]) is not None


def test_unusual_amounts_below_ten_dollars_keep_cents_and_times_round_to_whole():
    # median 2, total 7: 3.5 times rounds to 4; total under $10 keeps cents
    body = unusual_receipt_notification(1, "Shop", D(7), [D(2), D(2), D(2)]).body
    assert body == "$7.00 at Shop, about 4 times your usual there. Check the total?"
    # total 180.40 rounds to $180; median 40: 4.51 times rounds to 5
    body = unusual_receipt_notification(1, "Shop", D("180.40"), [D(40), D(40), D(40)]).body
    assert body == "$180 at Shop, about 5 times your usual there. Check the total?"


def test_pound_totals_are_compared_in_dollars():
    earlier = [to_usd(D(x), Currency.LBP, D("89500")) for x in (2_685_000, 3_580_000, 4_475_000)]  # $30, $40, $50
    total = to_usd(D(13_425_000), Currency.LBP, D("89500"))  # $150
    assert unusual_receipt_notification(1, "Shop", total, earlier) is not None


def test_item_name_starts_with_a_capital_in_the_sentence():
    assert price_rise_notification(1, "Shop", rise("diet pepsi", "2", "1")).body.startswith("Diet pepsi at Shop")
