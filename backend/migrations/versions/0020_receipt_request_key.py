"""A one-time key on a receipt added by hand, so a Save sent twice saves it once (2026-12-01).

On a bad connection the first Save can reach the server while its answer is lost; the app then says it failed and
the user saves again. The app now sends a key it made for that receipt, and the server keeps it: a second Save with
the same key returns the receipt already saved instead of adding another. Unique per user; NULL for receipts that
were scanned or saved before this migration.

Revision ID: 0020
Revises: 0019
"""

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE receipts ADD COLUMN request_key VARCHAR(64)")
    op.execute(
        "CREATE UNIQUE INDEX receipts_user_request_key ON receipts (user_id, request_key) WHERE request_key IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS receipts_user_request_key")
    op.execute("ALTER TABLE receipts DROP COLUMN IF EXISTS request_key")
