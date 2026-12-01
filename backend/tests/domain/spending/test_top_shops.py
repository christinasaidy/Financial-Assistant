"""The summary email's "Where you spent most": a month's shops by spending, each receipt at its own rate."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

from app.domain.shared.currency import Currency
from app.domain.spending.summary import ShopSpending, top_shops
from tests.domain.spending.test_summary import LBP, USD, receipt

RATE = Decimal(89500)


def at(id_: int, vendor: str | None, day: int, currency, total, rate=None):
    return replace(receipt(currency, total, rate=rate), id=id_, vendor_name=vendor, receipt_date=date(2026, 11, day))


def test_shops_are_added_up_in_dollars_largest_first():
    receipts = [
        at(1, "Spinneys Achrafieh", 3, USD, "40.00"),
        at(2, "spinneys  achrafieh", 9, USD, "54.60"),  # the same shop, written another way
        at(3, "Atyab Farooj", 5, LBP, "2100000", rate=Decimal(89500)),
        at(4, "Bolt", 6, LBP, "300000"),  # no saved rate: today's
        at(5, None, 7, USD, "99.00"),  # no shop name: left out
    ]
    assert top_shops(receipts, Currency.USD, RATE, 3) == [
        ShopSpending("spinneys achrafieh", 2, Decimal("94.60")),  # named as on its newest receipt, spaces tidied
        ShopSpending("Atyab Farooj", 1, Decimal("23.46")),
        ShopSpending("Bolt", 1, Decimal("3.35")),
    ]


def test_a_shop_is_named_as_on_its_newest_receipt_and_the_list_is_cut_at_the_limit():
    receipts = [at(1, "ZAATAR W ZEIT", 2, USD, "5"), at(2, "Zaatar w Zeit", 20, USD, "5"), at(3, "Bolt", 4, USD, "1")]
    assert top_shops(receipts, Currency.USD, RATE, 1) == [ShopSpending("Zaatar w Zeit", 2, Decimal("10.00"))]
