"""The summary emails sent to each user (2026-12-01), for the daily limit on them.

A user asks the Standard assistant to email them a month's summary; it goes only to the address they signed in with.
One row per email the provider accepted: what kind, which month, the provider's id. Row-level security as on every
user table: a user sees and adds only their own. Removed with the account.

Revision ID: 0021
Revises: 0020
"""

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE sent_emails (
            id           BIGSERIAL PRIMARY KEY,
            user_id      BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
            kind         TEXT NOT NULL,
            month        DATE NOT NULL,
            provider_id  TEXT NOT NULL,
            sent_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT sent_emails_kind_valid CHECK (kind IN ('month_summary')),
            CONSTRAINT sent_emails_month_is_first_day CHECK (extract(day FROM month) = 1)
        )
        """
    )
    op.execute("CREATE INDEX sent_emails_user_sent_idx ON sent_emails (user_id, sent_at)")
    op.execute("ALTER TABLE sent_emails ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sent_emails FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY sent_emails_owner ON sent_emails
            USING (user_id = app_user_id())
            WITH CHECK (user_id = app_user_id())
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE sent_emails")
