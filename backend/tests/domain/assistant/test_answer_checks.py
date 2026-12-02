"""The answer checks and the place-word fix (C1, 2026-11-25), on her fine-tune 5 chat (reports/ft5_chat_review.md).
Do not change an expected value to make a test pass."""

from datetime import date
from decimal import Decimal

from app.domain.assistant import answer_checks as ac
from app.domain.assistant.checks import NameFilter, QueryFacts
from app.infrastructure.sql.word_table import load_word_table

TABLE = load_word_table()
TODAY = date(2026, 11, 26)
TOTALS = ("currency", "total_spent", "total_spent_usd")


def shop(name: str) -> QueryFacts:
    return QueryFacts(names=(NameFilter("vendor", name),), shape="total")


def test_an_answer_about_one_shop_names_it():  # item 5: the user had chosen Bou Khalil
    answer = "Sarafet 3al spinneys $457.60 w 3,620,000 LBP, ya3ne ta2riban $498.05 bel majmou3."
    assert ac.name_problem(answer, "eh", TOTALS, shop("Bou Khalil"), TABLE) == (
        "The answer does not say which shop it is about: name Bou Khalil")
    assert ac.name_problem("Sarafet $96.45 3and H&M.", "aday sarafet 3and H&M?", TOTALS, shop("H&M"), TABLE) is None


def test_the_rows_name_it_or_the_users_word_does():
    assert ac.name_problem("Spinneys: $8.00", "q", ("vendor", "total"), shop("Bou Khalil"), TABLE) is None
    burger = QueryFacts(names=(NameFilter("item_name", "burger"),), shape="total")
    assert ac.name_problem("You spent $12.60 on burgers.", "burgers?", TOTALS, burger, TABLE) is None
    fuel = QueryFacts(names=(NameFilter("category", "Transport"),), shape="total")
    assert ac.name_problem("3al banzine: $50.85.", "w 3al banzine?", TOTALS, fuel, TABLE) is None  # item 72


def test_yesterday_must_be_the_rows_day():  # item 71: "w el weekend?" answered "Mbere7 ..." about 21 November
    columns = ("receipt_date", "vendor", "item_name", "currency", "line_total")
    rows = [(date(2026, 11, 21), "Coral", "fuel", "LBP", 4211000), (date(2026, 11, 21), "Netflix", "streaming", "USD", 10.35)]
    problem = ac.day_problem("Mbere7 jebet fuel men Coral (4,211,000 LBP).", columns, rows, QueryFacts(), TODAY)
    assert problem == "The answer says 'mbere7', but the rows are dated 2026-11-21: use their dates"
    yesterday = [(date(2026, 11, 25), "Sushi Co", "pizza", "USD", 39.15)]
    assert ac.day_problem("Mbere7 men Sushi Co: pizza ($39.15).", columns, yesterday, QueryFacts(), TODAY) is None
    before = [(date(2026, 11, 24), "Sushi Co", "pizza", "USD", 39.15)]
    assert ac.day_problem("Abel mbereh: pizza ($39.15).", columns, before, QueryFacts(), TODAY) is None


LIST = ("receipt_date", "item_name", "currency", "line_total")
SUSHI = [(date(2026, 11, 1), "pizza", "USD", 39.15), (date(2026, 11, 1), "fries", "USD", 9.90),
         (date(2026, 11, 8), "sushi", "USD", 22.00), (date(2026, 11, 8), "soda", "USD", 2.50)]


def test_a_list_names_every_item():  # item 10: "the most expensive thing was pizza, then fries"
    answer = "At Sushi Co, the most expensive thing was pizza ($39.15), then fries ($9.90)."
    at_sushi_co = QueryFacts(names=(NameFilter("vendor", "Sushi Co"),), shape="list")
    assert ac.list_problem(answer, LIST, SUSHI, at_sushi_co, TABLE) == (
        "The answer leaves out sushi, soda: name every item, with its amount")
    full = "Pizza ($39.15), fries ($9.90), sushi ($22.00) and soda ($2.50)."
    assert ac.list_problem(full, LIST, SUSHI, QueryFacts(shape="list"), TABLE) is None
    assert ac.list_problem(answer, LIST, SUSHI, QueryFacts(shape="total"), TABLE) is None  # only lists


def test_the_app_writes_the_list_in_her_shape():  # her approved "socks ($10.00) w perfume ($94.35)"
    rows = [(date(2026, 5, 2), "socks", "USD", 10), (date(2026, 5, 2), "perfume", "USD", 94.35),
            (date(2026, 5, 22), "bed sheets", "USD", 22.65), (date(2026, 6, 1), "socks", "LBP", 450000)]
    assert ac.app_list("shu jebet mn ABC?", LIST, rows) == (
        "Fi: socks ($10.00, 450,000 LBP), perfume ($94.35) w bed sheets ($22.65).")
    assert ac.app_list("what did I buy at ABC?", LIST, rows[:2]) == "You bought: socks ($10.00) and perfume ($94.35)."


CHIPS = ["receipt_date", "vendor", "item_name", "brand", "currency", "line_total"]
TWO_CHIPS = [(date(2026, 10, 30), "New Foodies", "chips", "master", "LBP", Decimal("90000.00"))] * 2


def test_an_item_on_two_lines_does_not_read_as_one_purchase():  # her chips chat, 2026-12-02
    lines = QueryFacts(names=(NameFilter("item_name", "chips"),), shape="list")
    problem = ac.list_problem("Jebte chips men New Foodies bi 30 October 2026, b 90,000 LBP.", CHIPS, TWO_CHIPS,
                              lines, TABLE)  # fmt: skip
    assert problem == ("The answer reads as one purchase, but chips is on 2 lines (90,000, 90,000): give each line, "
                       "their total, or how many times")  # fmt: skip
    for answer in ("Jebte chips master martain men New Foodies, kel wa7de b 90,000 LBP.",
                   "Jebte chips master men New Foodies: 90,000 LBP w 90,000 LBP.",
                   "You bought chips at New Foodies for 180,000 LBP in all.",
                   "You bought master chips twice at New Foodies, 90,000 LBP each."):
        assert ac.list_problem(answer, CHIPS, TWO_CHIPS, lines, TABLE) is None, answer
    assert ac.list_problem("Jebte chips b 90,000 LBP.", CHIPS, TWO_CHIPS[:1], lines, TABLE) is None  # one line


def test_the_app_writes_the_brand_in_its_list():
    assert ac.app_list("shu jebet chips?", CHIPS, TWO_CHIPS) == "Fi: chips master (90,000 LBP, 90,000 LBP)."


def test_three_al_and_la_before_a_shop_become_three_and():  # her ruling, 2026-11-25 (items 5, 9, 37)
    assert ac.fix_place_words("Sarafet $135.90 la Sushi Co.", ["Sushi Co"], TABLE) == "Sarafet $135.90 3and Sushi Co."
    assert ac.fix_place_words("Sarafet 3al Bou Khalil $457.60.", ["Bou Khalil"], TABLE) == (
        "Sarafet 3and Bou Khalil $457.60.")
    assert ac.fix_place_words("Sarafet 3and Bi Cafe Younes 8,214,000 LBP.", ["Cafe Younes"], TABLE) == (
        "Sarafet 3and Cafe Younes 8,214,000 LBP.")
    assert ac.fix_place_words("$96.45 aand H&M, w $4 la H&M.", ["H&M"], TABLE) == "$96.45 aand H&M, w $4 aand H&M."


def test_la_stays_for_a_company_the_user_pays():  # her ruling: "la" for EDL, Ogero, Touch
    assert ac.fix_place_words("Dafa3et $20.00 la Ogero hal shaher.", ["Ogero"], TABLE) == (
        "Dafa3et $20.00 la Ogero hal shaher.")
    assert ac.fix_place_words("Rehet 3a Cafe Younes martain.", ["Cafe Younes"], TABLE) == (
        "Rehet 3a Cafe Younes martain.")  # going TO a place keeps 3a
    assert ac.fix_place_words("You spent $4 at Sushi Co.", ["Sushi Co"], TABLE) == "You spent $4 at Sushi Co."


def test_an_item_named_by_its_arabizi_word_is_named():  # her chat: "kam mara jebet bayd" -> "Jebet bayd 3 marrat." ✅
    eggs = QueryFacts(names=(NameFilter("item_name", "eggs"),), shape="total")
    assert ac.name_problem("Jebet bayd 3 marrat.", "kam mara jebet bayd", ("times",), eggs, TABLE) is None


def test_an_english_answer_is_left_as_it_is():
    assert ac.fix_place_words("You paid $9.00 at la Rotisserie.", ["Rotisserie"], TABLE) == (
        "You paid $9.00 at la Rotisserie.")


def test_a_follow_up_need_not_repeat_the_name_it_got_from_the_chat():  # her pepsi chat, 2026-12-01
    pepsi = QueryFacts(names=(NameFilter("item_name", "pepsi"),), shape="list")
    columns, rows = ("receipt_date", "vendor"), [(date(2026, 11, 28), "Le poulet")]
    answer = "Mn Le poulet, bi 28 November 2026."
    assert ac.name_problem(answer, "from where", columns, pepsi, TABLE, rows) is None
    # the question says it: the answer still has to
    assert ac.name_problem(answer, "mn wein jebt el pepsi?", columns, pepsi, TABLE, rows) == (
        "The answer does not say which item it is about: name pepsi")


def test_a_follow_up_that_names_another_one_is_still_sent_back():  # item 5 again, with the rows' words left out
    answer = "Sarafet 3al spinneys $457.60."
    assert ac.name_problem(answer, "eh", TOTALS, shop("Bou Khalil"), TABLE, [("USD", 457.60, 457.60)]) == (
        "The answer does not say which shop it is about: name Bou Khalil")
