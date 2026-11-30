"""The printed text of a line in Latin letters, when it is printed in Arabic (2026-11-30).

A user types "argeele"; the receipt prints "تفاحتين ارغيلة". The search comparison (2026-11-30) found that
matching what the user typed, by spelling, against a Latin-letter form of the Arabic printed text ("tfe7tein
argile") found 9 of 11 real questions that nothing else found. The receipt reader writes it in the call it already
makes; it is empty for a line printed in Latin letters (the printed text is its own Latin form) and on lines saved
before this.

Only the backend's own lookups read it (the assistant's find_names and the Receipts search), so the assistant's
views are unchanged.

Revision ID: 0014
Revises: 0013
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE receipt_items ADD COLUMN printed_latin text")
    op.execute(
        "ALTER TABLE receipt_items ADD CONSTRAINT receipt_items_printed_latin_not_blank "
        "CHECK (btrim(printed_latin) <> '')"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE receipt_items DROP COLUMN printed_latin")
