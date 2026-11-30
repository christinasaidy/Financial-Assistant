"""Accounts are identified by Microsoft Entra (docs/auth-migration-plan.md, Phase 2).

- `entra_oid` (unique) links a row to a person in our Entra tenant. The integer id stays the key everything else
  uses. Rows made before this have none and can no longer sign in (decided: no account migration).
- `surname`, with the same rules as `first_name`.
- `email` and `password_hash` may be NULL: Entra holds the password, and a token may carry no email.
- Emails are no longer unique: the person is identified by `entra_oid`, and an email account and a Google account
  may share an address.

`password_hash` is dropped later (Phase 4). Nothing is removed here but two constraints and one index.

Downgrading fails, deliberately, if Entra accounts exist: they have no password hash, and deleting them to make the
old schema fit is not a migration's decision.

Revision ID: 0015
Revises: 0014
"""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN entra_oid uuid CONSTRAINT users_entra_oid_key UNIQUE")
    op.execute("ALTER TABLE users ADD COLUMN surname text")
    op.execute("ALTER TABLE users ADD CONSTRAINT users_surname_not_blank CHECK (btrim(surname) <> '')")
    op.execute("ALTER TABLE users ADD CONSTRAINT users_surname_length CHECK (char_length(surname) <= 50)")
    op.execute("ALTER TABLE users ALTER COLUMN email DROP NOT NULL")
    op.execute("ALTER TABLE users ALTER COLUMN password_hash DROP NOT NULL")
    op.execute("DROP INDEX users_email_key")


def downgrade() -> None:
    op.execute("CREATE UNIQUE INDEX users_email_key ON users (lower(email))")
    op.execute("ALTER TABLE users ALTER COLUMN password_hash SET NOT NULL")
    op.execute("ALTER TABLE users ALTER COLUMN email SET NOT NULL")
    op.execute("ALTER TABLE users DROP COLUMN surname")
    op.execute("ALTER TABLE users DROP COLUMN entra_oid")
