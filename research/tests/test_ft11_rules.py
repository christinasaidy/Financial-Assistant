"""The thin-rule batch's builders give the shapes the reviewed training lines already teach (their golds are the
expected strings, copied from the stored lines, not from the builders), and the batch stays out of training until her
review.

ft10_chats (which this batch builds on) rebinds functions of ft6_chats when it is imported, so the batch is imported
inside conftest's ft6_restored, which puts ft6_chats back afterwards: test_ft6_chats tests ft6's own functions
whatever runs first."""

import importlib

import pytest

from research.dataset import ft6_chats as c
from research.dataset import ft6_words as w


@pytest.fixture(scope="module")
def r(ft6_restored):
    yield importlib.import_module("research.dataset.ft11_rules")


def test_same_brand_at_two_shops_is_b3_38_5s_line(r):
    expected = ("SELECT brand, vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG(COALESCE(unit_price, line_total / "
                "quantity)), 2) AS average_price FROM purchases WHERE item_name = 'bread' AND vendor IN ('Spinneys', "
                "'Wooden Bakery') AND size_amount IS NULL AND brand IN (SELECT brand FROM purchases WHERE item_name = "
                "'bread' AND vendor IN ('Spinneys', 'Wooden Bakery') AND size_amount IS NULL GROUP BY brand HAVING "
                "COUNT(DISTINCT vendor) = 2) GROUP BY brand, vendor, currency")
    assert r.b_samebrand("bread>Spinneys,Wooden Bakery", "", "", w.user_data(38)) == expected


def test_same_brand_refuses_a_shop_the_user_never_went_to(r):
    with pytest.raises(w.DraftError):
        r.b_samebrand("bread>Spinneys,Nowhere Market", "", "", w.user_data(38))


def test_things_bought_once_carry_date_and_shop_as_m_t_159(r):
    expected = ("SELECT item_name, MIN(receipt_date) AS receipt_date, MIN(vendor) AS vendor FROM purchases GROUP BY "
                "item_name HAVING COUNT(DISTINCT receipt_id) = 1 ORDER BY receipt_date")
    assert r.b_onceitems("", "", "", None) == expected


def test_a_yes_no_question_counts_and_gives_the_last_date(r):
    sql = r.b_didbuy("cat food", w.PERIODS["tw"], "", w.user_data(12))
    assert sql.startswith("SELECT COUNT(DISTINCT receipt_id) AS times, MAX(receipt_date) AS last_date FROM purchases")
    assert "item_name = 'cat food'" in sql and "date_trunc('week', CURRENT_DATE)" in sql


def test_chats_she_has_not_seen_stay_out_of_training(r, tmp_path, monkeypatch):
    import json

    path = tmp_path / "reviewed.json"
    chats = r.read_drafts()
    monkeypatch.setattr(r, "UNREVIEWED", ("r-x10", "r-bf14"))
    r.write_reviewed(chats, path)
    kept = json.loads(path.read_text(encoding="utf-8"))
    assert "r-pv01" in kept and "r-x01" in kept and "r-x10" not in kept and "r-bf14" not in kept
    assert len(kept) == len(chats) - 2
    monkeypatch.setattr(r, "REVIEWED_BY_HER", False)
    with pytest.raises(c.DraftError):
        r.write_reviewed(chats, path)


def test_a_named_brand_at_two_shops_is_b3_39_5s_line(r):
    expected = ("SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG(COALESCE(unit_price, line_total / "
                "quantity)), 2) AS average_price FROM purchases WHERE item_name = 'light bulb' AND vendor IN "
                "('Bou Khalil', 'Happy') AND size_amount IS NULL AND brand = 'philips' GROUP BY vendor, currency, size_unit")
    assert r.b_twoshops("light bulb@philips>Happy,Bou Khalil", "", "", w.user_data(39)) == expected


def test_a_price_difference_between_shops_is_computed_in_the_query(r):
    sql = r.b_shopdiff("chocolate@milka>Happy,Rizk Market", "", "", w.user_data(16))
    assert "MIN(AVG(" in sql and "OVER (PARTITION BY currency)" in sql and "AS more_than_cheapest" in sql
    assert "vendor IN ('Happy', 'Rizk Market')" in sql and "brand = 'milka'" in sql


def test_the_average_receipt_of_a_kind_of_shop_reads_that_kinds_receipts_in_the_period(r):  # R7; slower forms timed out
    period = "receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '1 month'"
    sql = r.b_avgreceiptkind("Groceries", period, "", None)
    assert sql.startswith("SELECT currency, COUNT(*) AS receipts, ROUND(AVG(total), 2) AS average_receipt")
    # the period on the receipts, the subquery on the category only (the period inside timed out, 2026-12-10)
    assert f"FROM receipts WHERE {period} AND receipt_id IN (SELECT receipt_id FROM purchases WHERE category = "            "'Groceries') GROUP BY currency" in sql
    assert "vendor IN" not in sql
