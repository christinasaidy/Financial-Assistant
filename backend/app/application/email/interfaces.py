from datetime import date
from typing import Protocol


class EmailSender(Protocol):
    def send(self, to: str, subject: str, html: str, text: str) -> str:
        """Send one email and return the provider's id for it. Raises EmailNotSent when it was not accepted."""


class SentEmailRepository(Protocol):
    """The summary emails the signed-in user was sent (row-level security), for the daily limit."""

    def count_today(self, time_zone: str) -> int:
        """How many were sent since the start of today in the zone."""

    def add(self, kind: str, month: date, provider_id: str) -> None: ...
