"""Remember deleted accounts, so a token from before the deletion cannot bring the account back.

Deleting an account (DELETE /auth/me) removes its rows, but the person's access token stays valid for up to about an
hour, and the first request with a token for an unknown `oid` creates an account. `deleted_accounts` keeps the
`oid` and when it was deleted, and nothing else about the person; the backend refuses a token issued before that
time (docs/auth-migration-notes.md, "Refusing a deleted person's token").

- Like `users`, it is read before the user id is known, so it has no row-level security.
- `app_user` may read it, add a row and move `deleted_at` forward (a second deletion), but not delete rows.
- `ai_readonly` gets no access.

Revision ID: 0017
Revises: 0016
"""

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE deleted_accounts (
            entra_oid   uuid PRIMARY KEY,
            deleted_at  timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("REVOKE ALL ON deleted_accounts FROM PUBLIC")
    op.execute("REVOKE DELETE, TRUNCATE ON deleted_accounts FROM app_user")
    op.execute("GRANT SELECT, INSERT, UPDATE ON deleted_accounts TO app_user")


def downgrade() -> None:
    op.execute("DROP TABLE deleted_accounts")
