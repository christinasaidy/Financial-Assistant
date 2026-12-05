"""Receipt files copied to the cloud archive (D083, 2026-12-05).

Receipt photos are still saved on the laptop first and read from there (saving them in the cloud first was measured
2.2 s slower per scan). After the reading, the backend copies each file to Azure Blob Storage (write-behind).
`file_archived_at` says when that copy was made: the phone loads an archived photo from Azure, and the backend reads
it from there when the laptop's copy is gone. NULL: not copied yet (or the archive is off); every existing row.

Revision ID: 0023
Revises: 0022
"""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE receipts ADD COLUMN file_archived_at TIMESTAMPTZ")


def downgrade() -> None:
    op.execute("ALTER TABLE receipts DROP COLUMN file_archived_at")
