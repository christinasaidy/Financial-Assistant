"""Memories the Standard assistant notices by itself (D082, 2026-12-05).

Until now a memory was saved only when the user asked for it. From D082, Haiku reads each Standard question and saves
what is worth remembering about the user (an age, a goal, how they like their answers). `origin` says which:
- `asked`: the user asked for it (the memory tools in chat, or the memory endpoints); every existing row;
- `noticed`: Haiku noticed it in a message.
So the noticed ones can be shown as such, counted, or removed together without touching what the user asked for.

Revision ID: 0022
Revises: 0021
"""

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE assistant_memories ADD COLUMN origin TEXT NOT NULL DEFAULT 'asked' "
        "CONSTRAINT assistant_memories_origin_valid CHECK (origin IN ('asked', 'noticed'))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE assistant_memories DROP COLUMN origin")
