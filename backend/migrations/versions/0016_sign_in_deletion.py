"""Remember which deleted accounts still have a Microsoft sign-in to delete.

Deleting an account (DELETE /auth/me) also deletes the person's account in Entra through Microsoft Graph, after the
rows are gone. If that call fails, `sign_in_pending` stays true and the deletion is tried again with the next account
deletion (docs/auth-migration-notes.md, "Deleting the Entra account through Microsoft Graph").

Rows from before this migration stay false: those people were told their Microsoft sign-in is kept.

Revision ID: 0016
Revises: 0015
"""

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE deleted_accounts ADD COLUMN sign_in_pending boolean NOT NULL DEFAULT false")


def downgrade() -> None:
    op.execute("ALTER TABLE deleted_accounts DROP COLUMN sign_in_pending")
