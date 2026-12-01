from datetime import date

from sqlalchemy import Connection, text

# The start of today in a time zone, as a timestamptz (as the assistant's daily limit counts).
_TODAY = "(date_trunc('day', now() AT TIME ZONE :zone) AT TIME ZONE :zone)"


class SqlSentEmailRepository:
    """The summary emails the user was sent (row-level security: only their own)."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def count_today(self, time_zone: str) -> int:
        return self._conn.execute(
            text(f"SELECT count(*) FROM sent_emails WHERE sent_at >= {_TODAY}"), {"zone": time_zone}
        ).scalar_one()

    def add(self, kind: str, month: date, provider_id: str) -> None:
        self._conn.execute(
            text("INSERT INTO sent_emails (user_id, kind, month, provider_id) VALUES (app_user_id(), :kind, :month, :id)"),
            {"kind": kind, "month": month, "id": provider_id[:200]},
        )
