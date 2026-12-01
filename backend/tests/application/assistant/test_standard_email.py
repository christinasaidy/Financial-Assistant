"""Emailing a month's summary from a Standard chat (2026-12-01, C1: sent right away, only to the user's own sign-in
address), without a database or Resend: the tool, its refusals, and the check that an answer never says an email
was sent when it was not. The whole flow against PostgreSQL is in tests/integration/test_email_summary_flow.py."""

import json
from datetime import date
from decimal import Decimal

import pytest

from app.application.assistant.dtos import ToolCall, TurnRequest
from app.application.assistant.standard_tools import (
    SPECS,
    StandardTools,
    ToolContext,
    ToolOutcome,
)
from app.application.assistant.standard_workflow import StandardWorkflow
from app.application.email.email_service import SentSummary
from app.domain.assistant import answer as answers
from app.domain.email.errors import (
    EmailLimitReached,
    EmailNotSent,
    FutureMonth,
    NothingToSend,
)
from tests.application.assistant.test_standard_tools import Untouchable
from tests.fakes import ScriptedChatModel, calls, says

TODAY = date(2026, 12, 1)


class FakeEmails:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.sent: list[tuple[int, int, int, date]] = []

    def send_month_summary(self, user_id: int, year: int, month: int, today: date) -> SentSummary:
        if self.error:
            raise self.error
        self.sent.append((user_id, year, month, today))
        return SentSummary(date(year, month, 1), Decimal("428.13"), 23)


def run(emails, args=None):
    nothing = Untouchable()
    tools = StandardTools(nothing, nothing, nothing, nothing, nothing, nothing, nothing, emails=emails)
    context = ToolContext(TODAY, "email me my november summary")
    outcome = tools.run(7, ToolCall("toolu_1", "email_summary", args or {"year": 2026, "month": 11}), context)
    return outcome, json.loads(outcome.content)


def test_it_sends_the_month_as_the_signed_in_user_and_says_where_without_the_address():
    emails = FakeEmails()
    outcome, body = run(emails)
    assert emails.sent == [(7, 2026, 11, TODAY)]  # the user comes from the request, never from the model
    assert not outcome.is_error and outcome.email_sent
    assert body["sent"] is True and body["month"] == "2026-11"
    assert body["total_in_usd"] == "428.13" and body["receipt_count"] == 23
    assert body["sent_to"] == "the email address the user signed in with"
    assert outcome.record["email"] == "sent"


def test_the_tool_takes_no_address_or_any_other_field():
    spec = next(spec for spec in SPECS if spec.name == "email_summary")
    assert set(spec.input_schema["properties"]) == {"year", "month"}
    outcome, _ = run(FakeEmails(), {"year": 2026, "month": 11, "to": "someone@else.com"})
    assert outcome.is_error and not outcome.email_sent


@pytest.mark.parametrize(
    "error",
    [EmailLimitReached(5), NothingToSend("November"), FutureMonth(), EmailNotSent("Resend answered 500")],
)
def test_a_refusal_comes_back_as_an_error_the_model_can_explain(error):
    outcome, body = run(FakeEmails(error))
    assert outcome.is_error and not outcome.email_sent
    assert body["error"] == str(error)
    assert "Resend answered" not in body["error"]  # the provider's detail stays in the log


def test_without_email_set_up_it_says_so():
    outcome, body = run(None)
    assert outcome.is_error and body == {"error": "Email is not set up on this server, so nothing can be emailed"}


def test_an_impossible_month_is_refused_before_anything_is_sent():
    emails = FakeEmails()
    outcome, _ = run(emails, {"year": 2026, "month": 13})
    assert outcome.is_error and emails.sent == []


# --- the workflow around the tool ---


class StubTools:
    specs = SPECS

    def __init__(self, outcome: ToolOutcome) -> None:
        self.outcome = outcome

    def run(self, user_id, call, context):
        return self.outcome


def _workflow(model, outcome: ToolOutcome) -> StandardWorkflow:
    ticks = iter(range(10_000))
    return StandardWorkflow(model, StubTools(outcome), lambda: TODAY, clock=lambda: next(ticks) * 0.001)


def _request(question="email me my november summary") -> TurnRequest:
    return TurnRequest(11, 5, 3, question, (), 0)


def test_saying_it_was_emailed_when_the_tool_failed_is_not_shown():
    failed = ToolOutcome(json.dumps({"error": "The email could not be sent right now; try again later"}), True)
    model = ScriptedChatModel(calls(("t1", "email_summary", {"year": 2026, "month": 11})),
                              says("Done: I've emailed you your November summary."),
                              says("Done: I've emailed you your November summary."))  # fmt: skip
    answer = _workflow(model, failed).answer(_request())
    assert answer.content == answers.FAILURE
    assert "email_summary did not succeed" in answer.execution["problem"]


def test_a_sent_summary_may_be_called_sent_with_its_total():
    payload = {"sent": True, "month": "2026-11", "total_in_usd": "428.13", "receipt_count": 23}
    sent = ToolOutcome(json.dumps(payload), False, (payload,), (), None, {"email": "sent"}, email_sent=True)
    reply = "Done: your November summary is on its way to the address you signed in with. $428.13 over 23 receipts."
    model = ScriptedChatModel(calls(("t1", "email_summary", {"year": 2026, "month": 11})), says(reply))
    assert _workflow(model, sent).answer(_request()).content == reply
