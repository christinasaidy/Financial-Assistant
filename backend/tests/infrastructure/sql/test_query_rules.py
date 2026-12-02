"""The answering rules (exact names, the date) and the sources query. Decisions approved by the user on 2026-11-03;
do not change an expected value to make a test pass. Nothing here runs SQL: the integration tests do."""

import re
from datetime import date

import pytest

from app.domain.assistant.errors import QueryRejected
from app.domain.assistant.prompt import Gender, UserNames
from app.infrastructure.sql.query_rules import SqlGlotQueryRules
from app.infrastructure.sql.sql_guard import SqlGlotGuard

TODAY = date(2026, 11, 3)
NAMES = UserNames(items=["laban", "water", "water heater", "bread"], vendors=["Spinneys", "Carrefour"],
                  categories=["Groceries", "Dining", "Uncategorized", "Tax, discounts & rounding"],
                  brands=["taanayel", "brazilian", "almarai"])  # fmt: skip
rules = SqlGlotQueryRules()
guard = SqlGlotGuard()


def prepared(sql: str) -> str:
    return rules.prepare(guard.check(sql), NAMES, TODAY)


# --- The date (round 1, Q10) ---


def test_current_date_becomes_the_given_date():
    sql = prepared("SELECT SUM(total) FROM receipts WHERE receipt_date >= date_trunc('month', CURRENT_DATE)")
    assert sql == (
        "SELECT SUM(total) FROM receipts WHERE receipt_date >= DATE_TRUNC('MONTH', CAST('2026-11-03' AS DATE))"
    )


def test_the_date_used_is_the_one_given_not_the_computers_clock():
    sql = guard.check("SELECT COUNT(*) FROM receipts WHERE receipt_date = CURRENT_DATE")
    assert rules.prepare(sql, NAMES, date(2025, 1, 31)).endswith("receipt_date = CAST('2025-01-31' AS DATE)")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT now()",
        "SELECT CURRENT_TIMESTAMP",
        "SELECT COUNT(*) FROM receipts WHERE receipt_date = 'today'::date",
        "SELECT COUNT(*) FROM receipts WHERE receipt_date = DATE 'yesterday'",
        "SELECT COUNT(*) FROM receipts WHERE receipt_date < CAST('now' AS date)",
    ],
)
def test_reading_the_clock_any_other_way_is_refused(sql):
    with pytest.raises(QueryRejected, match="CURRENT_DATE"):
        prepared(sql)


def test_a_literal_date_is_left_alone():
    sql = "SELECT COUNT(*) FROM receipts WHERE receipt_date >= CAST('2026-09-01' AS DATE)"
    assert prepared(sql) == sql


# --- Exact names (round 1, Q8; round 2, Q6; examples Q6) ---


@pytest.mark.parametrize(
    ("sql", "column"),
    [
        ("SELECT SUM(line_total) FROM purchases WHERE item_name ILIKE '%water%'", "item_name"),  # E14
        ("SELECT SUM(line_total) FROM purchases WHERE item LIKE '%WATER%'", "item_name"),
        ("SELECT SUM(line_total) FROM purchases p WHERE lower(p.item_name) LIKE 'wat%'", "item_name"),
        ("SELECT SUM(total) FROM receipts WHERE vendor ILIKE '%spin%'", "vendor"),
        ("SELECT SUM(amount) FROM category_spending WHERE category LIKE 'Groc%'", "category"),
        ("SELECT SUM(line_total) FROM purchases WHERE item_name NOT ILIKE '%heater%'", "item_name"),
    ],
)
def test_loose_matching_on_names_is_refused(sql, column):
    with pytest.raises(QueryRejected, match=f"use {column} = '<name>' with a name from the list"):
        prepared(sql)


def test_the_e14_message_is_the_approved_one():
    with pytest.raises(QueryRejected) as refused:
        prepared("SELECT SUM(line_total) FROM purchases WHERE item_name ILIKE '%water%'")
    assert str(refused.value) == "Item names must match exactly: use item_name = '<name>' with a name from the list"


@pytest.mark.parametrize(
    ("sql", "message"),
    [
        ("SELECT SUM(line_total) FROM purchases WHERE item_name = 'milk'", "'milk' is not one of the user's items"),
        ("SELECT SUM(line_total) FROM purchases WHERE item_name = 'manakish'", "'manakish' is not one of the user's"),
        ("SELECT SUM(total) FROM receipts WHERE vendor = 'spinneys'", "'spinneys' is not one of the user's vendors"),
        ("SELECT SUM(total) FROM receipts WHERE vendor IN ('Spinneys', 'Abou Ali')", "'Abou Ali' is not one"),
        ("SELECT SUM(amount) FROM category_spending WHERE category = 'Restaurants'", "'Restaurants' is not one"),
        ("SELECT SUM(amount) FROM category_spending WHERE 'Food' = category", "'Food' is not one"),
        ("SELECT SUM(CASE WHEN item_name = 'milk' THEN line_total END) FROM purchases", "'milk' is not one"),
    ],
)
def test_names_the_user_does_not_have_are_refused(sql, message):
    with pytest.raises(QueryRejected, match=message):
        prepared(sql)


@pytest.mark.parametrize(
    ("sql", "message"),
    [
        ("SELECT SUM(line_total) FROM purchases WHERE brand = 'barilla'", "'barilla' is not one of the user's brands"),
        ("SELECT SUM(line_total) FROM purchases WHERE brand = 'Almarai'", "'Almarai' is not one of the user's brands"),
        ("SELECT SUM(line_total) FROM purchases WHERE brand IN ('taanayel', 'barilla')",
         "'barilla' is not one of the user's brands"),
        ("SELECT SUM(line_total) FROM purchases WHERE brand <> 'barilla'", "'barilla' is not one of the user's brands"),
        ("SELECT SUM(line_total) FROM purchases WHERE brand ILIKE '%almar%'",
         "Brand names must match exactly: use brand = '<name>' with a name from the list"),
        ("SELECT SUM(line_total) FROM purchases WHERE lower(brand) = 'almarai'", "Compare brand with a name exactly"),
    ],
)
def test_a_brand_the_user_does_not_have_is_refused_like_the_other_names(sql, message):  # 2026-11-30
    with pytest.raises(QueryRejected, match=message):
        prepared(sql)


def test_a_user_with_no_brands_is_refused_every_brand_and_keeps_every_other_query():
    none = UserNames(items=["bread"], vendors=["Spinneys"], categories=["Groceries"])  # brands=()
    with pytest.raises(QueryRejected, match="'taanayel' is not one of the user's brands"):
        rules.prepare(guard.check("SELECT SUM(line_total) FROM purchases WHERE brand = 'taanayel'"), none, TODAY)
    rules.prepare(guard.check("SELECT SUM(line_total) FROM purchases WHERE item_name = 'bread'"), none, TODAY)
    rules.prepare(guard.check("SELECT brand, SUM(line_total) FROM purchases WHERE brand IS NOT NULL GROUP BY brand"),
                  none, TODAY)  # fmt: skip


def test_names_wrapped_in_a_function_are_refused():
    with pytest.raises(QueryRejected, match="without functions"):
        prepared("SELECT SUM(total) FROM receipts WHERE lower(vendor) = 'spinneys'")


def test_counting_shops_is_not_comparing_a_name():  # found 2026-11-15 with the approved "same brand" example
    prepared("SELECT brand FROM purchases WHERE item_name = 'bread' GROUP BY brand HAVING COUNT(DISTINCT vendor) = 2")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT SUM(line_total) FROM purchases WHERE item_name = 'water'",  # E7: not the water heater
        "SELECT SUM(line_total) FROM purchases WHERE item_name = 'water heater'",
        "SELECT SUM(line_total) FROM purchases WHERE item_name IN ('laban', 'bread') AND vendor <> 'Carrefour'",
        "SELECT SUM(amount) FROM category_spending WHERE category = 'Tax, discounts & rounding'",
        "SELECT SUM(amount) FROM category_spending WHERE category = 'Uncategorized'",
        "SELECT SUM(line_total) FROM purchases WHERE brand = 'taanayel'",  # a listed brand (2026-11-30)
        "SELECT SUM(line_total) FROM purchases WHERE brand IN ('taanayel', 'almarai')",
        "SELECT SUM(line_total) FROM purchases WHERE brand IS NOT NULL",
        "SELECT p.vendor FROM purchases p JOIN receipts r ON r.receipt_id = p.receipt_id AND r.vendor = p.vendor",
    ],
)
def test_exact_names_from_the_lists_are_accepted(sql):
    assert prepared(sql) == guard.check(sql)


# --- The sources query (round 1, Q5; examples Q3) ---


def test_an_aggregate_query_gives_every_receipt_its_filters_matched():
    sql = prepared(
        "SELECT currency, SUM(line_total) AS total_spent FROM purchases WHERE item_name = 'laban' "
        "GROUP BY currency HAVING SUM(line_total) > 1 ORDER BY 2 DESC LIMIT 3"
    )
    assert rules.sources_query(sql) == (
        "SELECT DISTINCT purchases.receipt_id AS receipt_id FROM purchases WHERE item_name = 'laban' "
        "ORDER BY 1 NULLS FIRST"
    )


def test_a_query_listing_rows_keeps_its_order_and_limit():  # E4: based on the one purchase shown
    sql = prepared(
        "SELECT receipt_date, vendor, unit_price AS latest_price FROM purchases WHERE item_name = 'laban' "
        "ORDER BY receipt_date DESC LIMIT 1"
    )
    assert rules.sources_query(sql) == (
        "SELECT DISTINCT source_receipt_id FROM (SELECT receipt_date, vendor, unit_price AS latest_price, "
        "purchases.receipt_id AS source_receipt_id FROM purchases WHERE item_name = 'laban' "
        "ORDER BY receipt_date DESC LIMIT 1) AS shown ORDER BY 1 NULLS FIRST"
    )


def test_the_first_table_alias_is_used_with_joins():
    sql = prepared(
        "SELECT COUNT(*) FROM purchases p JOIN receipts r ON r.receipt_id = p.receipt_id WHERE p.item_name = 'bread'"
    )
    assert rules.sources_query(sql).startswith("SELECT DISTINCT p.receipt_id AS receipt_id FROM purchases AS p JOIN")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT SUM(total) FROM receipts UNION ALL SELECT SUM(amount) FROM category_spending",
        "WITH t AS (SELECT total FROM receipts) SELECT SUM(total) FROM t",
        "SELECT SUM(total) FROM (SELECT total FROM receipts) AS t",
    ],
)
def test_no_sources_rather_than_wrong_ones_when_it_cannot_be_told(sql):
    assert rules.sources_query(prepared(sql)) is None


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT SUM(total) FROM receipts WHERE vendor = 'Spinneys'",
        "SELECT vendor, total FROM receipts ORDER BY total DESC LIMIT 5",
        "SELECT DISTINCT vendor FROM receipts",
    ],
)
def test_the_sources_query_passes_the_guard(sql):
    sources = rules.sources_query(prepared(sql))
    assert guard.check(sources) == sources


# --- Periods and sizes (approved 2026-11-07): the new shapes pass the guard and the rules ---


@pytest.mark.parametrize(
    ("where", "expected"),
    [
        ("receipt_date = CURRENT_DATE - 1", "receipt_date = CAST('2026-11-03' AS DATE) - 1"),
        ("receipt_date > CURRENT_DATE - 7 AND receipt_date <= CURRENT_DATE",
         "receipt_date > CAST('2026-11-03' AS DATE) - 7 AND receipt_date <= CAST('2026-11-03' AS DATE)"),
        ("receipt_date > CURRENT_DATE - INTERVAL '3 months' AND receipt_date <= CURRENT_DATE",
         "receipt_date > CAST('2026-11-03' AS DATE) - INTERVAL '3 MONTHS' AND receipt_date <= CAST('2026-11-03' AS DATE)"),
        ("receipt_date >= date_trunc('year', CURRENT_DATE)",
         "receipt_date >= DATE_TRUNC('YEAR', CAST('2026-11-03' AS DATE))"),
    ],
)  # fmt: skip
def test_the_new_rolling_periods_get_the_given_date(where, expected):
    assert prepared(f"SELECT SUM(total) FROM receipts WHERE {where}") == f"SELECT SUM(total) FROM receipts WHERE {expected}"


def test_the_size_queries_pass_the_guard_and_the_rules():
    sql = ("SELECT SUM(quantity * size_amount) FILTER (WHERE size_unit = 'g') / 1000 AS kilos, "
           "COUNT(*) FILTER (WHERE size_amount IS NULL) AS purchases_without_size "
           "FROM purchases WHERE item_name = 'bread'")  # fmt: skip
    assert "FILTER(WHERE size_amount IS NULL)" in prepared(sql).replace("FILTER (", "FILTER(")
    price = prepared("SELECT AVG(COALESCE(unit_price, line_total / quantity) / size_amount * 1000) FROM purchases "
                     "WHERE item_name = 'laban' AND size_unit = 'g'")  # fmt: skip
    assert "COALESCE(unit_price, line_total / quantity)" in price


# --- The dates the question asked for (approved 2026-11-14). Today is Tuesday 3 November 2026. ---

YESTERDAY = "receipt_date = CURRENT_DATE - 1"
OCTOBER_2025 = "receipt_date >= '2025-10-01' AND receipt_date < '2025-11-01'"
OCTOBER_2026 = "receipt_date >= '2026-10-01' AND receipt_date < '2026-11-01'"
DECEMBER_2025 = "receipt_date >= '2025-12-01' AND receipt_date < '2026-01-01'"
YEAR_2025 = "receipt_date >= '2025-01-01' AND receipt_date < '2026-01-01'"


def dates_checked(where: str, asked: str) -> None:
    rules.check_dates(prepared(f"SELECT SUM(total) FROM receipts WHERE {where}"), asked, TODAY)


@pytest.mark.parametrize(
    ("where", "asked"),
    [
        (YESTERDAY, "shu dafa3et 3al dekhan mberha"),
        (YESTERDAY, "How much did I spend on Monday?"),
        (YESTERDAY, "how much did i spend on salad yday?"),  # texting (pre-flight, 2026-11-24)
        ("receipt_date = '2026-11-02'", "adde sraft nhar el tanayn"),
        (YESTERDAY, "adde sraft mbere7? bas bi Spinneys?"),  # a follow-up: its earlier question, then the question
        (OCTOBER_2026, "How much did I spend in October?"),
        (OCTOBER_2025, "adde sraft bi teshreen el awal el sene li mar2it"),
        (DECEMBER_2025, "adde sraft bi kanoun el awal"),
        (YEAR_2025, "How much did I spend last year?"),
    ],
)
def test_dates_the_question_asked_for_are_allowed(where, asked):
    dates_checked(where, asked)


@pytest.mark.parametrize("asked", ["adde sarle defe3 3al ahwe la halla2", "How much did I spend on bread?"])
def test_yesterday_is_refused_when_the_question_does_not_mention_it(asked):
    with pytest.raises(QueryRejected, match="The question does not mention yesterday: use the period it names, "
                                            "or no date filter if it names none"):  # fmt: skip
        dates_checked(YESTERDAY, asked)


def test_last_years_month_is_refused_when_this_years_has_come():
    with pytest.raises(QueryRejected, match=r"A month named without a year is the most recent one: October is "
                                            r"receipt_date >= '2026-10-01' AND receipt_date < '2026-11-01'"):  # fmt: skip
        dates_checked(OCTOBER_2025, "How much did I spend in October?")


def test_last_years_month_is_refused_in_that_same_month_this_year():
    with pytest.raises(QueryRejected, match=r"November is receipt_date >= '2026-11-01' AND receipt_date < '2026-12-01'"):
        dates_checked("receipt_date >= '2025-11-01' AND receipt_date < '2025-12-01'", "How much did I spend in November?")


def test_a_range_of_months_is_left_alone():  # only a single named month is checked
    dates_checked("receipt_date >= '2025-03-01' AND receipt_date < '2025-06-01'", "adde sraft men adar la ayyar")


# --- C1 (2026-11-25): "today" made up (B44), and "mn shahrein" (her ruling: that month, two months ago) ---

TODAY_ONLY = "receipt_date = CURRENT_DATE"


@pytest.mark.parametrize("asked", ["wayn aam bi tiro mosriyete? nsa7ne shu aaml", "how much did I spend on bread?"])
def test_today_is_refused_when_the_question_does_not_mention_it(asked):  # B44
    with pytest.raises(QueryRejected, match="The question does not mention today"):
        dates_checked(TODAY_ONLY, asked)


@pytest.mark.parametrize("asked", ["shu jebet lyom?", "aday dafa3na lyawm?", "shu jebet lyum", "how much did I spend today?", "aday sarafet el yom",
                                   "adde sraft nhar el taleta"])  # 3 November 2026 is a Tuesday
def test_today_named_is_allowed(asked):
    dates_checked(TODAY_ONLY, asked)


SEPTEMBER_2026 = "receipt_date >= '2026-09-01' AND receipt_date < '2026-10-01'"
LAST_TWO_MONTHS = "receipt_date >= CURRENT_DATE - INTERVAL '2 months' AND receipt_date <= CURRENT_DATE"


def test_mn_shahrein_alone_is_the_month_two_months_ago():  # her chat, item 13
    with pytest.raises(QueryRejected, match="the month 2 months ago \\(September 2026\\), not the last 2 months: use "
                                            "receipt_date >= '2026-09-01' AND receipt_date < '2026-10-01'"):  # fmt: skip
        dates_checked(LAST_TWO_MONTHS, "aday sarafet masare mn shahrein")
    with pytest.raises(QueryRejected, match="the month 2 months ago"):  # no date at all is not it either
        rules.check_dates(prepared("SELECT SUM(total) FROM receipts"), "aday sarafet masare mn shahrein", TODAY)
    dates_checked(SEPTEMBER_2026, "aday sarafet masare mn shahrein")
    dates_checked("receipt_date >= '2026-08-01' AND receipt_date < '2026-09-01'", "shu jebet mn 3 oshhor?")


@pytest.mark.parametrize("asked", ["aday sarafet mn shahrein la hala2", "aday sarafet ekher shahrein",
                                   "aday sarafet mn shahrein la hadit hala2",  # her "la hadit hala2" (2026-11-22)
                                   "aday sarafet bel shahrein el ekhrin", "how much did I spend in the last 2 months"])
def test_the_last_two_months_are_left_alone(asked):
    dates_checked(LAST_TWO_MONTHS, asked)


def test_only_the_new_question_says_mn_shahrein():  # an earlier question's "mn shahrein" was answered there
    dates_checked(OCTOBER_2026, "aday sarafet mn shahrein\nw el shaher el madi?")


# "mn jem3ten" alone is the week two weeks ago, like "mn shahrein" (her ruling, 2026-11-26). Weeks start on Monday,
# as date_trunc('week') does: today, Tuesday 3 November 2026, is in the week of 2 November.
LAST_TWO_WEEKS = "receipt_date >= CURRENT_DATE - INTERVAL '2 weeks' AND receipt_date <= CURRENT_DATE"
WEEK_OF_19_OCTOBER = "receipt_date >= '2026-10-19' AND receipt_date < '2026-10-26'"


@pytest.mark.parametrize("asked", ["aday sarafet mn jem3ten?", "shu jebet men jeme3tein", "adde dafa3et mn jem3ten"])
def test_mn_jem3ten_alone_is_the_week_two_weeks_ago(asked):
    with pytest.raises(QueryRejected, match="the week 2 weeks ago \\(19 to 25 October 2026\\), not the last 2 weeks: "
                                            "use receipt_date >= '2026-10-19' AND receipt_date < '2026-10-26'"):  # fmt: skip
        dates_checked(LAST_TWO_WEEKS, asked)
    dates_checked(WEEK_OF_19_OCTOBER, asked)
    dates_checked("receipt_date >= date_trunc('week', CURRENT_DATE) - INTERVAL '2 weeks' AND receipt_date < "
                  "date_trunc('week', CURRENT_DATE) - INTERVAL '1 week'", asked)  # fmt: skip


def test_mn_three_weeks_alone_is_that_week():
    with pytest.raises(QueryRejected, match="the week 3 weeks ago \\(12 to 18 October 2026\\)"):
        dates_checked(LAST_TWO_WEEKS, "shu jebet mn tlet jema3?")
    dates_checked("receipt_date >= '2026-10-12' AND receipt_date < '2026-10-19'", "shu jebet mn 3 jema3?")


@pytest.mark.parametrize("asked", ["aday sarafet mn jem3ten la hala2", "aday sarafet ekher jem3ten",
                                   "aday sarafet bel jem3ten el ekhrin", "how much did I spend in the last 2 weeks",
                                   "aday sarafet hal jem3ten"])  # fmt: skip
def test_the_last_two_weeks_are_left_alone(asked):
    dates_checked(LAST_TWO_WEEKS, asked)


# --- What the query looked at, shown under the answer (approved 2026-11-14). Today is Tuesday 3 November 2026. ---

THIS_MONTH_SQL = ("receipt_date >= date_trunc('month', CURRENT_DATE) "
                  "AND receipt_date < date_trunc('month', CURRENT_DATE) + INTERVAL '1 month'")  # fmt: skip
LAST_MONTH_SQL = ("receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '1 month' "
                  "AND receipt_date < date_trunc('month', CURRENT_DATE)")  # fmt: skip
NAMES_TOO = UserNames(items=["laban", "bread", "coffee"], vendors=["Spinneys", "Carrefour"],
                      categories=["Groceries", "Dining"], brands=["brazilian"])  # fmt: skip


@pytest.mark.parametrize(
    ("sql", "understood"),
    [
        (f"SELECT currency, SUM(total) AS total_spent FROM receipts WHERE {THIS_MONTH_SQL} GROUP BY currency",
         "Looked at: all your spending, 1–30 November 2026"),
        ("SELECT currency, SUM(amount) AS total_spent FROM category_spending "
         f"WHERE category = 'Groceries' AND {LAST_MONTH_SQL} GROUP BY currency",
         "Looked at: category Groceries, 1–31 October 2026"),
        ("SELECT vendor, currency, COUNT(*) AS purchase_count, "
         "ROUND(AVG(COALESCE(unit_price, line_total / quantity) / size_amount * 100), 2) AS average_price "
         "FROM purchases WHERE item_name = 'laban' AND vendor IN ('Spinneys', 'Carrefour') "
         "AND size_unit IN ('g', 'ml') GROUP BY vendor, currency, size_unit",
         "Looked at: laban at Spinneys and Carrefour, per 100 g or ml, all dates"),
        ("SELECT currency, SUM(line_total) AS total_spent FROM purchases "
         "WHERE item_name = 'bread' AND receipt_date = CURRENT_DATE - 1 GROUP BY currency",
         "Looked at: bread, 2 November 2026"),
        ("SELECT currency, SUM(line_total) AS total_spent FROM purchases "
         "WHERE item_name = 'coffee' AND brand = 'brazilian' GROUP BY currency",
         "Looked at: coffee (brand brazilian), all dates"),
        ("SELECT currency, SUM(total) AS total_spent FROM receipts "
         "WHERE receipt_date > CURRENT_DATE - 7 AND receipt_date <= CURRENT_DATE GROUP BY currency",
         "Looked at: all your spending, 28 October – 3 November 2026"),
        ("WITH spent AS (SELECT SUM(total) AS total FROM receipts) SELECT total FROM spent", None),
    ],
)  # fmt: skip
def test_what_the_query_looked_at(sql, understood):
    assert rules.describe(rules.prepare(guard.check(sql), NAMES_TOO, TODAY)) == understood


def test_a_condition_it_cannot_read_leaves_no_line_rather_than_a_partial_one():
    sql = "SELECT SUM(quantity) AS bought FROM purchases WHERE item_name = 'laban' AND quantity > 2"
    assert rules.describe(rules.prepare(guard.check(sql), NAMES_TOO, TODAY)) is None


def test_this_week_runs_monday_to_sunday():
    sql = ("SELECT currency, SUM(total) AS total_spent FROM receipts WHERE receipt_date >= date_trunc('week', CURRENT_DATE) "
           "AND receipt_date < date_trunc('week', CURRENT_DATE) + INTERVAL '1 week' GROUP BY currency")  # fmt: skip
    assert rules.describe(rules.prepare(guard.check(sql), NAMES_TOO, TODAY)) == (
        "Looked at: all your spending, 2–8 November 2026")


# --- C1 (2026-11-25): a repair after a missing column names the view that has it ("aya mat3am reht eendo ekher mara":
# the retry dropped the category instead of moving to category_spending) ---


def test_a_missing_column_names_the_view_that_has_it():
    hint = rules.failure_hint("SELECT receipt_date, vendor FROM receipts WHERE category = 'Dining' ORDER BY receipt_date "
                              "DESC LIMIT 1", 'column "category" does not exist')  # fmt: skip
    assert hint == ('column "category" does not exist: receipts has no category column; category is in '
                    "category_spending and purchases: query category_spending instead, keeping every other condition "
                    "of the question")  # fmt: skip
    assert "query purchases instead" in rules.failure_hint("SELECT SUM(total) FROM receipts WHERE item_name = 'rice'",
                                                           "column r.item_name does not exist")  # fmt: skip


def test_other_errors_are_passed_on_as_they_are():
    assert rules.failure_hint("SELECT 1/0 FROM receipts", "division by zero") == "division by zero"
    assert "no view has a colour column" in rules.failure_hint("SELECT colour FROM purchases",
                                                               'column "colour" does not exist')  # fmt: skip


def test_the_views_columns_are_the_ones_the_prompt_lists():
    from app.domain.assistant.prompt import INSTRUCTIONS
    from app.infrastructure.sql.query_rules import _VIEW_COLUMNS

    for view, columns in _VIEW_COLUMNS.items():
        listed = re.search(rf"^{view}\(([^)]*)\)", INSTRUCTIONS, re.MULTILINE).group(1)
        assert frozenset(c.strip() for c in listed.split(",")) == columns


@pytest.mark.parametrize("form", ["clarify", "reply"])
@pytest.mark.parametrize("gender", list(Gender))
def test_her_not_found_sentence_for_a_shop_is_accepted_for_every_gender(form, gender):
    """2026-11-30: "ma la2et fawatir bhal esem." appears as an earlier assistant turn and may be written again."""
    sentence = "ma la2et fawatir bhal esem."
    assert rules.check_reply(form, sentence, "adesh sarafet 3and Zorba?", [], gender) == sentence
    rules.check_question_back("CLARIFY: " + sentence, "adesh sarafet 3and Zorba?", [], NAMES)


# "where did I buy it?" over every shop (her pepsi chat, 2026-12-01: two shops, the answer named one at a time)
LATEST = "SELECT receipt_date, vendor FROM purchases WHERE item_name = 'pepsi' ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1"
EVERY_SHOP = ("SELECT vendor, COUNT(DISTINCT receipt_id) AS times, MAX(receipt_date) AS last_date FROM purchases "
              "WHERE item_name = 'pepsi' GROUP BY vendor ORDER BY last_date DESC, vendor")


@pytest.mark.parametrize("question, earlier", [
    ("from where", "did i buy pepsi more than once"),
    ("mn wein i got the pepsi", None),
    ("where did i buy pepsi from twice was it the same place", None),
    ("w mn wen jebto?", "aday dafa3et 3al pepsi hal shaher?"),
])  # fmt: skip
def test_a_where_question_lists_every_shop(question, earlier):
    assert rules.every_shop(LATEST, question, earlier) == EVERY_SHOP
    assert rules.every_shop(LATEST.replace("LIMIT 1", "LIMIT 1 OFFSET 1"), question, earlier) == EVERY_SHOP


@pytest.mark.parametrize("question, earlier", [
    ("mn wen jebta ekher mara?", None),  # one time asked: the latest stays
    ("where did i buy it last?", None),
    ("where did i get it?", "What was the price of the bag on my last receipt?"),  # the one before asked for one
    ("w abel?", None),
    ("adesh dafa3et?", None),  # not a where question
])  # fmt: skip
def test_one_time_asked_or_no_where_keeps_the_query(question, earlier):
    assert rules.every_shop(LATEST, question, earlier) is None


@pytest.mark.parametrize("sql", [
    ("SELECT vendor, COUNT(DISTINCT receipt_id) AS times FROM purchases WHERE item_name = 'sugar' GROUP BY vendor "
     "ORDER BY times DESC LIMIT 1"),  # the shop most often: already one row per shop
    ("SELECT receipt_date, vendor, COALESCE(unit_price, line_total / quantity) AS price FROM purchases "
     "WHERE item_name = 'pepsi' ORDER BY receipt_date DESC LIMIT 1"),  # a price: not a where list
    "SELECT receipt_date, vendor FROM receipts WHERE vendor = 'Spinneys' ORDER BY receipt_date DESC LIMIT 1",
    "SELECT receipt_date, vendor FROM purchases WHERE item_name = 'pepsi' ORDER BY receipt_date LIMIT 1",  # the first
    "SELECT receipt_date, vendor FROM purchases WHERE item_name = 'pepsi' ORDER BY receipt_date DESC LIMIT 3",
])  # fmt: skip
def test_other_shapes_are_left_alone(sql):
    assert rules.every_shop(sql, "mn wein?", None) is None


CHIPS_LINES = ("SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases WHERE item_name = 'chips' "
               "ORDER BY receipt_date")


def test_a_list_of_lines_gets_the_brand_after_the_item():  # her chips chat, 2026-12-02
    assert SqlGlotQueryRules().with_brand(CHIPS_LINES) == (
        "SELECT receipt_date, vendor, item_name, brand, currency, line_total FROM purchases WHERE item_name = 'chips' "
        "ORDER BY receipt_date")


@pytest.mark.parametrize("sql", [
    "SELECT DISTINCT item_name FROM purchases",  # a brand would split its rows
    "SELECT currency, SUM(line_total) AS total FROM purchases WHERE item_name = 'chips' GROUP BY currency",
    "SELECT * FROM purchases WHERE item_name = 'chips'",
    "SELECT item_name, brand, line_total FROM purchases",  # already there
    "SELECT receipt_date, vendor FROM purchases",  # no item
    "SELECT receipt_date, category, amount FROM category_spending",
])  # fmt: skip
def test_other_queries_get_no_brand(sql):
    assert SqlGlotQueryRules().with_brand(sql) is None
