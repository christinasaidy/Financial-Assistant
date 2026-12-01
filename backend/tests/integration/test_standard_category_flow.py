"""Creating a category from a Standard chat against the real database (2026-12-01, D068): confirmed first, like
budgets. propose_category creates nothing; confirm_category creates only the exact name the previous answer in the
same conversation asked the user to confirm, once; the new category is the user's own.

Only the model is scripted, so these prove the rules, never what Sonnet would answer.
"""

import uuid
from datetime import date
from decimal import Decimal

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
ASK = "Transport is already a category. Should I use it, or create a new category called Transportation?"
ASK_BUDGET = "Should I set your Transportation budget to $100 a month from November 2026?"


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
        return {"Authorization": f"Bearer {sign_up(client, email, "Sam", "female")['access_token']}"}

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


def names(client, headers) -> list[str]:
    return [c["name"] for c in client.get("/categories", headers=headers).json()]


def own(client, headers) -> list[str]:
    return [c["name"] for c in client.get("/categories", headers=headers).json() if not c["is_shared"]]


def budgets(client, headers, month="2026-11"):
    return [(b["category_name"], b["currency"], Decimal(b["limit_amount"]))
            for b in client.get("/budgets", params={"month": month}, headers=headers).json()]  # fmt: skip


def last_result(model):
    """The tool result the model was sent most recently."""
    return next(part for message in reversed(model.requests[-1].messages) for part in reversed(message.parts)
                if hasattr(part, "is_error"))  # fmt: skip


def budget(category="Transportation"):
    return {"category": category, "currency": "USD", "limit_amount": "100", "year": 2026, "month": 11}


def test_a_transportation_budget_goes_through_a_new_category_confirmed_first(make_client, sign_in):
    model = ScriptedChatModel(
        calls(("t1", "propose_category", {"name": "Transportation"})), says(ASK),
        calls(("t2", "confirm_category", {"name": "Transportation"})),
        calls(("t3", "propose_budget", budget())), says(ASK_BUDGET),
        calls(("t4", "confirm_budget", budget())), says("Done: Transportation is now $100 a month."),
    )  # fmt: skip
    client = make_client(model)
    headers = sign_in(client)

    first = ask(client, headers, "set a transportation budget for $100")
    assert first["content"] == ASK
    assert own(client, headers) == []  # proposing creates nothing

    second = ask(client, headers, "create a new one", conversation_id=first["conversation_id"])
    context = model.requests[2].messages[-1].parts[0].text
    assert "[New categories your previous answer asked the user to confirm]\n- new category 'Transportation'" in context
    assert second["content"] == ASK_BUDGET
    assert own(client, headers) == ["Transportation"]
    assert names(client, headers)[-1] == "Transportation"  # listed after the shared ones, like any private one
    assert budgets(client, headers) == []  # the budget still waits for its own yes

    third = ask(client, headers, "yes", conversation_id=first["conversation_id"])
    assert third["content"] == "Done: Transportation is now $100 a month."
    assert budgets(client, headers) == [("Transportation", "USD", Decimal(100))]


def test_a_category_is_never_created_in_the_answer_that_proposed_it(make_client, sign_in):
    model = ScriptedChatModel(calls(("t1", "propose_category", {"name": "Pets"}),
                                    ("t2", "confirm_category", {"name": "Pets"})), says("Should I create Pets?"))
    client = make_client(model)
    headers = sign_in(client)
    ask(client, headers, "make a category called Pets")
    assert own(client, headers) == []
    result = last_result(model)
    assert result.is_error and "did not ask the user to confirm a new category" in result.content


@pytest.mark.parametrize("other", ["pets", "Pet", "Pets and vets"])
def test_only_the_exact_name_the_user_was_asked_about_is_created(make_client, sign_in, other):
    model = ScriptedChatModel(
        calls(("t1", "propose_category", {"name": "Pets"})), says("Should I create a category called Pets?"),
        calls(("t2", "confirm_category", {"name": other})), says("Sorry, I could not create it."),
    )  # fmt: skip
    client = make_client(model)
    headers = sign_in(client)
    first = ask(client, headers, "make a category called Pets")
    ask(client, headers, "yes", conversation_id=first["conversation_id"])
    assert own(client, headers) == []
    result = last_result(model)
    assert result.is_error and "not the name the user was asked to confirm" in result.content


def test_a_proposal_is_only_answered_by_the_next_question_in_its_conversation(make_client, sign_in):
    model = ScriptedChatModel(
        calls(("t1", "propose_category", {"name": "Pets"})), says("Should I create a category called Pets?"),
        calls(("t2", "confirm_category", {"name": "Pets"})), says("Sorry, I could not create it."),  # new chat
        says("You're welcome!"),  # back in the first: the user talked about something else
        calls(("t3", "confirm_category", {"name": "Pets"})), says("Sorry, I could not create it."),
    )  # fmt: skip
    client = make_client(model)
    headers = sign_in(client)
    first = ask(client, headers, "make a category called Pets")
    ask(client, headers, "yes")  # a new conversation, straight after the proposal
    assert last_result(model).is_error
    ask(client, headers, "thanks", conversation_id=first["conversation_id"])
    ask(client, headers, "yes", conversation_id=first["conversation_id"])
    assert last_result(model).is_error
    assert own(client, headers) == []


def test_a_confirmed_category_cannot_be_created_twice(make_client, sign_in):
    model = ScriptedChatModel(
        calls(("t1", "propose_category", {"name": "Pets"})), says("Should I create a category called Pets?"),
        calls(("t2", "confirm_category", {"name": "Pets"}), ("t3", "confirm_category", {"name": "Pets"})),
        says("Done: the category Pets is created."),
        calls(("t4", "confirm_category", {"name": "Pets"})), says("Sorry, I could not create it."),
    )  # fmt: skip
    client = make_client(model)
    headers = sign_in(client)
    first = ask(client, headers, "make a category called Pets")
    ask(client, headers, "yes", conversation_id=first["conversation_id"])  # asks twice in one answer
    assert own(client, headers) == ["Pets"]
    ask(client, headers, "yes again", conversation_id=first["conversation_id"])
    result = last_result(model)
    assert result.is_error and "did not ask the user to confirm a new category" in result.content  # nothing waits
    assert own(client, headers) == ["Pets"]


def test_an_answer_that_failed_its_checks_leaves_nothing_to_confirm(make_client, sign_in):
    model = ScriptedChatModel(
        calls(("t1", "propose_category", {"name": "Pets"})), says("Should I create it?"), says("Should I create it?"),
        calls(("t2", "confirm_category", {"name": "Pets"})), says("Sorry, I could not create it."),
    )  # fmt: skip
    client = make_client(model)
    headers = sign_in(client)
    first = ask(client, headers, "make a category called Pets")
    assert first["kind"] == "error"  # never shown: the name was not in it
    ask(client, headers, "yes", conversation_id=first["conversation_id"])
    assert last_result(model).is_error
    assert own(client, headers) == []


@pytest.mark.parametrize(
    ("name", "problem"),
    [
        ("transport", "There is already a category called transport"),
        ("  ", "The category needs a name"),
        ("x" * 41, "at most 40 characters"),
    ],
)
def test_a_name_the_rules_refuse_cannot_be_proposed(make_client, sign_in, name, problem):
    model = ScriptedChatModel(calls(("t1", "propose_category", {"name": name})), says("I could not do that."))
    client = make_client(model)
    headers = sign_in(client)
    ask(client, headers, "make a category")
    result = last_result(model)
    assert result.is_error and problem in result.content
    assert own(client, headers) == []


def test_the_created_category_is_private_to_the_user_who_confirmed_it(make_client, sign_in):
    model = ScriptedChatModel(
        calls(("t1", "propose_category", {"name": "Pets"})), says("Should I create a category called Pets?"),
        calls(("t2", "confirm_category", {"name": "Pets"})), says("Done: the category Pets is created."),
        calls(("t3", "propose_category", {"name": "Pets"})), says("Should I create a category called Pets?"),
    )  # fmt: skip
    client = make_client(model)
    alice, bob = sign_in(client), sign_in(client)
    first = ask(client, alice, "make a category called Pets")
    ask(client, alice, "yes", conversation_id=first["conversation_id"])
    assert own(client, alice) == ["Pets"] and own(client, bob) == []
    ask(client, bob, "make a category called Pets")  # Bob may still propose his own
    assert not last_result(model).is_error and own(client, bob) == []
