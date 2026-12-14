"""The Trends page through the real SpendingService with an in-memory stand-in for the database (D097)."""

from contextlib import contextmanager
from datetime import date
from decimal import Decimal

from app.application.spending.spending_service import SpendingService
from tests.domain.spending.test_trends import LBP, USD, bought, receipt

D = Decimal
RATE = D(89500)
TODAY = date(2026, 12, 14)


class FakeReceipts:
    def __init__(self, receipts) -> None:
        self.receipts = receipts
        self.asked: list[tuple[date, date]] = []

    def list_confirmed_between(self, start, end):
        self.asked.append((start, end))
        return [r for r in self.receipts if r.receipt_date is not None and start <= r.receipt_date < end]


class FakeWork:
    def __init__(self, receipts) -> None:
        self.receipts = FakeReceipts(receipts)


def service_for(receipts):
    work = FakeWork(receipts)

    @contextmanager
    def uow(user_id, serialized=False):
        yield work

    return SpendingService(uow, RATE, lambda: TODAY), work


def test_trends_reads_the_six_months_and_puts_the_pieces_together():
    service, work = service_for([
        receipt(date(2026, 6, 30), USD, "999"),  # the day before the window
        receipt(date(2026, 7, 1), USD, "100"),
        receipt(date(2026, 11, 2), LBP, "8950000", rate="89500"),  # $100, all paid in lira
        receipt(date(2026, 12, 10), USD, "40"),
        bought(date(2026, 7, 5), "juice", "1.00"),
        bought(date(2026, 12, 5), "juice", "1.50"),
    ])  # fmt: skip
    result = service.trends(1)
    assert work.receipts.asked == [(date(2026, 7, 1), date(2027, 1, 1))]
    assert [m.total_usd for m in result.months] == [D("101.00"), D(0), D(0), D(0), D("100.00"), D("41.50")]
    assert result.months[4].lbp_share == D("1")
    assert result.average_usd == D("100.50")  # (101 + 100) / 2; December is partial
    assert [(r.item_name, r.percent) for r in result.price_rises] == [("Juice", 50)]


def test_trends_with_no_receipts_is_empty():
    result = service_for([])[0].trends(1)
    assert [m.total_usd for m in result.months] == [D(0)] * 6
    assert result.average_usd is None and result.price_rises == []
