"""The ft12 gap batch: a brand named alone is filtered on the brand only (her ruling of 2026-11-29), in every price
builder; the expected SQL is the 25 fixed training lines' own (audit_sql_fixes A24), written out by hand. The batch
stays out of training until her review.

ft10_chats rebinds functions of ft6_chats when it is imported, so the batch is imported inside conftest's ft6_restored
(see test_ft11_rules)."""

import importlib

import pytest

from research.dataset import ft6_chats as c
from research.dataset import ft6_words as w

PER_100 = "ROUND(AVG(COALESCE(unit_price, line_total / quantity) / size_amount * 100), 2) AS average_price_per_100"


@pytest.fixture(scope="module")
def g(ft6_restored):
    yield importlib.import_module("research.dataset.ft12_gaps")


def test_a_brand_alone_compares_two_shops_on_the_brand_only(g):
    rules = importlib.import_module("research.dataset.ft11_rules")
    # user 16 buys Milka chocolate only (A24's r-x03 line, its target after the fix)
    assert rules.b_twoshops("#milka>Happy,Rizk Market", "", "", w.user_data(16)) == (
        f"SELECT vendor, currency, COUNT(*) AS purchase_count, {PER_100} FROM purchases WHERE brand = 'milka' AND "
        "vendor IN ('Happy', 'Rizk Market') AND size_unit IN ('g', 'ml') GROUP BY vendor, currency, size_unit")
    # the item said too keeps both, as before
    assert "item_name = 'chocolate'" in rules.b_twoshops("chocolate@milka>Happy,Rizk Market", "", "", w.user_data(16))


def test_a_brand_alone_in_the_price_history_and_the_last_price(g):
    data = w.user_data(41)  # Indomie noodles, bought 4 times
    history = w.b_history("#indomie", "", "", data)
    assert "item_name" not in history and history.count("brand = 'indomie'") == 2  # the rows and the latest currency
    assert w.b_latest("#indomie", "", "", data) == (
        "SELECT receipt_date, vendor, currency, COALESCE(unit_price, line_total / quantity) AS price, size_amount, "
        "size_unit FROM purchases WHERE brand = 'indomie' ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")


def test_a_brand_the_user_never_bought_or_one_of_two_sizes_is_refused(g):
    with pytest.raises(w.DraftError, match="no item of the brand"):
        w._item_filter("#ajax", w.user_data(41))
    with pytest.raises(w.DraftError, match="more than one size unit"):  # user 2's Candia: labneh (g) and milk (ml)
        w._unit("#candia", w.user_data(2))


def test_the_biggest_receipt_with_a_category_in_it(g):
    # the period filters the receipts, the subquery only the category: with the period inside the subquery the app's
    # statement timeout cancelled the query every time (g-r01, 2026-12-10)
    assert g.b_biggestcat("Groceries", w.PERIODS["tm"], "", w.user_data(4)) == (
        "SELECT receipt_date, vendor, currency, total, total_usd FROM receipts WHERE " + w.PERIODS["tm"] + " AND "
        "receipt_id IN (SELECT receipt_id FROM category_spending WHERE category = 'Groceries') "
        "ORDER BY total_usd DESC LIMIT 1")


def test_the_batch_waits_for_her_review(g, tmp_path):
    with pytest.raises(c.DraftError, match="waits for her review"):
        g.write_reviewed([], tmp_path / "reviewed.json")
