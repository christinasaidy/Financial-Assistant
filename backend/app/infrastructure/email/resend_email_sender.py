"""Sends email through Resend's API (https://resend.com/docs/api-reference/emails/send-email).

Without a domain verified on Resend, the sender is Resend's own test address and Resend accepts only the account
owner's address as a recipient: enough while Fatourati's only user is its owner. The key is sent only to Resend and is
never logged; a refusal is logged with Resend's status and error name only.
"""

import uuid

import httpx

from app.domain.email.errors import EmailNotSent

API = "https://api.resend.com/emails"
TIMEOUT_SECONDS = 15.0


class ResendEmailSender:
    def __init__(self, api_key: str, sender: str, http: httpx.Client | None = None) -> None:
        if not api_key:
            raise ValueError("A Resend API key is required")
        self._key = api_key
        self._sender = sender
        self._http = http or httpx.Client(timeout=TIMEOUT_SECONDS)

    def send(self, to: str, subject: str, html: str, text: str) -> str:
        body = {"from": self._sender, "to": [to], "subject": subject, "html": html, "text": text}
        headers = {"Authorization": f"Bearer {self._key}", "Idempotency-Key": str(uuid.uuid4())}
        try:
            response = self._http.post(API, json=body, headers=headers)
        except httpx.HTTPError as exc:
            raise EmailNotSent(f"Resend could not be reached ({type(exc).__name__})") from None
        if response.status_code >= 300:
            raise EmailNotSent(f"Resend answered {response.status_code} {_error_name(response)}")
        try:
            return str(response.json()["id"])
        except (ValueError, KeyError, TypeError):
            raise EmailNotSent("Resend accepted the email but sent back no id") from None

    def close(self) -> None:
        self._http.close()


def _error_name(response: httpx.Response) -> str:
    """Resend's error name and message (never the request), e.g. validation_error: You can only send testing
    emails to your own email address."""
    try:
        payload = response.json()
    except ValueError:
        return ""
    if not isinstance(payload, dict):
        return ""
    return f"{payload.get('name', '')}: {str(payload.get('message', ''))[:200]}"
