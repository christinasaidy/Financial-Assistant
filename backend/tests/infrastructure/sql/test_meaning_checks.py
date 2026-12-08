"""The meaning checks as the app runs them (SqlGlotQueryRules with the shipped word table, 2026-11-25): the SQL as
the model wrote it, the question, the chat and the user's names. Examples from the behaviour she approved; do not
change an expected value to make a test pass. Nothing here runs SQL.

Since 2026-12-08 (her decision) a name the user never mentioned no longer stops the query: check_meaning returns it,
and the answer has to say it. The examples below are the same; they now check the name that comes back."""

from datetime import date

import pytest

from app.domain.assistant.errors import QueryRejected
from app.domain.assistant.prompt import Exchange, UserNames
from app.infrastructure.sql.query_rules import SqlGlotQueryRules
from app.infrastructure.sql.sql_guard import SqlGlotGuard

TODAY = date(2026, 11, 3)
NAMES = UserNames(
    items=["rice", "bread", "dish soap", "chicken", "coffee", "tea", "lemons", "parsley", "onion", "beer",
           "chewing gum", "cereal"],
    vendors=["Spinneys", "Carrefour", "Total", "Pharmacie Mazloum", "Pharmacie Nassar", "Malak el Tawouk", "Happy"],
    categories=["Groceries", "Dining", "Transport", "Utilities", "Health", "Shopping", "Entertainment", "Household",
                "Rent", "Uncategorized", "Tax, discounts & rounding"],
)  # fmt: skip
MONEY = "SELECT currency, SUM({a}) AS total_spent, SUM({a}_usd) AS total_spent_usd FROM {view} WHERE {where} GROUP BY currency"
THIS_MONTH = ("receipt_date >= date_trunc('month', CURRENT_DATE) "
              "AND receipt_date < date_trunc('month', CURRENT_DATE) + INTERVAL '1 month'")  # fmt: skip
LAST_YEAR = ("receipt_date >= date_trunc('year', CURRENT_DATE) - INTERVAL '1 year' "
             "AND receipt_date < date_trunc('year', CURRENT_DATE)")  # fmt: skip
rules = SqlGlotQueryRules()
guard = SqlGlotGuard()


def check(sql: str, question: str, history=()) -> str | None:
    """The name the query used that the user never mentioned, or None."""
    return rules.check_meaning(guard.check(sql), question, list(history), NAMES, TODAY)


def items(where: str) -> str:
    return MONEY.format(a="line_total", view="purchases", where=where)


@pytest.mark.parametrize("question, item", [
    ("aday sarafet 3al roz hal shaher?", "rice"),
    ("aday sarafet 3al ahwe hal shaher?", "coffee"),
    ("aday dafa3et 3al beera hal shaher?", "beer"),  # her spellings of 2026-11-25
    ("kel hal 3elak li bechteriya hal shaher?", "chewing gum"),
    ("aday sarafet 3al cornflakes hal shaher?", "cereal"),
])  # fmt: skip
def test_the_users_own_word_passes(question, item):
    assert check(items(f"item_name = '{item}' AND {THIS_MONTH}"), question) is None


@pytest.mark.parametrize("question, item", [
    ("wayn a3red el roz, Spinneys aw Carrefour?", "bread"),
    ("adde sraft 3al benzine men awal September?", "dish soap"),
    ("3tine el arkhas ben Spinneys w Carrefour la nafs 3elbet el ahwe", "tea"),
    ("adde sraft 3al akel bara bel shaher el ablo?", "chicken"),
    ("el 3elbet Alwazah nafsa, adde fare2 se3ra ben Carrefour w Spinneys", "lemons"),
])  # fmt: skip
def test_a_random_item_runs_and_comes_back_to_be_named(question, item):
    assert check(items(f"item_name = '{item}'"), question) == item


def test_a_follow_up_with_a_new_item_is_not_the_earlier_one():
    history = [Exchange("3ed aday aam jib batata 3adatan?", items("item_name = 'potatoes'"))]
    assert check("SELECT COUNT(DISTINCT receipt_id) AS times FROM purchases WHERE item_name = 'onion'",
                 "w el ba2dounes?", history) == "onion"  # fmt: skip


def test_benzine_without_fuel_is_the_transport_category():
    question = "adde sraft 3al benzine men awal September?"
    assert check(MONEY.format(a="amount", view="category_spending", where="category = 'Transport'"), question) is None
    # not the user's fuel stations (her ruling, 2026-11-25): the station comes back, so the answer names it
    assert check(MONEY.format(a="total", view="receipts", where="vendor IN ('Total', 'Coral')"), question) is not None


def test_three_al_tawouk_is_not_the_shop_named_after_it():  # her ruling, 2026-11-25
    shop = MONEY.format(a="total", view="receipts", where="vendor = 'Malak el Tawouk'")
    assert check(shop, "aday sarafet 3al tawouk?") == "Malak el Tawouk"
    assert check(shop, "aday sarafet 3and Malak el Tawouk?") is None


def test_the_old_name_rule_points_to_the_category():
    with pytest.raises(QueryRejected, match="'fuel' is not one of the user's items: use a name from the list, or reply "
                                            "CLARIFY; the user has no 'fuel' item; fuel belongs to the category "
                                            "Transport: use category = 'Transport'"):  # fmt: skip
        rules.prepare(guard.check(items("item_name = 'fuel'")), NAMES, TODAY)


def test_the_old_name_rule_on_a_missing_category_asks():
    names = UserNames(NAMES.items, NAMES.vendors, [c for c in NAMES.categories if c != "Rent"])
    with pytest.raises(QueryRejected, match="reply CLARIFY that you cannot find Rent"):
        rules.prepare(guard.check(MONEY.format(a="amount", view="category_spending", where="category = 'Rent'")), names,
                      TODAY)  # fmt: skip


def test_the_pharmacy_with_two_pharmacies_is_sent_back():
    sql = MONEY.format(a="total", view="receipts", where=f"vendor IN ('Pharmacie Mazloum', 'Pharmacie Nassar') AND {LAST_YEAR}")
    with pytest.raises(QueryRejected, match="reply CLARIFY asking which"):
        check(sql, "adesh dafa3et bel saydaliye el sene el madye?")
    check(sql, "kam dafa3et bel saydaliyet el sene el madye?")


def test_all_pharmacies_are_not_asked_about():
    with pytest.raises(QueryRejected, match="nothing to ask"):
        rules.check_question_back("Pharmacie Mazloum aw Pharmacie Nassar?", "kam mara rehet aal saydaliyet?", [], NAMES)


def test_a_follow_up_keeps_the_period_and_only_lbp():
    earlier = Exchange("aday sarafet bel lira 3and Spinneys hal shaher?",
                       f"SELECT SUM(total_lbp) AS total_spent_lbp FROM receipts WHERE vendor = 'Spinneys' AND {THIS_MONTH}")
    with pytest.raises(QueryRejected, match="Keep only the LBP value"):
        check(MONEY.format(a="total", view="receipts", where=f"vendor = 'Happy' AND {THIS_MONTH}"), "w Happy?", [earlier])
    with pytest.raises(QueryRejected, match="Keep the period from the previous question \\(2026-11-01 to 2026-11-30\\)"):
        check("SELECT SUM(total_lbp) AS total_spent_lbp FROM receipts WHERE vendor = 'Happy'", "w Happy?", [earlier])
    check(f"SELECT SUM(total_lbp) AS total_spent_lbp FROM receipts WHERE vendor = 'Happy' AND {THIS_MONTH}", "w Happy?",
          [earlier])  # fmt: skip


@pytest.mark.parametrize("question, where", [
    ("what did I buy that has no category this month?", "category = 'Uncategorized'"),  # a view's own category
    ("how much did I spend on medicine this year?", "category = 'Health'"),
    ("how much did I spend on meds last month?", "category = 'Health'"),
    ("how much did I spend on dairy last month?", "item_name IN ('cheese', 'milk')"),  # her kinds, ⚠ to review
    ("aday sarafet 3al mkassarat hal shaher?", "item_name IN ('almonds', 'walnuts')"),
])  # fmt: skip
def test_kind_and_category_words_of_the_table(question, where):
    names = UserNames([*NAMES.items, "cheese", "milk", "almonds", "walnuts"], NAMES.vendors, NAMES.categories)
    rules.check_meaning(guard.check(MONEY.format(a="amount", view="category_spending", where=where)
                                    if "category" in where else items(where)), question, [], names, TODAY)  # fmt: skip


# --- C1 (2026-11-25): the two bugs her fine-tune 5 chat showed ---

LAST_TWO_WEEKS = ("SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases "
                  "WHERE receipt_date > CURRENT_DATE - 14 AND receipt_date <= CURRENT_DATE{more} ORDER BY receipt_date")


def test_what_else_may_leave_out_what_the_answer_showed():  # her chat, items 19-21
    earlier = Exchange("mn jeme3tein la halae", LAST_TWO_WEEKS.format(more=""),
                       "Fi 11 fatoura; aktar shi kenet pizza ($39.15) w gym membership ($66.30).")
    names = UserNames([*NAMES.items, "pizza", "gym membership", "cake"], NAMES.vendors, NAMES.categories)
    shown_ones = LAST_TWO_WEEKS.format(more=" AND item_name NOT IN ('pizza', 'gym membership')")
    assert rules.check_meaning(guard.check(shown_ones), "w ghayro??", [earlier], names, TODAY) is None
    assert rules.check_meaning(guard.check(LAST_TWO_WEEKS.format(more=" AND item_name NOT IN ('pizza', 'cake')")),
                               "w ghayro??", [earlier], names, TODAY) == "cake"  # fmt: skip
    # an answer it never showed leaves nothing out
    assert rules.check_meaning(guard.check(shown_ones), "w ghayro??", [Exchange(earlier.question, earlier.reply)],
                               names, TODAY) is not None  # fmt: skip


CLOTHES = UserNames([*NAMES.items, "shoes", "socks", "perfume"], [*NAMES.vendors, "Sushi Co", "H&M"], NAMES.categories)


def test_tyeb_is_her_clothes_not_the_shopping_category():  # her chat, item 57
    question = "aday dafa3et bi mahalet el tyeb"
    shopping = MONEY.format(a="amount", view="category_spending", where="category = 'Shopping'")
    with pytest.raises(QueryRejected, match="'tyeb' is their clothes: use item_name IN \\('shoes', 'socks'\\), not the "
                                            "whole Shopping category"):  # fmt: skip
        rules.check_meaning(guard.check(shopping), question, [], CLOTHES, TODAY)
    rules.check_meaning(guard.check(items("item_name IN ('shoes', 'socks')")), question, [], CLOTHES, TODAY)
    rules.check_meaning(guard.check(shopping), "aday dafa3et 3al shopping", [], CLOTHES, TODAY)


def test_tyeb_on_a_shop_she_never_named_comes_back_to_be_named():  # her chat, item 57
    sushi = MONEY.format(a="total", view="receipts", where="vendor = 'Sushi Co'")
    assert rules.check_meaning(guard.check(sushi), "aday dafa3et bi mahalet el tyeb", [], CLOTHES, TODAY) == "Sushi Co"


def test_tyeb_with_her_clothes_chosen_is_never_the_shopping_category():
    # the clothes are right; the shop was never mentioned, so it comes back to be named
    assert rules.check_meaning(guard.check(items("item_name IN ('shoes', 'socks') AND vendor = 'Sushi Co'")),
                               "aday dafa3et 3al tyeb", [], CLOTHES, TODAY) == "Sushi Co"  # fmt: skip


ABC_LIST = "SELECT receipt_date, item_name, currency, line_total FROM purchases WHERE vendor = 'Happy' ORDER BY receipt_date"
ABC_HISTORY = [Exchange("aday sarafet 3and Happy?", MONEY.format(a="total", view="receipts", where="vendor = 'Happy'")),
               Exchange("w shu jebet men honik?", ABC_LIST)]  # fmt: skip
LAST_MONTH = ("receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '1 month' "
              "AND receipt_date < date_trunc('month', CURRENT_DATE)")  # fmt: skip


def test_a_follow_up_after_a_list_keeps_the_list():  # her chat, "w el shaher el madi?" after "w shu jebet men honik?"
    total = MONEY.format(a="total", view="receipts", where=f"vendor = 'Happy' AND {LAST_MONTH}")
    with pytest.raises(QueryRejected, match="Keep the list: the previous question listed the purchases"):
        check(total, "w el shaher el madi?", ABC_HISTORY)
    check("SELECT receipt_date, item_name, currency, line_total FROM purchases WHERE vendor = 'Happy' AND "
          f"{LAST_MONTH} ORDER BY receipt_date", "w el shaher el madi?", ABC_HISTORY)  # fmt: skip


@pytest.mark.parametrize("question", ["w aday kallafne?", "w kam marra?", "and how much was it in total?"])
def test_a_follow_up_after_a_list_may_ask_for_a_total(question):
    check(MONEY.format(a="total", view="receipts", where="vendor = 'Happy'"), question, ABC_HISTORY)


def test_w_el_budget_after_a_dated_question_reads_this_months_budgets():  # 0024, 2026-12-05
    earlier = Exchange("aday sarafet bel lira 3and Spinneys hal shaher?",
                       f"SELECT SUM(total_lbp) AS total_spent_lbp FROM receipts WHERE vendor = 'Spinneys' AND {THIS_MONTH}")
    check("SELECT category, currency, monthly_limit, spent, remaining FROM budgets WHERE month = "
          "date_trunc('month', CURRENT_DATE) ORDER BY category", "w el budget?", [earlier])  # fmt: skip
    check("SELECT name, amount, currency, repeats, next_payment FROM subscriptions ORDER BY next_payment",
          "w el subscriptions?", [earlier])  # fmt: skip


def test_overall_names_its_own_period():  # her "3tini overal abel he l shaher" (2026-12-07), all time
    earlier = Exchange("shu sarafet abel he l shaher?", MONEY.format(a="total", view="receipts",
                                                                     where=f"{LAST_MONTH}"))  # fmt: skip
    all_time = MONEY.format(a="total", view="receipts", where="1 = 1").replace(" WHERE 1 = 1", "")
    for question in ("w overall?", "w overal?"):
        assert rules.check_meaning(guard.check(all_time), question, [earlier], NAMES, TODAY) is None
    with pytest.raises(QueryRejected, match="Keep the period"):
        rules.check_meaning(guard.check(all_time), "w Spinneys?", [earlier], NAMES, TODAY)
