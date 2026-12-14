"""What confirming and deleting a receipt do to its notifications (D093, approved 2026-12-14), through the real
ReceiptService with in-memory stand-ins for the database."""

from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from app.application.receipts.dtos import ConfirmReceiptRequest
from app.application.receipts.receipt_service import ReceiptService
from app.domain.notifications.notification import (
    NewNotification,
    receipt_failed_notification,
    receipt_ready_notification,
)
from app.domain.receipts.receipt import Receipt, ReceiptLine
from app.domain.receipts.status import ReceiptStatus
from app.domain.shared.currency import Currency
from tests.fakes import FakeReceiptExtractor, InMemoryFileStorage

D = Decimal
RATE = D("89500")


class FakeReceipts:
    def __init__(self) -> None:
        self.by_id: dict[int, Receipt] = {}
        self.next_id = 1

    def add(self, **values) -> Receipt:
        receipt = Receipt(
            **{
                "id": self.next_id,
                "status": ReceiptStatus.CONFIRMED,
                "vendor_name": "Spinneys",
                "receipt_date": date(2026, 12, 1),
                "currency": Currency.USD,
                "total": D(10),
                "primary_category_id": None,
                "file_path": None,
                "created_at": datetime(2026, 12, 1, tzinfo=UTC),
                "lbp_per_usd": RATE,
                **values,
            }
        )
        self.by_id[receipt.id] = receipt
        self.next_id += 1
        return receipt

    def get(self, receipt_id):
        return self.by_id.get(receipt_id)

    def delete(self, receipt_id):
        del self.by_id[receipt_id]

    def save_confirmed(self, receipt_id, vendor_id, receipt_date, currency, total, category, lines, rate, source):
        old = self.by_id[receipt_id]
        self.by_id[receipt_id] = replace(
            old,
            status=ReceiptStatus.CONFIRMED,
            vendor_name=self.vendor_names.get(vendor_id),
            receipt_date=receipt_date,
            currency=currency,
            total=total,
            lines=tuple(lines),
            lbp_per_usd=rate,
        )

    def earlier_confirmed_at_shop(self, receipt_id):
        this = self.by_id[receipt_id]
        if not this.vendor_name or this.receipt_date is None:
            return []
        found = [
            r
            for r in self.by_id.values()
            if r.status is ReceiptStatus.CONFIRMED
            and r.id != receipt_id
            and r.vendor_name == this.vendor_name
            and r.receipt_date is not None
            and (r.receipt_date, r.id) < (this.receipt_date, this.id)
        ]
        return sorted(found, key=lambda r: (r.receipt_date, r.id), reverse=True)


class FakeVendors:
    def __init__(self, receipts: FakeReceipts) -> None:
        self.ids: dict[str, int] = {}
        receipts.vendor_names = {}
        self._names = receipts.vendor_names

    def find_or_create(self, name):
        if name not in self.ids:
            self.ids[name] = len(self.ids) + 1
            self._names[self.ids[name]] = name
        return self.ids[name]


class FakeCategories:
    def list_all(self):
        return []


class FakeNotifications:
    def __init__(self) -> None:
        self.sent: list[NewNotification] = []

    def add(self, notification):
        if any(n.dedup_key == notification.dedup_key for n in self.sent):
            return False
        self.sent.append(notification)
        return True

    def remove(self, dedup_keys):
        before = len(self.sent)
        self.sent = [n for n in self.sent if n.dedup_key not in dedup_keys]
        return before - len(self.sent)

    def kinds(self):
        return [n.kind.value for n in self.sent]


class FakeWork:
    def __init__(self) -> None:
        self.receipts = FakeReceipts()
        self.vendors = FakeVendors(self.receipts)
        self.categories = FakeCategories()
        self.notifications = FakeNotifications()


class NoAlerts:
    def check(self, work) -> None:
        pass


@pytest.fixture
def work() -> FakeWork:
    return FakeWork()


@pytest.fixture
def service(work) -> ReceiptService:
    @contextmanager
    def uow(user_id, serialized=False):
        yield work

    return ReceiptService(uow, InMemoryFileStorage(), FakeReceiptExtractor(), RATE, NoAlerts())


def line(name: str, total: str, quantity: str = "1", description: str | None = None) -> ReceiptLine:
    return ReceiptLine(description or name.upper(), D(total), D(quantity), normalized_name=name)


def history(work: FakeWork, on: date, *lines: ReceiptLine, shop: str = "Spinneys", total: str | None = None, **more):
    """An earlier confirmed receipt."""
    amount = total or str(sum(item.line_total for item in lines))
    work.vendors.find_or_create(shop)
    return work.receipts.add(receipt_date=on, vendor_name=shop, lines=tuple(lines), total=D(amount), **more)


def draft(work: FakeWork, status: ReceiptStatus = ReceiptStatus.NEEDS_REVIEW) -> Receipt:
    receipt = work.receipts.add(status=status, vendor_name=None, receipt_date=None, currency=None, total=None, lbp_per_usd=None)
    work.notifications.add(receipt_ready_notification(receipt.id, "Spinneys"))
    work.notifications.add(receipt_failed_notification(receipt.id, date(2026, 12, 1)))
    return receipt


def confirm(service, receipt, *lines: ReceiptLine, shop="Spinneys", on=date(2026, 12, 10), total=None, currency="USD"):
    amount = D(total) if total is not None else sum((item.line_total for item in lines), D(0))
    return service.confirm(1, receipt.id, ConfirmReceiptRequest(shop, on, currency, amount, None, lines))


# --- Task 6: handled receipts leave the bell ---


def test_confirming_clears_ready_and_failed_notifications(service, work):
    receipt = draft(work)
    other = draft(work)  # another receipt's notifications stay
    confirm(service, receipt, line("labneh", "3"))
    assert [n.dedup_key for n in work.notifications.sent] == [
        f"receipt_ready:{other.id}",
        f"receipt_failed:{other.id}",
    ]


def test_failed_receipt_entered_by_hand_clears_its_failure(service, work):
    receipt = draft(work, ReceiptStatus.FAILED)
    confirm(service, receipt, line("labneh", "3"))
    assert work.notifications.sent == []


def test_deleting_clears_ready_and_failed_notifications(service, work):
    receipt = draft(work, ReceiptStatus.FAILED)
    service.delete(1, receipt.id)
    assert work.notifications.sent == []
    assert receipt.id not in work.receipts.by_id


# --- Task 7: price up ---


def test_price_rise_is_sent_once_for_the_biggest_rise(service, work):
    history(work, date(2026, 12, 2), line("labneh", "3.50"), line("milk", "10", "2"))  # labneh 3.50, milk 5.00 each
    receipt = draft(work)
    # labneh 4.20 (+20%), milk 2 x 6.50 = 13 (+30%), eggs new
    confirm(service, receipt, line("labneh", "4.20"), line("milk", "13", "2"), line("eggs", "5"))
    rises = [n for n in work.notifications.sent if n.kind.value == "price_rise"]
    assert len(rises) == 1
    assert rises[0].body == "Milk at Spinneys is up 30%: $6.50, was $5.00 on 2 Dec."
    assert rises[0].data == {"receipt_id": receipt.id}
    assert rises[0].dedup_key == f"price_rise:{receipt.id}"


def test_uses_the_most_recent_earlier_purchase_of_the_item(service, work):
    history(work, date(2026, 11, 1), line("labneh", "2"))
    history(work, date(2026, 12, 2), line("labneh", "4"))
    confirm(service, draft(work), line("labneh", "4.20"))  # +5% on the latest, +110% on the older one
    assert "price_rise" not in work.notifications.kinds()


def test_item_matches_by_the_same_words_in_any_order(service, work):
    history(work, date(2026, 12, 2), line("diet pepsi", "1"))
    confirm(service, draft(work), line("Pepsi Diet", "1.50"))
    rises = [n for n in work.notifications.sent if n.kind.value == "price_rise"]
    assert [n.body for n in rises] == ["Pepsi diet at Spinneys is up 50%: $1.50, was $1.00 on 2 Dec."]


def test_no_price_rise_under_ten_percent(service, work):
    history(work, date(2026, 12, 2), line("labneh", "3.50"))
    confirm(service, draft(work), line("labneh", "3.84"))
    assert "price_rise" not in work.notifications.kinds()


def test_exactly_ten_percent_is_sent(service, work):
    history(work, date(2026, 12, 2), line("labneh", "3.50"))
    confirm(service, draft(work), line("labneh", "3.85"))
    assert "price_rise" in work.notifications.kinds()


def test_no_earlier_purchase_means_no_price_rise(service, work):
    history(work, date(2026, 12, 2), line("bread", "1"))  # same shop, other item
    history(work, date(2026, 12, 2), line("labneh", "1"), shop="Carrefour")  # same item, other shop
    confirm(service, draft(work), line("labneh", "9"))
    assert work.notifications.kinds() == []


def test_a_later_dated_receipt_is_not_an_earlier_purchase(service, work):
    history(work, date(2026, 12, 20), line("labneh", "1"))
    confirm(service, draft(work), line("labneh", "9"), on=date(2026, 12, 10))
    assert work.notifications.kinds() == []


def test_correcting_a_confirmed_receipt_sends_nothing(service, work):
    history(work, date(2026, 12, 2), line("labneh", "3.50"))
    receipt = draft(work)
    confirm(service, receipt, line("labneh", "3.50"))
    assert work.notifications.kinds() == []
    confirm(service, receipt, line("labneh", "9"), total="90")  # a correction: nothing is checked again
    assert work.notifications.kinds() == []


def test_price_rise_compares_pound_receipts_in_dollars_at_their_own_rate(service, work):
    # earlier: 300,000 LBP at 100,000 = $3.00; now $3.60 at 90,000 = 324,000 LBP (+20%)
    history(work, date(2026, 12, 2), line("labneh", "300000"), currency=Currency.LBP, lbp_per_usd=D("100000"))
    request = ConfirmReceiptRequest(
        "Spinneys", date(2026, 12, 10), "LBP", D("324000"), None, [line("labneh", "324000")], lbp_per_usd=D("90000")
    )
    service.confirm(1, draft(work).id, request)
    rises = [n for n in work.notifications.sent if n.kind.value == "price_rise"]
    assert [n.body for n in rises] == ["Labneh at Spinneys is up 20%: $3.60, was $3.00 on 2 Dec."]


def test_a_check_that_cannot_be_made_sends_nothing_and_does_not_fail_the_confirmation(service, work):
    # an earlier pound receipt with no saved rate cannot be converted: it is skipped, the confirmation still works
    history(work, date(2026, 12, 2), line("labneh", "300000"), currency=Currency.LBP, lbp_per_usd=None)
    view = confirm(service, draft(work), line("labneh", "9"))
    assert view.receipt.status is ReceiptStatus.CONFIRMED
    assert work.notifications.kinds() == []


def test_a_receipt_without_a_shop_is_not_checked(service, work):
    history(work, date(2026, 12, 2), line("labneh", "1"))
    view = service.confirm(1, draft(work).id, ConfirmReceiptRequest(None, date(2026, 12, 10), "USD", D(9), None, [line("labneh", "9")]))
    assert view.receipt.status is ReceiptStatus.CONFIRMED
    assert work.notifications.kinds() == []


# --- Task 9: unusual total ---


def earlier_totals(work, *totals: str, shop="Zaatar w Zeit"):
    for index, total in enumerate(totals, start=1):
        history(work, date(2026, 11, index), line(f"meal {index}", total), shop=shop)


def test_unusual_total_is_sent_at_three_times_the_median(service, work):
    earlier_totals(work, "40", "50", "60")  # median 50
    confirm(service, draft(work), line("feast", "150"), shop="Zaatar w Zeit")
    unusual = [n for n in work.notifications.sent if n.kind.value == "unusual_receipt"]
    assert [n.body for n in unusual] == ["$150 at Zaatar w Zeit, about 3 times your usual there. Check the total?"]
    assert unusual[0].data["receipt_id"] in work.receipts.by_id


def test_unusual_total_below_three_times_is_not_sent(service, work):
    earlier_totals(work, "40", "50", "60")
    confirm(service, draft(work), line("feast", "149.99"), shop="Zaatar w Zeit")
    assert work.notifications.kinds() == []


def test_unusual_total_needs_three_earlier_receipts(service, work):
    earlier_totals(work, "10", "10")
    confirm(service, draft(work), line("feast", "500"), shop="Zaatar w Zeit")
    assert work.notifications.kinds() == []


def test_unusual_total_ignores_other_shops_and_later_receipts(service, work):
    earlier_totals(work, "10", "10", shop="Zaatar w Zeit")
    earlier_totals(work, "10", shop="Spinneys")
    history(work, date(2026, 12, 25), line("x", "10"), shop="Zaatar w Zeit")  # after this receipt
    confirm(service, draft(work), line("feast", "500"), shop="Zaatar w Zeit")
    assert work.notifications.kinds() == []


def test_unusual_total_compares_pound_receipts_in_dollars(service, work):
    for index, usd in enumerate((30, 40, 50), start=1):  # 2,685,000 / 3,580,000 / 4,475,000 LBP at 89,500
        history(
            work, date(2026, 11, index), line("meal", str(usd * 89500)), shop="Zaatar w Zeit",
            currency=Currency.LBP, total=D(usd * 89500),
        )
    confirm(service, draft(work), line("feast", "13425000"), shop="Zaatar w Zeit", currency="LBP")  # $150
    unusual = [n for n in work.notifications.sent if n.kind.value == "unusual_receipt"]
    assert [n.body for n in unusual] == ["$150 at Zaatar w Zeit, about 4 times your usual there. Check the total?"]


def test_correcting_does_not_send_unusual_total(service, work):
    earlier_totals(work, "40", "50", "60")
    receipt = draft(work)
    confirm(service, receipt, line("feast", "50"), shop="Zaatar w Zeit")
    confirm(service, receipt, line("feast", "500"), shop="Zaatar w Zeit")
    assert work.notifications.kinds() == []
