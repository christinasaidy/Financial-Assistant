"""Two more notification kinds: `price_rise` and `unusual_receipt` (D093, 2026-12-14).

- `price_rise`: an item at a shop costs at least 10% more per unit than the last time it was bought there.
- `unusual_receipt`: a receipt's total is at least 3 times the usual total at that shop.

Only the allowed list of kinds changes (`notifications_kind_valid`); no table or column does.

Revision ID: 0025
Revises: 0024
"""

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

# The kinds allowed since 0019 (0003 added the first five, 0019 the subscription ones).
KINDS = (
    "'budget_near', 'budget_limit_reached', 'pace_warning', 'receipt_ready', 'receipt_failed', 'summary', 'reminder', "
    "'subscription_due', 'subscription_renewal'"
)


def upgrade() -> None:
    op.execute("ALTER TABLE notifications DROP CONSTRAINT notifications_kind_valid")
    op.execute(
        "ALTER TABLE notifications ADD CONSTRAINT notifications_kind_valid "
        f"CHECK (kind IN ({KINDS}, 'price_rise', 'unusual_receipt'))"
    )


def downgrade() -> None:
    """Removes the two kinds' notifications, so the narrower constraint can be added back."""
    op.execute("DELETE FROM notifications WHERE kind IN ('price_rise', 'unusual_receipt')")
    op.execute("ALTER TABLE notifications DROP CONSTRAINT notifications_kind_valid")
    op.execute(f"ALTER TABLE notifications ADD CONSTRAINT notifications_kind_valid CHECK (kind IN ({KINDS}))")
