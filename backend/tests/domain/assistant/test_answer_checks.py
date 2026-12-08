"""The answer checks and the place-word fix (C1, 2026-11-25), on her fine-tune 5 chat (reports/ft5_chat_review.md).
Do not change an expected value to make a test pass."""

from datetime import date

from app.domain.assistant import answer_checks as ac
from app.domain.assistant.checks import NameFilter, QueryFacts
from app.infrastructure.sql.word_table import load_word_table

TABLE = load_word_table()
TODAY = date(2026, 11, 26)


def test_a_name_she_never_mentioned_must_be_in_the_answer():  # her decision, 2026-12-08 ("how much on cigs")
    assert ac.unnamed("154,800 LBP 3al cigs, ya3ne ta2riban $1.73.", "cigarettes") == (
        "The answer does not say what it looked up: name cigarettes, as the query has it")
    assert ac.unnamed("Dafa3te 264,600 LBP 3al cigarettes.", "cigarettes") is None
    assert ac.unnamed("You spent $12.60 on burgers.", "burger") is None  # matched as the name checks match words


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


def test_an_english_answer_is_left_as_it_is():
    assert ac.fix_place_words("You paid $9.00 at la Rotisserie.", ["Rotisserie"], TABLE) == (
        "You paid $9.00 at la Rotisserie.")
