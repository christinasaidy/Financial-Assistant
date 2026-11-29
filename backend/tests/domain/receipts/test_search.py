"""The Receipts tab's search rules (2026-11-29): which receipts and items match, what they add up to, and the
"did you mean" offer. Christina's own receipts are the examples: TEREA Oasis saved as the item tobacco."""

from datetime import date, datetime
from decimal import Decimal

from app.domain.receipts.receipt import Receipt, ReceiptLine
from app.domain.receipts.search import SearchHit, find, search_words, suggestion, total_usd
from app.domain.receipts.status import ReceiptStatus
from app.domain.shared.currency import Currency

GROCERIES, DINING, HEALTH = 1, 2, 3
CATEGORIES = {GROCERIES: "Groceries", DINING: "Eating out", HEALTH: "Health"}


def receipt(id_, vendor, total, lines=(), currency=Currency.USD, category=GROCERIES, rate=Decimal(89500)):
    return Receipt(id=id_, status=ReceiptStatus.CONFIRMED, vendor_name=vendor, receipt_date=date(2026, 11, id_),
                   currency=currency, total=Decimal(total), primary_category_id=category, file_path=None,
                   created_at=datetime(2026, 11, id_), lines=tuple(lines), lbp_per_usd=rate)  # fmt: skip


def line(description, amount, name=None, brand=None, category=None):
    return ReceiptLine(description=description, line_total=Decimal(amount), normalized_name=name, brand=brand,
                       category_id=category)  # fmt: skip


TEREA = line("TEREA Oasis", "3.02", "tobacco", "terea")
WATER = line("* RIM Sparklin Water 0.33 L", "0.55", "water", "rim")
LABNEH = line("LABNEH 1KG", "6.20", "labneh")
PANADOL = line("PANADOL EXTRA", "4.10", "paracetamol", "panadol", category=HEALTH)
FOODIES = receipt(29, "New Foodies", "3.57", [TEREA, WATER])
SPINNEYS = receipt(18, "Spinneys Achrafieh", "38.40", [LABNEH, PANADOL, line("KHOBZ", "1.10", "bread")])
BARBAR = receipt(12, "Barbar Hamra", "450000", [line("FALAFEL", "450000", "falafel")], Currency.LBP, DINING)
ALL = [FOODIES, SPINNEYS, BARBAR]


def found(query):
    return [(hit.receipt.vendor_name, [item.description for item in hit.lines]) for hit in find(ALL, search_words(query), CATEGORIES)]  # fmt: skip


def test_an_item_matches_by_its_printed_name_generic_name_or_brand():
    assert found("terea") == [("New Foodies", ["TEREA Oasis"])]
    assert found("TOBACCO") == [("New Foodies", ["TEREA Oasis"])]
    assert found("rim water") == [("New Foodies", ["* RIM Sparklin Water 0.33 L"])]  # both words, one item
    assert found("labneh") == [("Spinneys Achrafieh", ["LABNEH 1KG"])]


def test_a_shop_or_category_matches_the_whole_receipt():
    assert found("spinneys") == [("Spinneys Achrafieh", [])]
    assert found("eating out") == [("Barbar Hamra", [])]
    assert found("groceries") == [("New Foodies", []), ("Spinneys Achrafieh", [])]


def test_an_items_own_category_matches_that_item():
    assert found("health") == [("Spinneys Achrafieh", ["PANADOL EXTRA"])]


def test_shop_words_narrow_and_item_words_pick_the_items():
    assert found("spinneys labneh") == [("Spinneys Achrafieh", ["LABNEH 1KG"])]
    assert found("foodies labneh") == []  # no labneh at New Foodies
    assert found("terea labneh") == []  # no one item is both


def test_every_word_must_match_and_case_and_repeats_do_not_count():
    assert search_words("  Rim  WATER rim ") == ("rim", "water")
    assert found("water heater") == []
    assert found("") == []


def test_the_total_is_the_matching_items_or_whole_receipts_in_dollars():
    hits = find(ALL, search_words("terea"), CATEGORIES)
    assert hits[0].amount == Decimal("3.02")
    assert total_usd(hits, Decimal(89500)) == Decimal("3.02")
    shop = find(ALL, search_words("spinneys"), CATEGORIES)
    assert shop[0].amount == Decimal("38.40")
    # Pounds at the receipt's own rate: 450,000 LBP at 90,000 is $5.00, not $5.03 at today's 89,500.
    barbar = SearchHit(receipt(12, "Barbar Hamra", "450000", currency=Currency.LBP, rate=Decimal(90000)), ())
    assert total_usd([*shop, barbar], Decimal(89500)) == Decimal("43.40")


def test_a_close_name_is_offered_for_a_misspelling():
    names = ["New Foodies", "Spinneys Achrafieh", "tobacco", "water", "labneh", "terea", "rim", "Groceries"]
    assert suggestion("terrea", names) == "terea"
    assert suggestion("spineys", names) == "Spinneys"  # one word of a longer shop name
    assert suggestion("labne", names) == "labneh"
    assert suggestion("pizza", names) is None  # nothing close
    assert suggestion("rym", names) is None  # too short to guess
    assert suggestion("terea", names) is None  # the same name is not a suggestion
