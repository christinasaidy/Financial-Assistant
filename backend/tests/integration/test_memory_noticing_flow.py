"""Memories noticed in Standard questions (D082) against the real database: what the noticer finds is saved by the
memory rules and shown under the answer, its cost is added to the question's, a failing noticer never costs the
answer, Beta is never read, and Settings can forget everything.

Only the models are scripted (Sonnet and Haiku), so these prove the plumbing and the rules, never what Haiku would
notice: that is the dry run over real conversations.
"""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.api.app import create_app
from app.application.assistant.dtos import NoticedMemories
from app.domain.assistant.errors import ModelFailed
from app.domain.assistant.usage import CallTokens
from app.infrastructure.config import Settings
from app.infrastructure.database.connection import user_scoped_connection
from app.infrastructure.storage.local_file_storage import LocalFileStorage
from app.main import build_container
from tests.fakes import FakeAssistantModel, FakeReceiptExtractor, ScriptedChatModel, says
from tests.integration.accounts import sign_up
from tests.integration.conftest import forget_usage_by_email

TODAY = date(2026, 12, 5)
HAIKU_TOKENS = CallTokens(900, 60, 0, None, None, 0)


class FakeNoticer:
    """Stands in for Haiku: returns the scripted findings in order (an exception is raised) and keeps each call."""

    model = "fake-haiku"

    def __init__(self, *script) -> None:
        self.script = list(script)
        self.calls: list[tuple[str, str | None, list[str]]] = []

    def notice(self, message, previous_answer, memories) -> NoticedMemories:
        self.calls.append((message, previous_answer, [memory.text for memory in memories]))
        step = self.script.pop(0) if self.script else NoticedMemories()
        if isinstance(step, Exception):
            raise step
        return step


def found(*new: str, corrections=(), tokens=HAIKU_TOKENS) -> NoticedMemories:
    return NoticedMemories(tuple(new), tuple(corrections), "fake-haiku", tokens)


@pytest.fixture
def settings(engine):
    settings = Settings()
    if not settings.readonly_database_url:
        pytest.skip("READONLY_DATABASE_URL is not set (the ai_readonly role's connection)")
    return settings


@pytest.fixture
def make_client(settings, tmp_path):
    def _make(noticer, *answers):
        model = ScriptedChatModel(*(answers or [says("Done.")]))
        container = build_container(settings, extractor=FakeReceiptExtractor(), storage=LocalFileStorage(tmp_path),
                                    today=lambda: TODAY, assistant_model=FakeAssistantModel(sql=["REPLY: Hi!"]), standard_model=model,
                                    memory_noticer=noticer)  # fmt: skip
        return TestClient(create_app(container))

    return _make


@pytest.fixture
def sign_in(engine):
    emails: list[str] = []

    def _sign_in(client) -> tuple[dict[str, str], int]:
        email = f"{uuid.uuid4()}@test.local"
        emails.append(email)
        result = sign_up(client, email)
        return {"Authorization": f"Bearer {result['access_token']}"}, result["user"]["id"]

    yield _sign_in
    for email in emails:
        forget_usage_by_email(engine, email)
    with engine.begin() as conn:
        for email in emails:
            conn.execute(text("DELETE FROM users WHERE email = :e"), {"e": email})


def ask(client, headers, question, mode="standard", **body):
    response = client.post("/assistant/ask", json={"question": question, "assistant_mode": mode} | body,
                           headers=headers)  # fmt: skip
    assert response.status_code == 200, response.text
    return response.json()


def memories(client, headers):
    return client.get("/assistant/memories", headers=headers).json()


def test_what_is_noticed_is_saved_and_shown_under_the_answer(make_client, sign_in):
    client = make_client(FakeNoticer(found("Saving for a car", "Is 25 and a university student")),
                         says("Good luck with the car."))
    headers, _ = sign_in(client)
    answer = ask(client, headers, "I'm 25, at uni, saving for a car. adey sarafet 3al akel?")
    assert answer["content"] == "Good luck with the car."
    assert answer["noted"] == ["Saving for a car", "Is 25 and a university student"]
    saved = memories(client, headers)
    assert [(m["text"], m["origin"], m["kind"]) for m in saved] == [
        ("Saving for a car", "noticed", "preference"), ("Is 25 and a university student", "noticed", "preference")]
    assert {m["from_conversation_id"] for m in saved} == {answer["conversation_id"]}
    # The Noted line is kept with the answer.
    opened = client.get(f"/assistant/conversations/{answer['conversation_id']}", headers=headers).json()
    assert [m["noted"] for m in opened["messages"]] == [[], ["Saving for a car", "Is 25 and a university student"]]


def test_the_noticer_reads_the_question_the_previous_answer_and_the_saved_notes(make_client, sign_in):
    noticer = FakeNoticer(found("Saving for a car"), found())
    client = make_client(noticer, says("Answer one."), says("Answer two."))
    headers, _ = sign_in(client)
    first = ask(client, headers, "saving for a car")
    second = ask(client, headers, "and last month?", conversation_id=first["conversation_id"])
    assert noticer.calls == [("saving for a car", None, []),
                             ("and last month?", "Answer one.", ["Saving for a car"])]  # fmt: skip
    assert second["noted"] == []


def test_a_correction_replaces_the_note_and_keeps_its_origin(make_client, sign_in):
    client = make_client(None)
    headers, _ = sign_in(client)
    asked = client.post("/assistant/memories", json={"kind": "preference", "text": "Is 25"}, headers=headers).json()
    client = make_client(FakeNoticer(found(corrections=[(asked["id"], "Is 26")])))
    answer = ask(client, headers, "sar 3omre 26 mbere7")
    assert answer["noted"] == ["Is 26"]
    assert [(m["id"], m["text"], m["origin"]) for m in memories(client, headers)] == [(asked["id"], "Is 26", "asked")]


def test_what_breaks_a_rule_is_left_out_quietly(make_client, sign_in):
    client = make_client(None)
    headers, _ = sign_in(client)
    kept = client.post("/assistant/memories", json={"kind": "preference", "text": "Keep your answers short"},
                       headers=headers).json()  # fmt: skip
    noticer = FakeNoticer(found("Spent $250 at Spinneys", "keep your answers SHORT", "Has a cat", "Fourth note",
                                corrections=[(kept["id"] + 10_000, "Nobody's memory"), (kept["id"], "x" * 301)]))
    client = make_client(noticer)
    answer = ask(client, headers, "hi")
    assert answer["noted"] == ["Has a cat"]  # an amount, a copy, a fourth note and the bad corrections are left out
    assert [m["text"] for m in memories(client, headers)] == ["Keep your answers short", "Has a cat"]


def test_nothing_new_is_noticed_past_fifty_memories(make_client, engine, sign_in):
    client = make_client(FakeNoticer(found("Has a cat")))
    headers, user_id = sign_in(client)
    with user_scoped_connection(engine, user_id) as conn:
        for n in range(50):
            conn.execute(text("INSERT INTO assistant_memories (user_id, kind, text) VALUES (app_user_id(), "
                              "'preference', :t)"), {"t": f"Note {n}"})  # fmt: skip
    assert ask(client, headers, "I have a cat")["noted"] == []
    assert len(memories(client, headers)) == 50


@pytest.mark.parametrize("failure", [ModelFailed("The memory model returned an error (HTTP 500)"), RuntimeError("bug")])
def test_a_failing_noticer_never_costs_the_answer(make_client, sign_in, engine, failure):
    client = make_client(FakeNoticer(failure), says("I could not find zwz."))
    headers, user_id = sign_in(client)
    answer = ask(client, headers, "I'm saving for a car, how much at zwz?")
    assert (answer["content"], answer["noted"]) == ("I could not find zwz.", [])
    assert memories(client, headers) == []
    with user_scoped_connection(engine, user_id) as conn:
        execution = conn.execute(text("SELECT execution FROM assistant_turns")).scalar_one()
    assert execution["memory_noticing"]["outcome"] == f"failed: {type(failure).__name__}"


def test_its_cost_is_added_to_the_question(make_client, sign_in, engine):
    client = make_client(FakeNoticer(found("Saving for a car")))
    headers, user_id = sign_in(client)
    ask(client, headers, "saving for a car")
    with user_scoped_connection(engine, user_id) as conn:
        usage = conn.execute(text("SELECT * FROM assistant_usage")).one()
        execution = conn.execute(text("SELECT execution FROM assistant_turns")).scalar_one()
    # Sonnet's (10 x $2 + 5 x $10) and Haiku's (900 x $0.10 + 60 x $0.50), per million tokens.
    assert (usage.model_calls, usage.dollars) == (2, Decimal("0.000070") + Decimal("0.000120"))
    assert execution["memory_noticing"] == {
        "model": "fake-haiku", "found": 1, "input_tokens": 900, "output_tokens": 60, "dollars": "0.000120",
        "pricing_version": "anthropic-claude-haiku-5-5-2026-12-05", "outcome": "saved", "saved": 1}  # fmt: skip


def test_beta_questions_are_never_read(make_client, sign_in):
    noticer = FakeNoticer(found("Saving for a car"))
    client = make_client(noticer)
    headers, _ = sign_in(client)
    assert ask(client, headers, "saving for a car", mode="beta")["noted"] == []
    assert noticer.calls == []
    assert memories(client, headers) == []


def test_forget_everything_deletes_every_memory(make_client, sign_in):
    client = make_client(FakeNoticer(found("Saving for a car")))
    headers, _ = sign_in(client)
    client.post("/assistant/memories", json={"kind": "preference", "text": "Keep your answers short"}, headers=headers)
    ask(client, headers, "saving for a car")
    assert len(memories(client, headers)) == 2
    assert client.delete("/assistant/memories", headers=headers).status_code == 204
    assert memories(client, headers) == []


def test_the_database_refuses_an_unknown_origin(make_client, sign_in, engine):
    client = make_client(None)
    _, user_id = sign_in(client)
    with pytest.raises(DBAPIError), user_scoped_connection(engine, user_id) as conn:
        conn.execute(text("INSERT INTO assistant_memories (user_id, kind, text, origin) VALUES (app_user_id(), "
                          "'preference', 'Has a cat', 'guessed')"))  # fmt: skip
