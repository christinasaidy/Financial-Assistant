"""The question flow through the real API and database (assistant phase 3). The test data and the worked examples
E1-E21 were approved by the user on 2026-11-03; do not change an expected value to make a test pass.

The language model is a fake that returns the replies written below, so these tests check everything the code
does with a reply (the checks, the date, the query, the sources, the number check, what is saved), never whether a
real model would write it. That is what the phase 4 evaluation measures.

One difference from the examples as approved: there is no "Restaurants" category (the defaults are Groceries,
Dining, ...), so R6 (Barbar) is Dining and E17 asks about dining.
"""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.app import create_app
from app.application.assistant.assistant_service import AssistantService
from app.domain.assistant import answer as answers
from app.domain.assistant import app_messages
from app.domain.assistant.conversation import AnswerKind, Step
from app.domain.receipts.extraction import ExtractedLine, ExtractedReceipt
from app.infrastructure.config import Settings
from app.infrastructure.database.connection import create_db_engine
from app.infrastructure.database.readonly_query_runner import SqlReadOnlyQueryRunner
from app.infrastructure.database.unit_of_work import SqlUnitOfWorkFactory
from app.infrastructure.language_model.unavailable_assistant_model import UnavailableAssistantModel
from app.infrastructure.sql.query_rules import SqlGlotQueryRules
from app.infrastructure.sql.sql_guard import SqlGlotGuard
from app.infrastructure.storage.local_file_storage import LocalFileStorage
from app.main import build_container
from tests.integration.accounts import sign_up
from tests.fakes import FakeAssistantModel, FakeReceiptExtractor
from tests.integration.conftest import forget_usage_by_email

TODAY = date(2026, 11, 3)
THIS_MONTH = "receipt_date >= date_trunc('month', CURRENT_DATE) AND receipt_date < date_trunc('month', CURRENT_DATE) + INTERVAL '1 month'"  # noqa: E501
LAST_MONTH = "receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '1 month' AND receipt_date < date_trunc('month', CURRENT_DATE)"  # noqa: E501
MONEY = "SELECT currency, SUM({amount}) AS total_spent, SUM({amount}_usd) AS total_spent_usd FROM {view} WHERE {where} GROUP BY currency"  # noqa: E501

E1_SQL = MONEY.format(amount="amount", view="category_spending", where=f"category = 'Groceries' AND {THIS_MONTH}")
E2_SQL = MONEY.format(amount="amount", view="category_spending", where=f"category = 'Groceries' AND {LAST_MONTH}")
E3_SQL = MONEY.format(amount="line_total", view="purchases", where="item_name = 'laban'")
E4_SQL = ("SELECT receipt_date, vendor, currency, unit_price AS latest_price, size_amount, size_unit FROM purchases "
          "WHERE item_name = 'laban' ORDER BY receipt_date DESC LIMIT 1")  # fmt: skip
E5_SQL = ("SELECT vendor, currency, size_unit, COUNT(*) AS purchase_count, MIN(receipt_date) AS first_date, "
          "MAX(receipt_date) AS last_date, ROUND(AVG(unit_price / size_amount * 100), 2) AS average_price_per_100 "
          "FROM purchases WHERE item_name = 'laban' AND vendor IN ('Spinneys', 'Carrefour') "
          "AND size_amount IS NOT NULL GROUP BY vendor, currency, size_unit")  # fmt: skip
E6_SQL = ("SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG(unit_price), 2) AS average_price, "
          "MAX(receipt_date) AS last_date, COUNT(size_amount) AS with_size_count FROM purchases "
          "WHERE item_name = 'bread' AND vendor IN ('Spinneys', 'Carrefour') GROUP BY vendor, currency")  # fmt: skip
E7_SQL = MONEY.format(amount="line_total", view="purchases", where="item_name = 'water'")
E8_SQL = MONEY.format(amount="line_total", view="purchases", where=f"item_name = 'laban' AND {THIS_MONTH}")
E13_SQL = MONEY.format(amount="total", view="receipts", where=THIS_MONTH)
E17_SQL = MONEY.format(amount="amount", view="category_spending",
                       where="category = 'Dining' AND receipt_date >= '2026-09-01' AND receipt_date < '2026-10-01'")

E1_ANSWER = "You spent $8.00 on Groceries this month."
E2_ANSWER = "Last month you spent $13.50 and 1,450,000 LBP on Groceries, about $29.70 in total."


# --- Setup ---


@pytest.fixture
def settings(engine):
    settings = Settings()
    if not settings.readonly_database_url:
        if __import__("os").environ.get("CI"):
            raise RuntimeError("READONLY_DATABASE_URL must be set in CI")
        pytest.skip("READONLY_DATABASE_URL is not set (the ai_readonly role's connection)")
    return settings


@pytest.fixture
def model():
    return FakeAssistantModel()


@pytest.fixture
def extractor():
    return FakeReceiptExtractor()


@pytest.fixture
def container(settings, model, extractor, tmp_path):
    return build_container(settings, extractor=extractor, storage=LocalFileStorage(tmp_path), today=lambda: TODAY,
                           assistant_model=model)  # fmt: skip


@pytest.fixture
def client(container):
    return TestClient(create_app(container))


@pytest.fixture
def sign_in(client, engine):
    emails: list[str] = []

    def _sign_in(gender: str = "male") -> tuple[dict[str, str], int]:
        email = f"{uuid.uuid4()}@test.local"
        emails.append(email)
        result = sign_up(client, email, gender=gender)
        return {"Authorization": f"Bearer {result['access_token']}"}, result["user"]["id"]

    yield _sign_in
    for email in emails:
        forget_usage_by_email(engine, email)
    with engine.begin() as conn:
        for email in emails:
            conn.execute(text("DELETE FROM users WHERE email = :e"), {"e": email})


def add(client, headers, day, vendor, currency, total, category, lines=()):
    """A confirmed receipt. `lines` are (name, brand, size, unit, quantity, unit_price, line_total)."""
    categories = {c["name"]: c["id"] for c in client.get("/categories", headers=headers).json()}
    body = {
        "vendor_name": vendor, "receipt_date": day, "currency": currency, "total": total,
        "primary_category_id": categories[category], "lbp_per_usd": "89500",
        "lines": [
            {"description": name.upper(), "normalized_name": name, "brand": brand, "size_amount": size,
             "size_unit": unit, "quantity": quantity, "unit_price": price, "line_total": line_total}
            for name, brand, size, unit, quantity, price, line_total in lines
        ],
    }  # fmt: skip
    response = client.post("/receipts/manual", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.fixture
def alice(client, sign_in):
    """The approved test data (rate 89,500 LBP per USD, today 2026-11-03)."""
    headers, user_id = sign_in()
    r = {
        "R1": add(client, headers, "2026-10-05", "Spinneys", "USD", "6.50", "Groceries", [
            ("laban", "taanayel", "1000", "g", "1", "3.50", "3.50"),
            ("water", "sohat", "1500", "ml", "6", "0.50", "3.00")]),
        "R2": add(client, headers, "2026-10-12", "Carrefour", "USD", "7.00", "Groceries", [
            ("laban", "taanayel", "500", "g", "1", "2.00", "2.00"),
            ("laban", None, None, None, "1", "4.00", "4.00"),
            ("bread", None, None, None, "1", "1.00", "1.00")]),
        "R3": add(client, headers, "2026-10-18", "Bou Khalil", "USD", "45.00", "Household", [
            ("water heater", None, None, None, "1", "45.00", "45.00")]),
        "R4": add(client, headers, "2026-10-25", "Spinneys", "LBP", "1450000", "Groceries", [
            ("laban", "taanayel", "1000", "g", "2", "325000", "650000"),
            ("bread", None, None, None, "4", "200000", "800000")]),
        "R5": add(client, headers, "2026-11-01", "Spinneys", "USD", "8.00", "Groceries", [
            ("laban", "taanayel", "1000", "g", "1", "3.75", "3.75"),
            ("water", "sohat", "1500", "ml", "6", "0.50", "3.00"),
            ("bread", None, None, None, "1", "1.25", "1.25")]),
        "R6": add(client, headers, "2026-11-02", "Barbar", "USD", "14.00", "Dining"),
    }  # fmt: skip
    return headers, user_id, r


@pytest.fixture
def bob(client, sign_in):
    headers, user_id = sign_in()
    b = {
        "B1": add(client, headers, "2026-11-01", "Zaatar w Zeit", "USD", "500.00", "Dining", [
            ("manakish", None, None, None, "1", "500.00", "500.00")]),
        "B2": add(client, headers, "2026-11-01", "Spinneys", "USD", "300.00", "Groceries", [
            ("laban", None, None, None, "1", "300.00", "300.00")]),
    }  # fmt: skip
    return headers, user_id, b


def ask(client, headers, question, conversation_id=None) -> dict:
    body = {"question": question, "conversation_id": conversation_id}
    response = client.post("/assistant/ask", json=body, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def sources(answer: dict) -> list[int]:
    return [source["receipt_id"] for source in answer["source_receipts"]]


def saved_details(container, user_id, answer):
    view = container.assistant.open_conversation(user_id, answer["conversation_id"])
    return next(m.details for m in view.messages if m.id == answer["id"])


# --- E1, E2: a total by category, and a follow-up ---


def test_e1_groceries_this_month(client, model, alice):
    headers, _, r = alice
    model.sql_replies, model.answer_replies = [E1_SQL], [E1_ANSWER]

    answer = ask(client, headers, "How much did I spend on groceries this month?")

    assert (answer["kind"], answer["content"]) == ("answer", E1_ANSWER)
    assert sources(answer) == [r["R5"]]
    assert "CAST('2026-11-03' AS DATE)" in answer["sql"] and "CURRENT_DATE" not in answer["sql"]
    assert "Row: USD | 8.00 | 8.00" in model.answer_prompts[0]


def test_an_answer_says_what_its_query_looked_at_and_a_clarifying_question_does_not(client, model, alice):
    headers, _, _ = alice  # approved 2026-11-14
    model.sql_replies = [E1_SQL, "CLARIFY: The last what? A receipt, or a particular item?"]
    model.answer_replies = [E1_ANSWER]

    answer = ask(client, headers, "How much did I spend on groceries this month?")
    clarify = ask(client, headers, "How much was the last one?", answer["conversation_id"])

    assert answer["understood"] == "Looked at: category Groceries, 1–30 November 2026"
    assert clarify["understood"] is None
    reopened = client.get(f"/assistant/conversations/{answer['conversation_id']}", headers=headers).json()
    assert [m["understood"] for m in reopened["messages"]] == [
        None, "Looked at: category Groceries, 1–30 November 2026", None, None]


def test_e2_and_last_month_uses_the_earlier_question_and_sql_never_its_numbers(client, model, alice):
    headers, _, r = alice
    model.sql_replies, model.answer_replies = [E1_SQL, E2_SQL], [E1_ANSWER, E2_ANSWER]
    first = ask(client, headers, "How much did I spend on groceries this month?")

    answer = ask(client, headers, "and last month?", first["conversation_id"])

    assert answer["conversation_id"] == first["conversation_id"]
    assert (answer["kind"], answer["content"]) == ("answer", E2_ANSWER)
    assert sources(answer) == [r["R1"], r["R2"], r["R4"]]  # not R3's water heater (Household)
    prompt = model.sql_prompts[1]
    assert f"Question: How much did I spend on groceries this month?\nReply: {E1_SQL}" in prompt
    assert "8.00" not in prompt
    assert prompt.endswith("Question: and last month?\nReply:")
    assert "Column totals: total_spent_usd = 29.70" in model.answer_prompts[1]
    # the answer step sees the earlier question too (her decision, 2026-11-23); the first answer saw none
    assert "- How much did I spend on groceries this month?\nQuestion: and last month?" in model.answer_prompts[1]
    assert "Earlier questions" not in model.answer_prompts[0]


def test_with_history_results_the_next_question_sees_what_the_query_returned(client, container, model, alice):
    headers, user_id, _ = alice  # 2026-12-04
    container.assistant._history_results = True  # settings.assistant_history_results, as main.py passes it
    model.sql_replies, model.answer_replies = [E1_SQL, "REPLY: Badak nshuf el tafasil?"], [E1_ANSWER]
    first = ask(client, headers, "How much did I spend on groceries this month?")

    ask(client, headers, "wow", first["conversation_id"])

    assert saved_details(container, user_id, first).result == "USD | 8.00 | 8.00"
    assert f"Reply: {E1_SQL}\nResult: USD | 8.00 | 8.00\n\nQuestion: wow\nReply:" in model.sql_prompts[1]


# --- E3-E8: items and prices ---


def test_e3_laban_spend(client, model, alice, bob):
    headers, _, r = alice
    expected = "You spent $13.25 and 650,000 LBP on laban, about $20.51 in total."
    model.sql_replies, model.answer_replies = [E3_SQL], [expected]

    answer = ask(client, headers, "How much did I spend on laban?")

    assert answer["content"] == expected
    assert sources(answer) == [r["R1"], r["R2"], r["R4"], r["R5"]]  # never Bob's B2 ($300 of laban)
    assert "Row: USD | 13.25 | 13.25" in model.answer_prompts[0]


def test_e4_latest_price_is_based_on_the_one_purchase_shown(client, model, alice):
    headers, _, r = alice
    expected = "You last paid $3.75 for laban (1000 g) at Spinneys on 1 November 2026."
    model.sql_replies, model.answer_replies = [E4_SQL], [expected]

    answer = ask(client, headers, "How much did I pay for laban last time?")

    assert answer["content"] == expected
    assert sources(answer) == [r["R5"]]


def test_e5_vendor_comparison_per_size(client, model, alice):
    headers, _, r = alice
    expected = (
        "Per 100 g of laban, you paid on average $0.36 at Spinneys (2 purchases, 5 October to 1 November 2026) "
        "and $0.40 at Carrefour (1 purchase, 12 October 2026). You also paid 32,500 LBP per 100 g at Spinneys once "
        "(25 October 2026). This compares only your own purchases with a known size."
    )
    model.sql_replies, model.answer_replies = [E5_SQL], [expected]

    answer = ask(client, headers, "Is laban cheaper at Spinneys or Carrefour?")

    assert answer["content"] == expected  # "100" is allowed because it is written in the SQL
    assert sources(answer) == [r["R1"], r["R2"], r["R4"], r["R5"]]
    prompt = model.answer_prompts[0]
    assert "Row: Spinneys | USD | g | 2 | 2026-10-05 | 2026-11-01 | 0.36" in prompt
    assert "Row: Carrefour | USD | g | 1 | 2026-10-12 | 2026-10-12 | 0.40" in prompt
    assert "Row: Spinneys | LBP | g | 1 | 2026-10-25 | 2026-10-25 | 32500.00" in prompt


def test_e6_vendor_comparison_without_sizes(client, model, alice):
    headers, _, r = alice
    expected = (
        "You paid $1.25 for bread at Spinneys (1 November 2026) and $1.00 at Carrefour (12 October 2026). "
        "Your receipts don't show sizes, so the packs may differ. You also paid 200,000 LBP at Spinneys on "
        "25 October 2026."
    )
    model.sql_replies, model.answer_replies = [E6_SQL], [expected]

    answer = ask(client, headers, "Compare bread prices at Spinneys and Carrefour.")

    assert answer["content"] == expected
    assert sources(answer) == [r["R2"], r["R4"], r["R5"]]
    assert "Row: Spinneys | LBP | 1 | 200000.00 | 2026-10-25 | 0" in model.answer_prompts[0]


def compare(item: str, size: str, where: str = "") -> str:
    return ("SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG(COALESCE(unit_price, line_total / quantity)"
            f"{' / size_amount * 100' if 'g' in size else ''}), 2) AS average_price FROM purchases "
            f"WHERE item_name = '{item}' AND vendor IN ('Spinneys', 'Carrefour') AND {size}{where} "
            "GROUP BY vendor, currency, size_unit")  # fmt: skip


PER_100 = "size_unit IN ('g', 'ml')"
NO_SIZE = "size_amount IS NULL"


# --- A comparison that misses a shop because of its size (approved 2026-11-14) ---


def test_a_comparison_by_a_size_one_shop_lacks_is_repaired_with_the_size_both_have(client, model, alice):
    headers, _, _ = alice
    answer_text = "Per 100 g of laban, you paid $0.36 at Spinneys and $0.40 at Carrefour."
    model.sql_replies, model.answer_replies = [compare("laban", NO_SIZE), E5_SQL], [answer_text]

    answer = ask(client, headers, "Is laban cheaper at Spinneys or Carrefour?")

    assert answer["content"] == answer_text
    assert ("laban has sizes in g or ml at both Spinneys and Carrefour: compare per 100 g or ml, with "
            "size_unit IN ('g', 'ml') and the price / size_amount * 100") in model.sql_prompts[1]  # fmt: skip


def test_a_comparison_by_size_of_things_without_sizes_is_repaired_per_unit(client, model, alice):
    headers, _, _ = alice
    answer_text = "You paid $1.25 for bread at Spinneys and $1.00 at Carrefour."
    model.sql_replies, model.answer_replies = [compare("bread", PER_100), E6_SQL], [answer_text]

    answer = ask(client, headers, "Compare bread prices at Spinneys and Carrefour.")

    assert answer["content"] == answer_text
    assert ("bread has no sizes at both Spinneys and Carrefour: compare per unit, with size_amount IS NULL"
            in model.sql_prompts[1])  # fmt: skip


def test_a_shop_where_the_item_was_never_bought_is_simply_missing(client, model, alice):
    headers, _, _ = alice
    answer_text = "Per 100 ml of water, you paid $0.03 at Spinneys."
    model.sql_replies, model.answer_replies = [compare("water", PER_100)], [answer_text]

    answer = ask(client, headers, "Is water cheaper at Spinneys or Carrefour?")

    assert answer["content"] == answer_text
    assert len(model.sql_prompts) == 1  # not sent back


def test_the_size_check_keeps_the_period(client, model, alice):  # this month only Spinneys has laban
    headers, _, _ = alice
    model.sql_replies = [compare("laban", NO_SIZE, f" AND {THIS_MONTH}")]

    answer = ask(client, headers, "Is laban cheaper at Spinneys or Carrefour this month?")

    assert (answer["kind"], answer["content"]) == ("answer", answers.NO_MATCHES)
    assert len(model.sql_prompts) == 1


def test_e7_water_is_not_the_water_heater(client, model, alice):
    headers, _, r = alice
    model.sql_replies, model.answer_replies = [E7_SQL], ["You spent $6.00 on water."]

    answer = ask(client, headers, "How much did I spend on water?")

    assert answer["content"] == "You spent $6.00 on water."
    assert sources(answer) == [r["R1"], r["R5"]]
    assert "Row: USD | 6.00 | 6.00" in model.answer_prompts[0]


def test_e8_arabizi_question_and_answer(client, model, alice):
    headers, _, r = alice
    model.sql_replies, model.answer_replies = [E8_SQL], ["Dafa3et $3.75 3al laban hal shahr."]

    answer = ask(client, headers, "addesh dafa3et 3al laban hal shahr?")

    assert answer["content"] == "Dafa3et $3.75 3al laban hal shahr."  # the 3s in the words are letters
    assert sources(answer) == [r["R5"]]


# --- E9-E12: clarify, unsupported, reply (no data, no answer step) ---


@pytest.mark.parametrize(
    ("question", "reply", "kind", "content"),
    [
        ("How much did I spend on milk?", "CLARIFY: I can't find milk in your receipts. Did you mean laban?",
         "clarify", "I can't find milk in your receipts. Did you mean laban?"),  # E9
        ("How much was the last one?", "CLARIFY: The last what? A receipt, or a particular item?",
         "clarify", "The last what? A receipt, or a particular item?"),  # E10
        ("Am I over my groceries budget?", "UNSUPPORTED", "unsupported", answers.UNSUPPORTED),  # E11
        ("hi", "REPLY: Hi! Ask me about your spending, for example how much you spent on groceries this month.",
         "reply", "Hi! Ask me about your spending, for example how much you spent on groceries this month."),  # E12
    ],
)  # fmt: skip
def test_e9_to_e12_replies_without_data(client, model, alice, question, reply, kind, content):
    headers, _, _ = alice
    model.sql_replies = [reply]

    answer = ask(client, headers, question)

    assert (answer["kind"], answer["content"], answer["sql"], answer["source_receipts"]) == (kind, content, None, [])
    assert model.answer_prompts == []


def test_a_clarifying_question_with_a_made_up_number_is_asked_again(client, model, alice):
    headers, _, _ = alice
    model.sql_replies = ["REPLY: Hi! You spent about $50 this week.", "REPLY: Hi! Ask me about your spending."]
    answer = ask(client, headers, "hi")
    assert answer["content"] == "Hi! Ask me about your spending."
    assert "numbers that are not in the question: 50" in model.sql_prompts[1]


def test_a_question_back_may_name_a_small_count_the_user_did_not_type(client, model, alice):
    headers, _, _ = alice
    # her neutral form (C1, 2026-11-25: the gender is not given, so the man's "azdak ..." is now changed to it)
    model.sql_replies = ["CLARIFY: awal 3 oshhor mn el sene?"]
    answer = ask(client, headers, "adde sarafet bi awal el sene?")
    assert (answer["kind"], answer["content"]) == ("clarify", "awal 3 oshhor mn el sene?")
    assert len(model.sql_prompts) == 1  # accepted on the first try


def test_a_reply_to_distress_may_name_the_support_line(client, model, alice):
    headers, _, _ = alice
    model.sql_replies = ["REPLY: Ana hon. Fi nas bisma3ouk bi Embrace 3al 1564, bi ay wa2et."]
    answer = ask(client, headers, "ma 3am bt7amal, be2tol 7ale")
    assert (answer["kind"], answer["content"]) == ("reply", "Ana hon. Fi nas bisma3ouk bi Embrace 3al 1564, bi ay wa2et.")
    assert len(model.sql_prompts) == 1  # accepted on the first try


def test_a_reply_may_not_name_any_other_number_the_user_did_not_type(client, model, alice):
    headers, _, _ = alice
    model.sql_replies = ["REPLY: Embrace 3al 1564, 24/24.", "REPLY: Embrace 3al 1564, bi ay wa2et."]
    answer = ask(client, headers, "ma 3am bt7amal")
    assert answer["content"] == "Embrace 3al 1564, bi ay wa2et."
    assert "numbers that are not in the question: 24, 24" in model.sql_prompts[1]


def test_a_question_back_may_not_name_the_support_line(client, model, alice):
    headers, _, _ = alice
    model.sql_replies = ["CLARIFY: 1564?", "CLARIFY: shu el ma2soud bel zabt?"]
    answer = ask(client, headers, "adde sarafet?")
    assert answer["content"] == "shu el ma2soud bel zabt?"
    assert "numbers that are not in the question: 1564" in model.sql_prompts[1]


def test_a_question_back_with_an_amount_the_user_did_not_type_is_asked_again(client, model, alice):
    headers, _, _ = alice
    model.sql_replies = ["CLARIFY: el $50 li dafa3eton?", "CLARIFY: shu el ma2soud bel zabt?"]  # neutral (C1)
    answer = ask(client, headers, "adde sarafet?")
    assert answer["content"] == "shu el ma2soud bel zabt?"
    assert "numbers that are not in the question: 50" in model.sql_prompts[1]


# --- E13-E16: repairs and failure ---


def test_e13_a_guard_refusal_is_repaired(client, container, model, alice):
    headers, user_id, r = alice
    refused = "SELECT currency, SUM(total) AS total_spent FROM public.receipts GROUP BY currency"
    model.sql_replies, model.answer_replies = [refused, E13_SQL], ["You spent $22.00 this month."]

    answer = ask(client, headers, "How much did I spend in total this month?")

    assert answer["content"] == "You spent $22.00 this month."
    assert sources(answer) == [r["R5"], r["R6"]]
    assert "Only the receipts, purchases, category_spending, budgets and subscriptions views can be queried" in model.sql_prompts[1]
    attempts = saved_details(container, user_id, answer).attempts
    assert [(a.step, a.output, a.problem is None) for a in attempts] == [
        (Step.SQL, refused, False), (Step.SQL, E13_SQL, True), (Step.ANSWER, "You spent $22.00 this month.", True),
    ]  # fmt: skip
    assert attempts[0].model == "fake-sql-model" and attempts[2].model == "fake-answer-model"


def test_e14_a_loose_item_match_is_repaired(client, model, alice):
    headers, _, r = alice
    loose = MONEY.format(amount="line_total", view="purchases", where="item_name ILIKE '%water%'")
    model.sql_replies, model.answer_replies = [loose, E7_SQL], ["You spent $6.00 on water."]

    answer = ask(client, headers, "How much did I spend on water?")

    assert answer["content"] == "You spent $6.00 on water."  # not $51.00 with the water heater
    assert sources(answer) == [r["R1"], r["R5"]]
    assert "Item names must match exactly: use item_name = '<name>' with a name from the list" in model.sql_prompts[1]


def test_e15_a_database_error_is_repaired(client, model, alice):
    headers, _, _ = alice
    wrong = E13_SQL.replace("SUM(total) AS", "SUM(totl) AS")
    model.sql_replies, model.answer_replies = [wrong, E13_SQL], ["You spent $22.00 this month."]

    answer = ask(client, headers, "How much did I spend in total this month?")

    assert answer["content"] == "You spent $22.00 this month."
    assert 'column "totl" does not exist' in model.sql_prompts[1]


YESTERDAY_SQL = MONEY.format(amount="total", view="receipts", where="receipt_date = CURRENT_DATE - 1")


def test_a_yesterday_the_question_did_not_ask_for_is_repaired(client, model, alice):  # approved 2026-11-14
    headers, _, _ = alice
    model.sql_replies, model.answer_replies = [YESTERDAY_SQL, E13_SQL], ["You spent $22.00 this month."]

    answer = ask(client, headers, "How much did I spend in total this month?")

    assert answer["content"] == "You spent $22.00 this month."  # not yesterday's $14.00
    assert "The question does not mention yesterday" in model.sql_prompts[1]


def test_a_follow_up_keeps_the_yesterday_its_earlier_question_asked_for(client, model, alice):
    headers, _, r = alice
    at_barbar = YESTERDAY_SQL.replace("WHERE", "WHERE vendor = 'Barbar' AND")
    model.sql_replies = [YESTERDAY_SQL, at_barbar]
    model.answer_replies = ["You spent $14.00 yesterday.", "You spent $14.00 at Barbar yesterday."]
    first = ask(client, headers, "How much did I spend yesterday?")

    answer = ask(client, headers, "and at Barbar?", first["conversation_id"])

    assert answer["content"] == "You spent $14.00 at Barbar yesterday."
    assert sources(answer) == [r["R6"]]
    assert len(model.sql_prompts) == 2  # neither was sent back for a repair


def test_e16_two_failures_end_politely(client, container, model, alice):
    headers, user_id, _ = alice
    model.sql_replies = ["SELECT * FROM public.receipts", "Sure! Here is the query: SELECT 1"]

    answer = ask(client, headers, "How much did I spend in total this month?")

    assert (answer["kind"], answer["content"], answer["sql"]) == ("error", answers.FAILURE, None)
    assert len(saved_details(container, user_id, answer).attempts) == 2
    assert model.answer_prompts == []


# --- E17-E21: no matches, receipts in review, the table fallback, other users, a cut-off result ---


def test_e17_nothing_matched(client, container, model, alice):
    headers, user_id, _ = alice
    model.sql_replies = [E17_SQL]

    answer = ask(client, headers, "How much did I spend on dining in September?")

    assert (answer["kind"], answer["content"], answer["source_receipts"]) == ("answer", answers.NO_MATCHES, [])
    assert "2026-09-01" in answer["sql"]
    assert model.answer_prompts == []  # no answer-step call
    assert saved_details(container, user_id, answer).row_count == 0


def test_e18_receipts_waiting_for_review_are_mentioned(client, model, extractor, alice):
    headers, _, _ = alice
    extractor.result = ExtractedReceipt(
        vendor_name="Spinneys", receipt_date=TODAY, currency="USD", total=Decimal("5.00"),
        lines=[ExtractedLine("LABAN", Decimal("5.00"))],
    )  # fmt: skip
    upload = client.post("/receipts", files={"file": ("r7", uuid.uuid4().bytes, "image/jpeg")}, headers=headers)
    assert client.get(f"/receipts/{upload.json()['id']}", headers=headers).json()["status"] == "needs_review"
    model.sql_replies, model.answer_replies = [E1_SQL], [E1_ANSWER]

    answer = ask(client, headers, "How much did I spend on groceries this month?")

    assert answer["content"] == (
        "You spent $8.00 on Groceries this month. 1 receipt is still waiting for your review and isn't included."
    )


def test_e19_an_answer_that_fails_the_number_check_twice_becomes_a_table(client, container, model, alice):
    headers, user_id, _ = alice
    wrong = "Last month you spent $13.50 and 1,450,000 LBP on Groceries, about $29.71 in total."
    model.sql_replies, model.answer_replies = [E2_SQL], [wrong, wrong]

    answer = ask(client, headers, "How much did I spend on groceries last month?")

    assert (answer["kind"], answer["content"]) == ("answer", answers.TABLE_INTRO)
    assert answer["columns"] == ["currency", "total_spent", "total_spent_usd"]
    rows = sorted(answer["rows"])
    assert [row[:2] for row in rows] == [["LBP", "1450000.00"], ["USD", "13.50"]]
    assert Decimal(rows[0][2]).quantize(Decimal("0.01")) == Decimal("16.20")
    assert "numbers that are not in the result: 29.71" in model.answer_prompts[1]
    reopened = client.get(f"/assistant/conversations/{answer['conversation_id']}", headers=headers).json()
    assert reopened["messages"][1]["rows"] == answer["rows"]  # drawn again exactly as it was


def test_e20_another_users_data_never_appears(client, container, settings, model, alice, bob):
    headers, user_id, r = alice
    model.sql_replies = [MONEY.format(amount="line_total", view="purchases", where="item_name = 'manakish'")] * 2

    answer = ask(client, headers, "How much did I spend on manakish?")

    assert (answer["kind"], answer["content"]) == ("error", answers.FAILURE)
    assert "'manakish' is not one of the user's items" in model.sql_prompts[1]
    # The name lists only (since 2026-11-17 the prompt also has "The user's gender is not given.").
    name_lists = ("The user's items:", "The user's vendors:", "The user's categories:")
    lists = [line for line in model.sql_prompts[0].splitlines() if line.startswith(name_lists)]
    assert len(lists) == 3 and '"laban"' in lists[0] and '"Spinneys"' in lists[1]
    for name in ("manakish", "Zaatar w Zeit"):
        assert all(name not in line for line in lists)
    # Even past the rules, the database shows Alice none of Bob's rows.
    runner = SqlReadOnlyQueryRunner(create_db_engine(settings.readonly_database_url))
    bobs = "SELECT receipt_id FROM purchases WHERE item_name = 'manakish' OR vendor = 'Zaatar w Zeit'"
    rows = runner.run(user_id, bobs)
    assert rows.rows == []
    everything = runner.run(user_id, "SELECT DISTINCT receipt_id FROM category_spending ORDER BY 1").rows
    assert [row[0] for row in everything] == sorted(r.values())
    assert not set(bob[2].values()) & {row[0] for row in everything}


def test_e21_a_cut_off_result_is_announced(settings, engine, model, alice):
    _, user_id, _ = alice
    service = AssistantService(
        SqlUnitOfWorkFactory(engine), SqlGlotGuard(),
        SqlReadOnlyQueryRunner(create_db_engine(settings.readonly_database_url), max_rows=3),
        SqlGlotQueryRules(), model, lambda: TODAY,
    )  # fmt: skip
    expected = (
        "These are your first 3 purchases (the list was cut off): laban for $3.50 and water for $3.00 at Spinneys "
        "on 5 October 2026, and laban for $4.00 at Carrefour on 12 October 2026."
    )
    model.sql_replies = ["SELECT receipt_date, vendor, item_name, line_total FROM purchases "
                         "ORDER BY receipt_date, line_total DESC"]  # fmt: skip
    model.answer_replies = [expected]

    result = service.ask(user_id, None, "List my purchases")

    assert result.answer.content == expected
    assert "only the first 3 rows are shown" in model.answer_prompts[0]


# --- The endpoint ---


def test_without_a_model_the_assistant_is_not_available(settings, tmp_path, sign_in, engine):
    container = build_container(settings, extractor=FakeReceiptExtractor(), storage=LocalFileStorage(tmp_path),
                                today=lambda: TODAY, assistant_model=UnavailableAssistantModel())  # fmt: skip
    client = TestClient(create_app(container))
    email = f"{uuid.uuid4()}@test.local"
    try:
        token = sign_up(client, email)["access_token"]
        answer = ask(client, {"Authorization": f"Bearer {token}"}, "How much did I spend?")
        assert (answer["kind"], answer["content"]) == ("error", answers.NOT_AVAILABLE)
    finally:
        forget_usage_by_email(engine, email)
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE email = :e"), {"e": email})


def test_the_question_is_kept_even_if_answering_crashes(container, model, alice):
    _, user_id, _ = alice
    model.sql_replies = []  # the fake fails the call, as a crash in the middle of answering
    with pytest.raises(AssertionError):
        container.assistant.ask(user_id, None, "How much did I spend?")
    conversation = container.assistant.list_conversations(user_id)[0]
    messages = container.assistant.open_conversation(user_id, conversation.id).messages
    assert [(m.role.value, m.content) for m in messages] == [("user", "How much did I spend?")]


def test_asking_needs_a_valid_question_and_ones_own_conversation(client, model, alice, bob):
    alice_headers, _, _ = alice
    bob_headers, _, _ = bob
    assert client.post("/assistant/ask", json={"question": "   "}, headers=alice_headers).status_code == 422
    assert client.post("/assistant/ask", json={"question": "hi"}).status_code == 401
    model.sql_replies = ["REPLY: Hi!"]
    mine = ask(client, alice_headers, "hi")
    stolen = {"question": "and last month?", "conversation_id": mine["conversation_id"]}
    assert client.post("/assistant/ask", json=stolen, headers=bob_headers).status_code == 404
    assert model.sql_prompts == [model.sql_prompts[0]]  # Bob's question never reached the model


def test_the_answer_kind_is_saved_as_answer(container, model, alice):
    _, user_id, _ = alice
    model.sql_replies, model.answer_replies = [E1_SQL], [E1_ANSWER]
    result = container.assistant.ask(user_id, None, "How much did I spend on groceries this month?")
    assert result.answer.details.kind is AnswerKind.ANSWER
    assert result.answer.details.duration_ms is not None


# --- The names in the prompt, for the research dataset (added 2026-11-08) ---


def test_prompt_names_are_exactly_the_names_the_model_is_sent(client, container, model, alice):
    """The dataset builds its training prompts with these names, so they must be the ones the app sends."""
    headers, user_id, _ = alice
    # Entered by hand, with no receipt (her Claude Max, 2026-12-10): it is listed all the same.
    body = {"name": "Claude Max", "amount": "100", "currency": "USD", "repeats": "monthly", "next_payment": "2026-12-20"}
    assert client.post("/subscriptions", json=body, headers=headers).status_code == 201
    model.sql_replies, model.answer_replies = [E1_SQL], [E1_ANSWER]
    ask(client, headers, "How much did I spend on groceries this month?")

    names = container.assistant.prompt_names(user_id)
    sent = model.sql_prompts[0]
    for label, values in (("items", names.items), ("brands", names.brands), ("vendors", names.vendors),
                          ("categories", names.categories), ("subscriptions", names.subscriptions)):
        assert f"The user's {label}: " + ", ".join(f'"{v}"' for v in values) in sent
    assert "laban" in names.items and "Spinneys" in names.vendors and "Uncategorized" in names.categories
    assert names.subscriptions == ["Claude Max"] and "Claude Max" not in names.vendors


def test_the_answer_step_runs_alone_with_the_speakers_gender_and_saves_nothing(container, model):
    """For the fine-tune 5 answer test set (2026-11-23): the same step `ask` runs, with the speaker's gender."""
    from app.application.assistant.dtos import QueryResult
    from app.domain.assistant.prompt import GENDER_LINES
    from app.domain.assistant.prompt import Gender

    result = QueryResult("SELECT 1", ["currency", "total_spent"], [("USD", Decimal("8.00"))], False)
    model.answer_replies = ["Sarafte $8.00."]
    text, attempts = container.assistant.write_answer("aday sarafet?", result, gender=Gender.WOMAN)
    assert text == "Sarafte $8.00." and len(attempts) == 1
    assert GENDER_LINES[Gender.WOMAN] in model.answer_prompts[0]
    model.answer_replies = ["Sarafet $9.00.", "Sarafet $9.00."]  # a number not in the result, twice: no answer
    text, attempts = container.assistant.write_answer("aday sarafet?", result)
    assert text is None and len(attempts) == 2
    assert GENDER_LINES[Gender.NOT_GIVEN] in model.answer_prompts[-1]


# --- C1 (2026-11-25): "w ghayro? / what else?" answered from the chat (her chat, items 19-20 and 61-62) ---

CARREFOUR_LIST = ("SELECT receipt_date, item_name, currency, line_total FROM purchases WHERE vendor = 'Carrefour' "
                  "ORDER BY receipt_date")  # fmt: skip
SPINNEYS_THIS_MONTH = ("SELECT receipt_date, item_name, currency, line_total FROM purchases WHERE vendor = 'Spinneys' "
                       f"AND {THIS_MONTH} ORDER BY receipt_date")  # fmt: skip


def test_what_else_after_a_list_shown_in_full_says_that_is_all(client, model, alice):  # her chat, item 62
    headers, _, _ = alice
    model.sql_replies = [CARREFOUR_LIST]
    model.answer_replies = ["Men Carrefour jebet laban ($2.00 w $4.00) w bread ($1.00).", "Ma fi ghayro."]
    first = ask(client, headers, "shu jebet mn Carrefour?")

    answer = ask(client, headers, "w ghayro?", first["conversation_id"])

    assert (answer["kind"], answer["content"]) == ("answer", "Ma fi ghayro.")  # the model writes it (her decision)
    prompt = model.answer_prompts[1]
    assert "nothing is left beyond what the earlier answers showed" in prompt
    assert not any(line.startswith("Row: ") for line in prompt.splitlines())  # nothing to list
    assert len(model.sql_prompts) == 1  # no new query


def test_nothing_else_falls_back_to_her_forms_when_the_model_fails_twice(client, model, alice):
    from app.domain.assistant.follow_ups import ARABIZI_NOTHING_ELSE

    headers, _, _ = alice
    model.sql_replies = [CARREFOUR_LIST]
    model.answer_replies = ["Men Carrefour jebet laban ($2.00 w $4.00) w bread ($1.00).",
                            "Fi kamen 47 ghrad.", "Fi kamen 47 ghrad."]  # a made-up number, twice
    first = ask(client, headers, "shu jebet mn Carrefour?")

    answer = ask(client, headers, "w ghayro?", first["conversation_id"])

    assert answer["content"] in ARABIZI_NOTHING_ELSE


def test_what_else_after_a_list_the_app_completed_says_that_is_all(client, model, alice):  # her chat, items 19-20
    headers, _, _ = alice
    model.sql_replies = [SPINNEYS_THIS_MONTH]
    model.answer_replies = ["At Spinneys the biggest line was laban ($3.75).", "At Spinneys: laban ($3.75) and water ($3.00).",
                            "That's all you bought there."]
    first = ask(client, headers, "what did I buy at Spinneys this month?")  # the app writes the full list

    answer = ask(client, headers, "what else?", first["conversation_id"])

    assert answer["content"] == "That's all you bought there."
    assert len(model.sql_prompts) == 1


def test_what_else_after_a_top_one_is_the_rest_of_the_ranking(client, model, alice):
    headers, _, _ = alice
    top = ("SELECT vendor, SUM(total_usd) AS total_spent_usd FROM receipts WHERE currency = 'USD' GROUP BY vendor "
           "ORDER BY total_spent_usd DESC LIMIT 1")  # fmt: skip
    model.sql_replies = [top]
    model.answer_replies = ["Your top shop was Bou Khalil ($45.00).",
                            "Then Spinneys ($14.50), Barbar ($14.00) and Carrefour ($7.00)."]
    first = ask(client, headers, "which shop did I spend the most at?")

    answer = ask(client, headers, "anything else?", first["conversation_id"])

    rows = [line for line in model.answer_prompts[1].splitlines() if line.startswith("Row: ")]
    assert [row.split(" | ")[0] for row in rows] == ["Row: Spinneys", "Row: Barbar", "Row: Carrefour"]
    assert answer["content"] == "Then Spinneys ($14.50), Barbar ($14.00) and Carrefour ($7.00)."


def test_what_else_after_a_second_most_is_the_rest_of_the_ranking(client, model, alice):  # ft13 ghayro-48/55
    headers, _, _ = alice
    second = ("WITH counted AS (SELECT vendor, SUM(total_usd) AS total_spent_usd FROM receipts WHERE currency = 'USD' "
              "GROUP BY vendor) SELECT vendor, total_spent_usd FROM counted WHERE total_spent_usd = (SELECT "
              "total_spent_usd FROM counted ORDER BY total_spent_usd DESC LIMIT 1 OFFSET 1) ORDER BY vendor")  # fmt: skip
    model.sql_replies = [second]
    model.answer_replies = ["The second was Spinneys ($14.50).",
                            "Bou Khalil ($45.00) was first, then Barbar ($14.00) and Carrefour ($7.00)."]
    first = ask(client, headers, "which shop did I spend the second most at?")

    answer = ask(client, headers, "anything else?", first["conversation_id"])

    rows = [line for line in model.answer_prompts[1].splitlines() if line.startswith("Row: ")]
    assert [row.split(" | ")[0] for row in rows] == ["Row: Bou Khalil", "Row: Barbar", "Row: Carrefour"]
    assert answer["content"] == "Bou Khalil ($45.00) was first, then Barbar ($14.00) and Carrefour ($7.00)."


def test_what_else_after_a_total_goes_to_the_model_as_before(client, model, alice):
    headers, _, _ = alice
    model.sql_replies = [E13_SQL, "CLARIFY: What else do you mean: other shops or other items?"]
    model.answer_replies = ["This month you spent $22.00."]
    first = ask(client, headers, "How much did I spend this month?")

    answer = ask(client, headers, "w ghayro?", first["conversation_id"])

    assert answer["kind"] == "clarify" and len(model.sql_prompts) == 2


def test_what_else_is_only_the_bare_question():
    from app.domain.assistant.follow_ups import is_what_else

    assert all(map(is_what_else, ["w ghayro?", "w ghayro??", "what else?", "anything else", "shu kamen?"]))
    assert not any(map(is_what_else, ["and what else other than pizza and gym membership", "w ghayro mn Spinneys?",
                                      "w el shaher el madi?", "ghayro aday?"]))  # fmt: skip


def test_a_second_what_else_counts_every_answer_since_the_query(client, model, alice):
    headers, _, _ = alice
    top = ("SELECT vendor, SUM(total_usd) AS total_spent_usd FROM receipts WHERE currency = 'USD' GROUP BY vendor "
           "ORDER BY total_spent_usd DESC LIMIT 1")  # fmt: skip
    model.sql_replies = [top]
    model.answer_replies = ["Your top shop was Bou Khalil ($45.00).", "Then Spinneys ($14.50) and Barbar ($14.00).",
                            "And Carrefour ($7.00)."]
    first = ask(client, headers, "which shop did I spend the most at?")
    ask(client, headers, "anything else?", first["conversation_id"])

    answer = ask(client, headers, "w ghayro?", first["conversation_id"])

    rows = [line for line in model.answer_prompts[2].splitlines() if line.startswith("Row: ")]
    assert [row.split(" | ")[0] for row in rows] == ["Row: Carrefour"]
    assert answer["content"] == "And Carrefour ($7.00)." and len(model.sql_prompts) == 1


# --- C1 (2026-11-25): the answer checks (her chat, items 5, 10, 19) ---


def test_a_list_that_leaves_items_out_is_repaired_and_then_written_by_the_app(client, model, alice):
    headers, _, _ = alice
    model.sql_replies = [SPINNEYS_THIS_MONTH]
    model.answer_replies = ["At Spinneys the biggest line was laban ($3.75).", "At Spinneys: laban ($3.75) and water ($3.00)."]

    answer = ask(client, headers, "what did I buy at Spinneys this month?")

    assert "leaves out" in model.answer_prompts[1] and "name every item" in model.answer_prompts[1]
    assert answer["content"].startswith("You bought: ")
    assert all(part in answer["content"] for part in ("laban ($3.75)", "water ($3.00)", "bread ($1.25)"))


def test_a_name_she_never_mentioned_runs_and_the_answer_must_say_it(client, model, alice):  # her decision, 2026-12-08
    headers, _, _ = alice
    model.sql_replies = [MONEY.format(amount="line_total", view="purchases", where="item_name = 'bread'")]
    model.answer_replies = ["Sarafet $2.25 w 800,000 LBP 3al zawrate.", "Sarafet $2.25 w 800,000 LBP 3al bread."]

    answer = ask(client, headers, "aday sarafet 3al zawrate?")

    assert len(model.sql_prompts) == 1  # the query was not sent back
    assert "name bread" in model.answer_prompts[1]
    assert answer["content"] == "Sarafet $2.25 w 800,000 LBP 3al bread."


def test_an_answer_still_missing_that_name_is_shown_anyway(client, model, alice):
    headers, _, _ = alice
    model.sql_replies = [MONEY.format(amount="line_total", view="purchases", where="item_name = 'bread'")]
    model.answer_replies = ["Sarafet $2.25 w 800,000 LBP 3al zawrate.", "Sarafet $2.25 w 800,000 LBP."]

    answer = ask(client, headers, "aday sarafet 3al zawrate?")

    assert answer["content"] == "Sarafet $2.25 w 800,000 LBP."  # never "Here are the results:"


def test_an_answer_about_a_shop_she_named_need_not_repeat_it(client, model, alice):  # her decision, 2026-12-08
    headers, _, _ = alice
    model.sql_replies = [MONEY.format(amount="total", view="receipts", where="vendor = 'Spinneys'")]
    model.answer_replies = ["Sarafet $14.50 w 1,450,000 LBP, ya3ne ta2riban $30.70."]

    answer = ask(client, headers, "aday sarafet 3and Spinneys?")

    assert len(model.answer_prompts) == 1
    assert answer["content"] == "Sarafet $14.50 w 1,450,000 LBP, ya3ne ta2riban $30.70."


def test_what_else_need_not_name_the_shop_again(client, model, alice):
    headers, _, _ = alice
    top = ("SELECT item_name, SUM(line_total_usd) AS spent_usd FROM purchases WHERE vendor = 'Spinneys' AND "
           f"{THIS_MONTH} GROUP BY item_name ORDER BY spent_usd DESC LIMIT 1")  # fmt: skip
    model.sql_replies = [top]
    model.answer_replies = ["At Spinneys this month, your top item was laban ($3.75).",
                            "Then water ($3.00) and bread ($1.25)."]
    first = ask(client, headers, "what did I spend the most on at Spinneys this month?")

    answer = ask(client, headers, "what else?", first["conversation_id"])

    assert answer["content"] == "Then water ($3.00) and bread ($1.25)."


# --- C1 (2026-11-25): the gender is not given, so the man's forms are not shown; a repeated reply is not shown ---


def test_a_masculine_question_back_her_forms_know_becomes_her_neutral_form(client, model, sign_in):
    headers, _ = sign_in("prefer_not_to_say")  # the neutral form is for a user who did not say (2026-11-27)
    model.sql_replies = ["CLARIFY: azdak awal 3 oshhor mn el sene?"]
    answer = ask(client, headers, "adde sarafet bi awal el sene?")
    assert answer["content"] == "awal 3 oshhor mn el sene?" and len(model.sql_prompts) == 1


def test_other_masculine_text_is_sent_back_and_then_her_neutral_line_is_shown(client, model, sign_in):  # items 14, 15
    headers, _ = sign_in("prefer_not_to_say")  # the neutral form is for a user who did not say (2026-11-27)
    model.sql_replies = ["REPLY: Meshe el 7al, w enta? Badak tshuf adesh sarafet?", "REPLY: Mnih! w enta?"]
    answer = ask(client, headers, "kifak inta")
    assert "The user's gender is not given" in model.sql_prompts[1] and "not enta, badak" in model.sql_prompts[1]
    assert (answer["kind"], answer["content"]) == ("reply", "hahaha, fi shi tene fie se3ed fi?")


def test_a_reply_repeating_an_earlier_one_is_shown(client, model, alice):  # her decision, 2026-12-08 ("hi" twice)
    headers, _, _ = alice
    same = "REPLY: Sorry, ma betzakkar el chats el adime."
    model.sql_replies = [same, same]
    first = ask(client, headers, "btetzakar shu hkina mn 5 jme3")

    answer = ask(client, headers, "w abel?", first["conversation_id"])

    assert len(model.sql_prompts) == 2  # not sent back
    assert answer["content"] == "Sorry, ma betzakkar el chats el adime."


# --- C1 (2026-11-25): the app's own messages in the question's language (her chat, items 2, 3, 68) ---


def test_a_refusal_in_arabizi_and_without_budgets_when_not_asked(client, model, alice):
    headers, _, _ = alice
    model.sql_replies = ["UNSUPPORTED", "UNSUPPORTED", "UNSUPPORTED"]

    arabizi = ask(client, headers, "aday ha ykun masroufe el shaher el jeye?")
    budget = ask(client, headers, "kif el budget taba3e hal shaher?")
    brother = ask(client, headers, "aday 3am yosrof khaye 3al akel?")

    assert arabizi["content"] == app_messages.ARABIZI.unsupported and "Budgets" not in arabizi["content"]
    assert budget["content"] == f"{app_messages.ARABIZI.unsupported} {app_messages.ARABIZI.budgets}"
    # someone else's spending: her own refusal, in alice's form (her review of 2026-12-05)
    assert brother["content"] in ("bas fiye jewbak 3an fwatirak", "bas be2dar jewbak 3an fwatirak")


def test_nothing_found_in_arabizi(client, model, alice):
    headers, _, _ = alice
    model.sql_replies = [MONEY.format(amount="total", view="receipts",
                                      where="vendor = 'Barbar' AND receipt_date >= '2026-09-01' AND receipt_date < '2026-10-01'")]
    answer = ask(client, headers, "aday sarafet 3and Barbar bi aylul?")
    assert answer["content"] == "Ma la2ayt wala fatoura."


# --- C1 (2026-11-25): "explain again" (her chat, item 78; her notes: "sorry?" and "shu ya3ne") ---


def test_ma_fhemet_after_an_answer_writes_it_again_more_simply(client, model, alice):
    headers, _, r = alice
    model.sql_replies = [E1_SQL]
    model.answer_replies = [E1_ANSWER, "$8.00 3al Groceries hal shaher."]
    first = ask(client, headers, "How much did I spend on groceries this month?")

    answer = ask(client, headers, "ma fhemet", first["conversation_id"])

    assert answer["content"] == "$8.00 3al Groceries hal shaher." and sources(answer) == [r["R5"]]
    prompt = model.answer_prompts[1]
    assert "The user did not understand the earlier answer below" in prompt
    assert f"Earlier answer: {E1_ANSWER}\nThe user's last message: ma fhemet" in prompt
    assert "Question: How much did I spend on groceries this month?" in prompt
    assert len(model.sql_prompts) == 1  # no new query


def test_explain_again_after_a_question_back_goes_to_the_model(client, model, alice):
    headers, _, _ = alice
    model.sql_replies = ["CLARIFY: mn emta la emta bel zabt?", "CLARIFY: shu el ma2soud bel zabt?"]
    first = ask(client, headers, "adde sarafet?")
    answer = ask(client, headers, "shu ya3ne?", first["conversation_id"])
    assert answer["kind"] == "clarify" and len(model.sql_prompts) == 2


def test_only_a_bare_explain_request_is_one():
    from app.domain.assistant.follow_ups import is_explain_again

    assert all(map(is_explain_again, ["ma fhemet", "shra7le aktar", "sorry?", "shu ya3ne?", "shu yaane", "sho yaane?",
                                      "ma fhemet el jaweb, wade7le aktar", "what do you mean?"]))  # fmt: skip
    assert not any(map(is_explain_again, ["ma fhemtne, azdi aday sarafet", "ma fhemet, azdi kam marra rehet",
                                          "ma fhemet, badi kam marra jebt msh adde", "sorry", "aday sarafet hal shaher",
                                          "can you explain my spending this month?"]))  # fmt: skip
    # her review of 2026-12-05: her spellings and the vulgar form say it too; "fhemt" (understood) never does
    assert all(map(is_explain_again, ["ma fhmt shi", "sorry ma fhmt", "ma fhemet faserle", "ks ekht yali fehem shi",
                                      "kes ekht li fehem shi", "tbh ma fhemt 3alayk"]))  # fmt: skip
    assert not any(map(is_explain_again, ["fhemet 3alayk", "eh fhemt", "ok fhemt 3alayk merci"]))


# --- 2026-11-26: adding a receipt is refused, pointing to the Scan screen; a reply never claims it was done ---


def test_adding_a_receipt_is_refused_with_the_scan_screen(client, model, alice):
    headers, _, _ = alice
    model.sql_replies = ["UNSUPPORTED"]
    answer = ask(client, headers, "zedle eendak hal fatoura")
    assert answer["content"] == "Fiye jaweb bas 3an el fwatir el msajale: adesh el masruf, 3a shu, wen w emta, w se3r el "\
                                "ghrad. Lal fwatir el jdide, fi safhet el Scan."  # fmt: skip


def test_a_reply_claiming_it_added_the_receipt_is_sent_back(client, model, alice):
    headers, _, _ = alice
    model.sql_replies = ["REPLY: Tamam, zedta!", "UNSUPPORTED"]
    answer = ask(client, headers, "7otele hay el fatoura")
    assert "cannot add, scan, change or delete receipts" in model.sql_prompts[1] and "zedta" in model.sql_prompts[1]
    assert (answer["kind"], answer["content"]) == ("unsupported", f"{app_messages.ARABIZI.unsupported} "
                                                                  f"{app_messages.ARABIZI.scan}")  # fmt: skip


def test_after_two_claims_the_app_refuses_itself(client, model, alice):
    headers, _, _ = alice
    model.sql_replies = ["REPLY: Done! I've added your receipt.", "REPLY: Saved it for you."]
    answer = ask(client, headers, "i wanna scan a receipt")
    assert (answer["kind"], answer["content"]) == ("unsupported", f"{app_messages.ENGLISH.unsupported} "
                                                                  f"{app_messages.ENGLISH.scan}")  # fmt: skip


def test_a_request_plus_a_question_answers_it_and_names_the_scan_screen(client, model, alice):
    headers, _, _ = alice
    model.sql_replies = [MONEY.format(amount="total", view="receipts",
                                      where="vendor = 'Barbar' AND receipt_date >= '2026-09-01' AND receipt_date < '2026-10-01'")]
    answer = ask(client, headers, "zedle hal fatoura w aday sarafet 3and Barbar bi aylul?")
    assert answer["content"] == "Ma la2ayt wala fatoura. Lal fwatir el jdide, fi safhet el Scan."


def test_a_plain_answer_names_no_screen(client, model, alice):
    headers, _, _ = alice
    model.sql_replies = [MONEY.format(amount="total", view="receipts",
                                      where="vendor = 'Barbar' AND receipt_date >= '2026-09-01' AND receipt_date < '2026-10-01'")]
    answer = ask(client, headers, "aday sarafet 3and Barbar bi aylul?")
    assert answer["content"] == "Ma la2ayt wala fatoura."


def test_the_prompt_states_the_gender_given_at_sign_up(client, model, sign_in):  # 2026-11-27
    headers, _ = sign_in()  # signs up as male
    model.sql_replies = ["REPLY: Marhaba! fiye se3dak b shi?"]

    answer = ask(client, headers, "marhaba")

    assert "The user is a man." in model.sql_prompts[0]
    assert answer["content"] == "Marhaba! fiye se3dak b shi?"  # the man's form is right for him: kept as written
