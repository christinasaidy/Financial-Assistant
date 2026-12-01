"""The Standard assistant adds something paid for with no receipt, confirmed first (D076), end to end against the real
database: propose_receipt saves nothing, confirm_receipt saves only what the user was shown, in their next message,
once; one that repeats becomes a receipt and its subscription. Only the model is scripted; no paid call is made.
"""

import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.app import create_app
from app.infrastructure.config import Settings
from app.infrastructure.storage.local_file_storage import LocalFileStorage
from app.main import build_container
from tests.fakes import (
    FakeAssistantModel,
    FakeReceiptExtractor,
    ScriptedChatModel,
    calls,
    says,
)
from tests.integration.accounts import sign_up
from tests.integration.conftest import forget_usage_by_email

TODAY = date(2026, 11, 23)
ASK = "Should I add Bolt, 300,000 LBP on 22 November 2026, under Transport?"


@pytest.fixture
def make_client(engine, tmp_path):
    settings = Settings()
    if not settings.readonly_database_url:
        pytest.skip("READONLY_DATABASE_URL is needed")

    def _make(model):
        container = build_container(settings, extractor=FakeReceiptExtractor(), storage=LocalFileStorage(tmp_path),
                                    today=lambda: TODAY, assistant_model=FakeAssistantModel(),
                                    standard_model=model)  # fmt: skip
        return TestClient(create_app(container))

    return _make


@pytest.fixture
def sign_in(engine):
    emails: list[str] = []

    def _sign_in(client) -> dict[str, str]:
        email = f"{uuid.uuid4()}@test.local"
        emails.append(email)
        return {"Authorization": f"Bearer {sign_up(client, email, 'Sam', 'female')['access_token']}"}

    yield _sign_in
    for email in emails:
        forget_usage_by_email(engine, email)
    with engine.begin() as conn:
        for email in emails:
            conn.execute(text("DELETE FROM users WHERE email = :e"), {"e": email})


def ask(client, headers, question, **body):
    response = client.post("/assistant/ask", json={"question": question, "assistant_mode": "standard"} | body,
                           headers=headers)  # fmt: skip
    assert response.status_code == 200, response.text
    return response.json()


def receipts(client, headers) -> list[tuple]:
    return [(r["vendor_name"], r["receipt_date"], r["currency"], r["total"])
            for r in client.get("/receipts", headers=headers).json()]  # fmt: skip


def last_result(model):
    """The tool result the model was sent most recently."""
    return next(part for message in reversed(model.requests[-1].messages) for part in reversed(message.parts)
                if hasattr(part, "is_error"))  # fmt: skip


def bolt(**changes):
    return {"shop": "Bolt", "date": "2026-11-22", "amount": "300000", "currency": "LBP", "category": "Transport",
            "what": "ride", "repeats": "once"} | changes  # fmt: skip


def test_a_ride_is_added_only_after_the_user_says_yes(make_client, sign_in):
    model = ScriptedChatModel(
        calls(("t1", "propose_receipt", bolt())), says(ASK),
        calls(("t2", "confirm_receipt", bolt())), says("Done: I've added Bolt, 300,000 LBP, under Transport."),
    )  # fmt: skip
    client = make_client(model)
    headers = sign_in(client)

    first = ask(client, headers, "I took a Bolt yesterday for 300,000 LBP")
    assert first["content"] == ASK
    assert receipts(client, headers) == []  # proposing saves nothing

    second = ask(client, headers, "yes", conversation_id=first["conversation_id"])
    context = model.requests[2].messages[-1].parts[0].text
    assert "[Receipts your previous answer asked the user to confirm]\n- shop 'Bolt' (ride), 2026-11-22" in context
    assert second["content"] == "Done: I've added Bolt, 300,000 LBP, under Transport."
    assert receipts(client, headers) == [("Bolt", "2026-11-22", "LBP", "300000.00")]
    saved = client.get(f"/receipts/{client.get('/receipts', headers=headers).json()[0]['id']}", headers=headers).json()
    assert saved["status"] == "confirmed" and [line["description"] for line in saved["lines"]] == ["ride"]
    assert second["source_receipts"] == [{"receipt_id": saved["id"], "available": True}]


def test_nothing_is_saved_in_the_answer_that_proposed_it(make_client, sign_in):
    model = ScriptedChatModel(calls(("t1", "propose_receipt", bolt()), ("t2", "confirm_receipt", bolt())), says(ASK))
    client = make_client(model)
    headers = sign_in(client)
    ask(client, headers, "I took a Bolt yesterday for 300,000 LBP")
    assert receipts(client, headers) == []
    result = last_result(model)
    assert result.is_error and "did not ask the user to confirm a receipt" in result.content


@pytest.mark.parametrize("other", [{"amount": "350000"}, {"shop": "Uber"}, {"date": "2026-11-21"}, {"repeats": "monthly"}])
def test_only_the_values_the_user_was_shown_are_saved(make_client, sign_in, other):
    model = ScriptedChatModel(calls(("t1", "propose_receipt", bolt())), says(ASK),
                              calls(("t2", "confirm_receipt", bolt(**other))), says("Should I add it?"))  # fmt: skip
    client = make_client(model)
    headers = sign_in(client)
    first = ask(client, headers, "I took a Bolt yesterday for 300,000 LBP")
    ask(client, headers, "yes", conversation_id=first["conversation_id"])
    assert receipts(client, headers) == []
    assert "not the values the user was asked to confirm" in last_result(model).content


def test_confirming_twice_saves_once(make_client, sign_in):
    model = ScriptedChatModel(
        calls(("t1", "propose_receipt", bolt())), says(ASK),
        calls(("t2", "confirm_receipt", bolt()), ("t3", "confirm_receipt", bolt())), says("Done: Bolt is added."),
    )  # fmt: skip
    client = make_client(model)
    headers = sign_in(client)
    first = ask(client, headers, "I took a Bolt yesterday for 300,000 LBP")
    ask(client, headers, "yes", conversation_id=first["conversation_id"])
    assert receipts(client, headers) == [("Bolt", "2026-11-22", "LBP", "300000.00")]


def test_saying_it_was_added_without_confirming_is_sent_back(make_client, sign_in):
    model = ScriptedChatModel(calls(("t1", "propose_receipt", bolt())), says("I've added Bolt for 300,000 LBP."),
                              says(ASK))  # fmt: skip
    client = make_client(model)
    headers = sign_in(client)
    answer = ask(client, headers, "I took a Bolt yesterday for 300,000 LBP")
    assert answer["content"] == ASK  # the false claim was not shown; the model answered again
    assert receipts(client, headers) == []


def test_asking_to_confirm_must_show_the_shop_and_amount(make_client, sign_in):
    model = ScriptedChatModel(calls(("t1", "propose_receipt", bolt())), says("Should I add it?"), says(ASK))
    client = make_client(model)
    headers = sign_in(client)
    assert ask(client, headers, "I took a Bolt yesterday for 300,000 LBP")["content"] == ASK


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"date": "2026-11-24"}, "today or earlier"),
        ({"amount": "300,000"}, "digits only"),
        ({"amount": "4.505", "currency": "USD"}, "digits only"),
        ({"amount": "300000.50"}, "whole number"),
        ({"category": "Rides"}, "one of the user's categories"),
        ({"shop": "  "}, "shop must be"),
    ],
)
def test_wrong_values_are_refused_when_proposed(make_client, sign_in, changes, problem):
    model = ScriptedChatModel(calls(("t1", "propose_receipt", bolt(**changes))), says("Which category?"))
    client = make_client(model)
    headers = sign_in(client)
    ask(client, headers, "add a Bolt ride")
    result = last_result(model)
    assert result.is_error and problem in result.content


def test_something_that_repeats_becomes_a_receipt_and_a_subscription(make_client, sign_in):
    netflix = {"shop": "Netflix", "date": "2026-11-23", "amount": "9.99", "currency": "USD",
               "category": "Subscriptions", "what": "", "repeats": "monthly"}  # fmt: skip
    model = ScriptedChatModel(
        calls(("t1", "propose_receipt", netflix)), says("Should I add Netflix, $9.99 today, every month?"),
        calls(("t2", "confirm_receipt", netflix)), says("Done: Netflix is added, next on 23 December."),
    )  # fmt: skip
    client = make_client(model)
    headers = sign_in(client)
    first = ask(client, headers, "I pay Netflix 9.99 every month, I just paid it")
    ask(client, headers, "yes", conversation_id=first["conversation_id"])
    assert receipts(client, headers) == [("Netflix", "2026-11-23", "USD", "9.99")]
    listed = client.get("/subscriptions", headers=headers).json()["subscriptions"]
    assert [(s["name"], s["next_payment"], s["remind_days"]) for s in listed] == [("Netflix", "2026-12-23", 2)]


# --- The app's Yes / No buttons (D077) ---


def test_an_answer_says_what_it_waits_for_until_it_is_answered(make_client, sign_in):
    model = ScriptedChatModel(
        calls(("t1", "propose_receipt", bolt())), says(ASK),
        calls(("t2", "confirm_receipt", bolt())), says("Done: I've added Bolt, 300,000 LBP, under Transport."),
    )  # fmt: skip
    client = make_client(model)
    headers = sign_in(client)
    first = ask(client, headers, "I took a Bolt yesterday for 300,000 LBP")
    assert first["awaiting_confirmation"] == "receipt"
    opened = client.get(f"/assistant/conversations/{first['conversation_id']}", headers=headers).json()
    assert opened["awaiting_confirmation"] == "receipt"  # the buttons come back when the chat is reopened

    second = ask(client, headers, "Yes", conversation_id=first["conversation_id"])
    assert second["awaiting_confirmation"] is None
    opened = client.get(f"/assistant/conversations/{first['conversation_id']}", headers=headers).json()
    assert opened["awaiting_confirmation"] is None


def test_an_answer_that_asks_nothing_waits_for_nothing(make_client, sign_in):
    client = make_client(ScriptedChatModel(says("Hi! Ask me about your spending.")))
    headers = sign_in(client)
    assert ask(client, headers, "hi")["awaiting_confirmation"] is None
