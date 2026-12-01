"""The monthly summary email (look E1): what it says, in HTML and plain text, from figures given to it."""

from datetime import date
from decimal import Decimal

from app.domain.email.month_summary import (
    OTHER_INK,
    RED,
    BudgetLine,
    CategoryLine,
    ComingPayment,
    MonthSummary,
    ShopLine,
    category_ink,
    money,
    render,
)
from app.domain.shared.currency import Currency


def november(**changes) -> MonthSummary:
    values = {
        "first_name": "Christina",
        "month": date(2026, 11, 1),
        "total_usd": Decimal("428.13"),
        "paid_usd": Decimal("357.18"),
        "paid_lbp": Decimal(6350000),
        "lbp_per_usd": Decimal(89500),
        "receipt_count": 23,
        "previous_total_usd": Decimal("466.33"),
        "budgets": (
            BudgetLine("Groceries", Currency.USD, Decimal(200), Decimal("182.25")),
            BudgetLine("Dining", Currency.USD, Decimal(80), Decimal("96.40")),
        ),
        "other_categories": (CategoryLine("Shopping", Decimal("64.00")), CategoryLine("Pets", Decimal("12.00"))),
        "shops": (ShopLine("Spinneys Achrafieh", 3, Decimal("94.60")), ShopLine("Bolt", 1, Decimal("4.50"))),
        "coming_up": (ComingPayment("Netflix", date(2026, 12, 3), Decimal("9.99"), Currency.USD),
                      ComingPayment("Generator", date(2026, 12, 5), Decimal(800000), Currency.LBP)),
    }  # fmt: skip
    return MonthSummary(**(values | changes))


def test_the_subject_names_the_month_and_its_total():
    assert render(november()).subject == "Your November on Fatourati: $428.13"


def test_the_invoice_shows_the_total_the_currencies_and_the_change_from_the_month_before():
    html = render(november()).html
    assert "Billed to Christina" in html
    assert "$428.13" in html
    assert "$357.18 + 6,350,000 LBP · 89,500" in html  # Home's fine print
    assert "23 receipts" in html
    assert "−$38.20 vs October" in html


def test_a_budget_shows_its_limit_and_spending_and_over_budget_is_red():
    html = render(november()).html
    assert "$182.25" in html and "$17.75 left" in html
    assert "$16.40 over" in html
    assert f'color:{RED};white-space:nowrap">$96.40' in html


def test_shops_and_coming_payments_are_listed_in_their_currency():
    html = render(november()).html
    assert "Spinneys Achrafieh" in html and "3 receipts" in html and "1 receipt<" in html
    assert "3 Dec" in html and "$9.99" in html
    assert "800,000 LBP" in html


def test_names_from_the_user_s_data_are_escaped():
    html = render(november(shops=(ShopLine("<b>Bob's</b> & Co", 1, Decimal(5)),))).html
    assert "&lt;b&gt;Bob&#x27;s&lt;/b&gt; &amp; Co" in html
    assert "<b>Bob" not in html


def test_without_budgets_the_categories_are_the_only_list_and_without_a_month_before_there_is_no_change():
    html = render(november(budgets=(), previous_total_usd=None)).html
    assert "By category" in html and "Everything else" not in html and "Budgets" not in html
    assert " vs " not in html


def test_without_a_first_name_it_does_not_bill_anyone():
    assert "Billed to" not in render(november(first_name=None)).html


def test_one_currency_alone_has_no_rate_in_the_fine_print():
    html = render(november(paid_lbp=Decimal(0), total_usd=Decimal("357.18"))).html
    assert "$357.18 + " not in html and "· 89,500" not in html


def test_the_plain_text_version_says_the_same():
    text = render(november()).text
    assert "Total: $428.13 (23 receipts)" in text
    assert "Dining: $96.40 of $80.00 ($16.40 over)" in text
    assert "Netflix, 3 Dec: $9.99" in text


def test_money_is_written_like_a_receipt():
    assert money(Decimal(200)) == "$200.00"
    assert money(Decimal("-38.2")) == "−$38.20"
    assert money(Decimal("6350000.4"), Currency.LBP) == "6,350,000 LBP"


def test_category_inks_are_the_app_s():
    assert category_ink("Groceries") == "#1D6B3F"
    assert category_ink("Uncategorized") == OTHER_INK and category_ink(None) == OTHER_INK
    # A user's own category gets the same ink as in the app (computed with the app's categoryInk, 2026-12-01).
    assert category_ink("Pets") == "#0E6E73"
    assert category_ink("Gym  stuff") == "#6A3D9A"
