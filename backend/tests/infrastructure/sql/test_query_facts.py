"""Reading what a query filters on, for the meaning checks (2026-11-25). Nothing here runs SQL."""

from datetime import date

import pytest

from app.domain.assistant.checks import Money, NameFilter
from app.infrastructure.sql.query_facts import read_facts

TODAY = date(2026, 11, 18)
THIS_MONTH = ("receipt_date >= date_trunc('month', CURRENT_DATE) "
              "AND receipt_date < date_trunc('month', CURRENT_DATE) + INTERVAL '1 month'")  # fmt: skip


def test_names_kept_are_read_and_names_left_out_are_not():
    facts = read_facts(
        "SELECT vendor, SUM(amount) FROM category_spending WHERE item_name IN ('rice', 'bread') AND vendor = 'Spinneys' "
        "AND category NOT IN ('Utilities', 'Tax, discounts & rounding') AND vendor <> 'Anghami' "
        "AND NOT (category = 'Dining') GROUP BY vendor", TODAY)  # fmt: skip
    assert facts.names == (NameFilter("item_name", "rice"), NameFilter("item_name", "bread"),
                           NameFilter("vendor", "Spinneys"))  # fmt: skip


def test_names_in_a_filter_count():
    facts = read_facts("SELECT 100.0 * SUM(amount_usd) FILTER (WHERE category = 'Dining') / SUM(amount_usd) "
                       "FROM category_spending", TODAY)  # fmt: skip
    assert facts.names == (NameFilter("category", "Dining"),)


@pytest.mark.parametrize("where, period", [
    (THIS_MONTH, (date(2026, 11, 1), date(2026, 11, 30))),
    ("receipt_date >= '2026-10-01' AND receipt_date < '2026-11-01'", (date(2026, 10, 1), date(2026, 10, 31))),
    ("receipt_date = CURRENT_DATE - 1", (date(2026, 11, 17), date(2026, 11, 17))),
    ("receipt_date >= date_trunc('year', CURRENT_DATE) - INTERVAL '1 year' AND receipt_date < date_trunc('year', "
     "CURRENT_DATE)", (date(2025, 1, 1), date(2025, 12, 31))),
])  # fmt: skip
def test_the_period_is_read_with_todays_date(where, period):
    facts = read_facts(f"SELECT SUM(total) FROM receipts WHERE {where}", TODAY)
    assert facts.dated and facts.period == period


def test_no_date_condition_is_no_period():
    facts = read_facts("SELECT SUM(total) FROM receipts WHERE vendor = 'Spinneys'", TODAY)
    assert not facts.dated and facts.period is None


@pytest.mark.parametrize("sql", [
    "SELECT SUM(total) FROM receipts WHERE receipt_date >= '2026-08-01' AND receipt_date < '2026-09-01' "
    "OR receipt_date >= '2026-11-01'",  # two periods
    "SELECT SUM(total) FROM receipts WHERE EXTRACT(ISODOW FROM receipt_date) IN (6, 7)",
])  # fmt: skip
def test_a_period_that_cannot_be_read_is_only_dated(sql):
    facts = read_facts(sql, TODAY)
    assert facts.dated and facts.period is None


def test_a_date_only_in_a_subquerys_order_is_no_period():
    facts = read_facts("SELECT item_name FROM purchases WHERE receipt_id = (SELECT receipt_id FROM receipts WHERE "
                       "vendor = 'Pharmacie Mazloum' ORDER BY receipt_date DESC LIMIT 1)", TODAY)  # fmt: skip
    assert not facts.dated


@pytest.mark.parametrize("select, money", [
    ("currency, SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd", Money.BOTH),
    ("SUM(total_usd) AS total_spent_usd", Money.USD),
    ("SUM(total_lbp) AS total_spent_lbp", Money.LBP),
    ("COUNT(DISTINCT receipt_id) AS visits", Money.NONE),
])  # fmt: skip
def test_the_money_returned(select, money):
    assert read_facts(f"SELECT {select} FROM receipts WHERE {THIS_MONTH}", TODAY).money is money


def test_receipts_paid_in_lira_are_a_currency_filter():
    facts = read_facts(f"SELECT SUM(total) FROM receipts WHERE currency = 'LBP' AND {THIS_MONTH}", TODAY)
    assert facts.currency == "LBP"


def test_the_latest_purchase():
    assert read_facts("SELECT receipt_date, vendor FROM purchases WHERE item_name = 'soda' "
                      "ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1", TODAY).latest  # fmt: skip
    assert not read_facts("SELECT vendor, COUNT(*) AS n FROM receipts GROUP BY vendor ORDER BY n DESC LIMIT 1",
                          TODAY).latest  # fmt: skip


@pytest.mark.parametrize("sql, shape", [
    ("SELECT receipt_date, item_name, currency, line_total FROM purchases WHERE vendor = 'ABC' ORDER BY receipt_date",
     "list"),
    ("SELECT currency, SUM(total) AS total_spent FROM receipts WHERE vendor = 'ABC' GROUP BY currency", "total"),
    ("SELECT vendor, COUNT(*) AS visits FROM receipts GROUP BY vendor", "total"),
    ("SELECT item_name, SUM(line_total) AS spent FROM purchases GROUP BY item_name", "other"),  # per item
    ("SELECT receipt_date, vendor FROM receipts ORDER BY receipt_date DESC LIMIT 1", "other"),
])  # fmt: skip
def test_the_shape_of_a_query(sql, shape):  # C1, 2026-11-25: "keep the list"
    assert read_facts(sql, TODAY).shape == shape
