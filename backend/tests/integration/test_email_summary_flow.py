"""Emailing a month's summary from the Standard assistant (2026-12-01), end to end against the real database: it goes
to the address the user signed in with, says what the app says, is counted per user and capped per day. Only the
model and the email sender are fakes; nothing is sent and no paid call is made."""

import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.app import create_app
from app.infrastructure.config import Settings
from app.infrastructure.database.connection import user_scoped_connection
from app.infrastructure.storage.local_file_storage import LocalFileStorage
from app.main import build_container
from tests.fakes import (
    FakeAssistantModel,
    FakeEmailSender,
    FakeReceiptExtractor,
    ScriptedChatModel,
    calls,
    says,
)
from tests.integration.accounts import sign_up
from tests.integration.conftest import forget_usage_by_email
from tests.integration.test_receipts_flow import add_receipt

TODAY = date(2026, 12, 1)
NOVEMBER = {"year": 2026, "month": 11}


@pytest.fixture
def make_client(engine, tmp_path):
    settings = Settings()
    if not settings.readonly_database_url:
        pytest.skip("READONLY_DATABASE_URL is needed")

    def _make(model, sender, daily_limit=5):
        container = build_container(settings.model_copy(update={"email_daily_limit_per_user": daily_limit}),
                                    extractor=FakeReceiptExtractor(), storage=LocalFileStorage(tmp_path),
                                    today=lambda: TODAY, assistant_model=FakeAssistantModel(), standard_model=model,
                                    email_sender=sender)  # fmt: skip
        return TestClient(create_app(container))

    return _make


@pytest.fixture
def sign_in(engine):
    emails: list[str] = []

    def _sign_in(client, first_name="Sam") -> tuple[str, dict[str, str]]:
        email = f"{uuid.uuid4()}@test.local"
        emails.append(email)
        return email, {"Authorization": f"Bearer {sign_up(client, email, first_name, 'female')['access_token']}"}

    yield _sign_in
    for email in emails:
        forget_usage_by_email(engine, email)
    with engine.begin() as conn:
        for email in emails:
            conn.execute(text("DELETE FROM users WHERE email = :e"), {"e": email})


def ask(client, headers, question="email me a summary of november"):
    response = client.post("/assistant/ask", json={"question": question, "assistant_mode": "standard"}, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def line(name, amount):
    return {"description": name.upper(), "normalized_name": name, "line_total": amount}


def last_result(model):
    return next(part for message in reversed(model.requests[-1].messages) for part in reversed(message.parts)
                if hasattr(part, "is_error"))  # fmt: skip


def sent_rows(engine, email) -> int:
    """The user's sent emails, read as that user (row-level security shows no one else's)."""
    with engine.begin() as conn:
        user_id = conn.execute(text("SELECT id FROM users WHERE email = :e"), {"e": email}).scalar_one()
    with user_scoped_connection(engine, user_id) as conn:
        return conn.execute(text("SELECT count(*) FROM sent_emails")).scalar_one()


def test_the_summary_goes_to_the_user_s_own_address_with_the_app_s_figures(make_client, sign_in, engine):
    sender = FakeEmailSender()
    reply = "Done: your November summary is on its way to the address you signed in with. $45.10 over 2 receipts."
    model = ScriptedChatModel(calls(("t1", "email_summary", NOVEMBER)), says(reply))
    client = make_client(model, sender)
    email, headers = sign_in(client, "Christina")
    add_receipt(client, headers, "Spinneys Achrafieh", "2026-11-18", "38.40", [line("labneh", "38.40")])
    add_receipt(client, headers, "Bolt", "2026-11-22", "600000", [line("ride", "600000")], currency="LBP", rate="89500")
    add_receipt(client, headers, "Barbar", "2026-10-02", "9.00", [line("falafel", "9.00")])  # October: not in it

    assert ask(client, headers)["content"] == reply
    assert len(sender.sent) == 1
    message = sender.sent[0]
    assert message["to"] == email  # the address from their sign-in, never one the model wrote
    assert message["subject"] == "Your November on Fatourati: $45.10"
    assert "Billed to Christina" in message["html"] and "2 receipts" in message["html"]
    assert "$38.40 + 600,000 LBP" in message["html"]
    assert "Spinneys Achrafieh" in message["html"] and "Barbar" not in message["html"]
    assert "+$36.10 vs October" in message["html"]
    assert sent_rows(engine, email) == 1
    assert email not in json_text(last_result(model))  # the model never sees the address


def json_text(part) -> str:
    return part.content if isinstance(part.content, str) else str(part.content)


def test_the_daily_limit_is_per_user(make_client, sign_in, engine):
    sender = FakeEmailSender()
    model = ScriptedChatModel(calls(("t1", "email_summary", NOVEMBER)), says("Sent."),
                              calls(("t2", "email_summary", NOVEMBER)), says("You've had today's summary already."),
                              calls(("t3", "email_summary", NOVEMBER)), says("Sent."))  # fmt: skip
    client = make_client(model, sender, daily_limit=1)
    first, alice = sign_in(client)
    second, bob = sign_in(client)
    for headers in (alice, bob):
        add_receipt(client, headers, "Spinneys", "2026-11-18", "10.00", [line("labneh", "10.00")])

    ask(client, alice)
    ask(client, alice, "send it again")
    assert last_result(model).is_error and "already had 1 summary emails today" in json_text(last_result(model))
    ask(client, bob)  # another user's emails do not count against bob
    assert [message["to"] for message in sender.sent] == [first, second]
    assert (sent_rows(engine, first), sent_rows(engine, second)) == (1, 1)


def test_a_month_with_no_receipts_is_not_emailed(make_client, sign_in, engine):
    sender = FakeEmailSender()
    model = ScriptedChatModel(calls(("t1", "email_summary", NOVEMBER)), says("You have no receipts in November yet."))
    client = make_client(model, sender)
    email, headers = sign_in(client)
    ask(client, headers)
    assert last_result(model).is_error and "no confirmed receipts in November" in json_text(last_result(model))
    assert sender.sent == [] and sent_rows(engine, email) == 0
