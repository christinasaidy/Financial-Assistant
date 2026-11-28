"""Drop `users.password_hash`: Entra holds the passwords (docs/auth-migration-plan.md, Phase 4).

The stored hashes are gone for good. Downgrading brings the column back without them: accounts from before Entra
get '!', which matches no password, so that 0013 can still be downgraded while no Entra account exists.

Rows from before Entra (`entra_oid IS NULL`) are not touched: deleting accounts is not a migration's decision.

Revision ID: 0014
Revises: 0013
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE users DROP COLUMN password_hash")


def downgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN password_hash text")
    op.execute("UPDATE users SET password_hash = '!' WHERE entra_oid IS NULL")
