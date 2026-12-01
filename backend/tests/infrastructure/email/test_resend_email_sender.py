"""The Resend adapter, against a fake transport: what it sends, and how a refusal or an outage is reported."""

import json

import httpx
import pytest

from app.domain.email.errors import EmailNotSent
from app.infrastructure.email.resend_email_sender import API, ResendEmailSender


def sender(handler) -> ResendEmailSender:
    return ResendEmailSender("re_test_key", "Fatourati <onboarding@resend.dev>",
                             http=httpx.Client(transport=httpx.MockTransport(handler)))  # fmt: skip


def test_it_posts_one_email_to_one_address_and_returns_resend_s_id():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": "49a3999c-0ce1-4ea6-ab68-afcd6dc2e794"})

    assert sender(handler).send("sam@example.com", "Your November", "<p>hi</p>", "hi") == "49a3999c-0ce1-4ea6-ab68-afcd6dc2e794"
    request = seen[0]
    assert str(request.url) == API
    assert request.headers["Authorization"] == "Bearer re_test_key"
    assert request.headers["Idempotency-Key"]
    assert json.loads(request.content) == {"from": "Fatourati <onboarding@resend.dev>", "to": ["sam@example.com"],
                                           "subject": "Your November", "html": "<p>hi</p>", "text": "hi"}  # fmt: skip


def test_a_refusal_is_reported_with_resend_s_reason_but_never_the_key():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"name": "validation_error", "message": "You can only send testing emails to your own email address"})

    with pytest.raises(EmailNotSent) as raised:
        sender(handler).send("someone@else.com", "s", "h", "t")
    assert "403 validation_error: You can only send testing emails" in raised.value.detail
    assert "re_test_key" not in raised.value.detail
    assert str(raised.value) == "The email could not be sent right now; try again later"  # what the user is told


def test_an_outage_is_reported_as_not_sent():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    with pytest.raises(EmailNotSent, match="could not be sent"):
        sender(handler).send("sam@example.com", "s", "h", "t")


def test_an_answer_without_an_id_is_not_taken_as_sent():
    with pytest.raises(EmailNotSent):
        sender(lambda request: httpx.Response(200, json={})).send("sam@example.com", "s", "h", "t")
