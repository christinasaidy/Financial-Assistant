"""The refusal's pointer to the right screen (her call, 2026-11-26): adding or scanning a receipt -> the Scan screen,
changing or deleting one -> the Receipts screen, a budget -> the Budgets screen. Her examples first."""

import pytest
from app.domain.assistant import app_messages
from app.domain.assistant.app_messages import ARABIZI, ENGLISH


@pytest.mark.parametrize("asked", [
    "kif fie zid fwetir", "zedle eendak hal fatoura", "7otele hay el fatoura", "badi 7ot fatoura", "badi zid fatoura",
    "badi fawit fatoura", "Kif ba3mel scan la fatoura?", "fini 7ot hal fatoura?", "sajelle 400$ ajar el beit la hal shaher",
])  # fmt: skip
def test_adding_a_receipt_in_arabizi_points_to_scan(asked):
    assert app_messages.unsupported(asked) == f"{ARABIZI.unsupported} {ARABIZI.scan}"


@pytest.mark.parametrize("asked", ["i wanna scan a receipt", "How do I add a receipt?", "can you upload this receipt",
                                   "How do I scan a receipt?", "add my receipt please"])  # fmt: skip
def test_adding_a_receipt_in_english_points_to_scan(asked):
    assert app_messages.unsupported(asked) == f"{ENGLISH.unsupported} {ENGLISH.scan}"


@pytest.mark.parametrize("asked", ["How do I delete a receipt?", "Can I edit a receipt I added by mistake?",
                                   "how do I delete fatoura?", "shil hal fatoura", "ma7e hal fatoura",
                                   "badi ghayyer hal fatoura"])  # fmt: skip
def test_changing_or_deleting_a_receipt_points_to_receipts(asked):
    messages = app_messages.for_question(asked)
    assert app_messages.unsupported(asked) == f"{messages.unsupported} {messages.receipts}"


@pytest.mark.parametrize("asked", [
    "tab zid kanoun el awal kamen",  # "add December to the answer": no receipt named
    "kif tghayar se3r el burger",  # a price change, not a receipt
    "shil el Netflix mn el total",  # leave Netflix out of the total
    "kam fatoura 3ende hal shaher?",  # a receipt named, but nothing added or changed
    "How can I save more on these receipts?",  # saving money (training refusals)
    "What should i buy to save money on this receipt?",
])  # fmt: skip
def test_other_refusals_point_nowhere(asked):
    assert app_messages.unsupported(asked) == app_messages.for_question(asked).unsupported


def test_a_budget_still_points_to_budgets_and_not_to_scan():
    assert app_messages.unsupported("fini zid el budget taba3 el ajar?") == f"{ARABIZI.unsupported} {ARABIZI.budgets}"


def test_the_lines_are_hers():
    assert ARABIZI.scan == "Lal fwatir el jdide, fi safhet el Scan."  # approved 2026-11-26
    assert ENGLISH.scan == "To add a receipt, see the Scan screen."
    assert ENGLISH.receipts == "To change or delete a receipt, see the Receipts screen."


# --- a request plus a question (2026-11-26): the answer, then the screen's line ---


@pytest.mark.parametrize("asked, line", [
    ("zedle hal fatoura w shu jebet mn Spinneys hal shaher?", ARABIZI.scan),
    ("7otele hay el fatoura, w shu shtarayt mn honik?", ARABIZI.scan),
    ("badi zid fatoura, shu shtrit hal jem3a?", ARABIZI.scan),
    ("shil hal fatoura w shu jebet mn honik?", ARABIZI.receipts),
    ("add this receipt and how much did I spend at Spinneys?", ENGLISH.scan),
])  # fmt: skip
def test_a_request_plus_a_question_names_the_screen(asked, line):
    assert app_messages.receipt_screen(asked) == line


@pytest.mark.parametrize("asked", ["aday sarafet 3and Spinneys w shu jebet?", "tab zid kanoun el awal kamen",
                                   "w shu jebet mn honik?", "shil el Netflix mn el total",
                                   "how many receipts did I add this month?"])  # fmt: skip
def test_a_plain_question_names_no_screen(asked):
    assert app_messages.receipt_screen(asked) is None


@pytest.mark.parametrize("asked", ["how many receipts did I scan last week?", "when did I add my last receipt?",
                                   "have I ever deleted a receipt?"])  # fmt: skip
def test_asking_about_the_past_names_no_screen(asked):
    assert app_messages.receipt_screen(asked) is None


@pytest.mark.parametrize("asked", ["Add up the charger units I purchased today, rather than counting receipts.",
                                   "Add up all my petzone receipts from yesterday.",
                                   "By what percent did my shop receipts change this month from last month?"])
def test_add_up_and_a_change_in_spending_name_no_screen(asked):  # 26 training questions matched before the fix
    assert app_messages.receipt_screen(asked) is None


# --- the natural forms ft6 batch 2 found the first lists missed (2026-11-26) ---


@pytest.mark.parametrize("asked, line", [
    ("baddi zid fatourit Spinneys taba3 mbere7", ARABIZI.scan),
    ("fik tzidle hal fatoura?", ARABIZI.scan),
    ("hotele hal fatoura please", ARABIZI.scan),
    ("badi sajel fatoura jdide", ARABIZI.scan),
    ("fik ta3mel add la hal fatoura?", ARABIZI.scan),
    ("badi a3mel add la fatourit Spinneys taba3 mbere7", ARABIZI.scan),
    ("zedle fetourit Dunkin taba3 lyom", ARABIZI.scan),
    ("add my last receipt from Spinneys", ENGLISH.scan),
    ("please add a new receipt from Total", ENGLISH.scan),
    ("ghayer el total taba3 fatourit Uber", ARABIZI.receipts),
    ("3adelle el fatoura li zedta mbere7", ARABIZI.receipts),
    ("badi edit la fatourit Toters", ARABIZI.receipts),
    ("fik tshil fatourit Dunkin li 7atayta ghalat?", ARABIZI.receipts),
    ("delete hal fatoura pls", ARABIZI.receipts),
    ("Change the total on my Spinneys receipt to $14", ENGLISH.receipts),
    ("Delete my last receipt", ENGLISH.receipts),
])  # fmt: skip
def test_the_forms_batch_2_found_name_their_screen(asked, line):
    assert app_messages.receipt_screen(asked) == line


@pytest.mark.parametrize("asked, line", [
    ("sajele 25$ benzine mbere7", ARABIZI.scan),
    ("fik tzedle hal fatoura?", ARABIZI.scan),
    ("7otoli fatourit el sushi li akalto mbere7", ARABIZI.scan),
    ("hoteli fatourit el sushi li akalto lyom", ARABIZI.scan),
    ("3adele el fatoura li zedta mbere7", ARABIZI.receipts),
    ("m7i el fatoura taba3 Dunkin", ARABIZI.receipts),
    ("sahih el fatoura taba3 O&C, ken fiya 3 kyes msh 2", ARABIZI.receipts),
    ("lghi ekher fatoura sajalta", ARABIZI.receipts),
    ("ghayerle el fatoura taba3 Toters, w adesh sarafet 3and Toters hal shaher?", ARABIZI.receipts),
])  # fmt: skip
def test_her_own_request_forms_name_their_screen(asked, line):  # her batch 2 review, 2026-11-26
    assert app_messages.receipt_screen(asked) == line


@pytest.mark.parametrize("asked", ["how much did my spending change on my Spinneys receipts?",
                                   "how did prices change across receipts", "add up receipts this month",
                                   "3edele el fwatir li 3ande", "tzid el masrouf 3al akel barra?"])  # fmt: skip
def test_the_wider_forms_still_leave_spending_questions_alone(asked):
    assert app_messages.receipt_screen(asked) is None


@pytest.mark.parametrize("asked", ["w marti?", "shu aam yedfa3 khaye 3al akel he shaher", "aday def3a ekhti hal shaher aal akel",
                                   "aday 3am yosrof khaye 3al akel?"])
def test_someone_elses_spending_gets_her_own_refusal_in_the_users_form(asked):  # her review, 2026-12-05
    assert app_messages.unsupported(asked, "man") in ("bas fiye jewbak 3an fwatirak", "bas be2dar jewbak 3an fwatirak")
    assert app_messages.unsupported(asked, "woman") in ("bas fiye jewbik 3an fwatirik", "bas be2dar jewbik 3an fwatirik")
    # no gender given: her refusal with no "you" form (her yes of 2026-12-08; before, the general refusal)
    assert app_messages.unsupported(asked, "not given") in ("bas fiye jaweb 3an el fwatir el msajale hon",
                                                            "bas be2dar jaweb 3an el fwatir el msajale hon")


def test_her_refusal_is_only_for_someone_else_in_arabizi_and_english():  # English since her yes of 2026-12-08
    assert app_messages.unsupported("aday ha ykun masroufe el shaher el jeye?", "woman") == ARABIZI.unsupported
    assert app_messages.unsupported("How much did my wife spend?", "woman") == (
        "I can only answer about your own receipts, not someone else's spending.")


def test_someone_elses_spending_gets_her_refusal_in_every_form():  # her yes of 2026-12-08
    assert app_messages.unsupported("aday sarafet emme?", "woman") in ("bas fiye jewbik 3an fwatirik",
                                                                       "bas be2dar jewbik 3an fwatirik")
    assert app_messages.unsupported("aday sarafet emme?", "man") in ("bas fiye jewbak 3an fwatirak",
                                                                     "bas be2dar jewbak 3an fwatirak")
    neutral = app_messages.unsupported("3tini masruf jarna", "not given")  # her own message (neighbour)
    assert neutral.startswith(("bas fiye jaweb", "bas be2dar jaweb")) and "ak " not in f"{neutral} "
    assert app_messages.unsupported("how much did my dad spend on fuel?", "woman") == (
        "I can only answer about your own receipts, not someone else's spending.")


def test_a_refusal_about_the_user_herself_stays_the_general_one():
    assert app_messages.unsupported("how much will I spend next month?") == app_messages.ENGLISH.unsupported
    assert app_messages.unsupported("aday ha ysir masroufe el shaher el jeye?", "woman") == (
        app_messages.ARABIZI.unsupported)


# Nothing matched (her call, 2026-12-10): said about what the query read, in the language of the question.
@pytest.mark.parametrize(("asked", "sql", "said"), [
    ("shu dafa3et subscription bi oct", "SELECT name, amount FROM subscriptions WHERE next_payment < CURRENT_DATE",
     "Ma la2ayt wala ishtirak."),
    ("adesh ba2ili bel budget?", "SELECT category, remaining FROM budgets WHERE month = '2026-12-01'",
     "Ma la2ayt wala budget."),
    ("kif saret el groceries budget", "SELECT b.remaining FROM purchases p JOIN budgets b ON b.category = p.category",
     "Ma la2ayt wala budget."),
    ("shu sarafet bi 2025", "SELECT SUM(total_usd) FROM receipts WHERE receipt_date < '2026-01-01'",
     "Ma la2ayt wala fatoura."),
    ("When is my Netflix due?", "SELECT next_payment FROM subscriptions WHERE name = 'Netflix'",
     "I couldn't find any subscriptions matching that."),
    ("How much budget is left?", "SELECT remaining FROM budgets", "I couldn't find any budgets matching that."),
    ("How much did I spend in 2025?", "SELECT SUM(total_usd) FROM receipts", ENGLISH.no_matches),
])  # fmt: skip
def test_nothing_matched_is_said_about_what_the_query_read(asked, sql, said):
    assert app_messages.no_matches(asked, sql) == said


def test_a_column_or_category_named_like_a_table_is_not_that_table():
    sql = "SELECT SUM(total_usd) FROM purchases WHERE category = 'Subscriptions'"  # paid on receipts: still a receipt
    assert app_messages.no_matches("shu dafa3et 3al subscriptions", sql) == "Ma la2ayt wala fatoura."
