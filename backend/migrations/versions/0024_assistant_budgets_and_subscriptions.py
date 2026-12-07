"""The user's budgets and subscriptions in the assistant's views (her calls of 2026-12-05).

Her friend's chat with fine-tune 6 asked "aya budget ma 3ad feye esruf fiha?" (which budget can I no longer spend
in) and "3a shu 7a edfa3 kel shaher?" (what will I pay each month): the assistant could read only receipts, so it
refused one and guessed the other. Two more read-only views, in the same schema and with the same rights as 0004's:

- `budgets`: one row per category with a budget, for every month from the first one set up to this month (or the
  latest month set, if later). A budget carries on into later months until a new one is set, as on the Budgets
  screen (domain/budgets/budget.py, budgets_for_month). `spent` is that category's spending in that month in the
  budget's currency, counted as the Budgets screen counts it: confirmed receipts, each at its own saved rate, tax,
  discounts and rounding left out (category_spending's own rows), rounded to cents. `remaining` is the limit minus it.
  `went_over_on`, `went_over_at` and `went_over_amount`: the day, shop and amount (in the budget's currency) of the
  receipt that took the month's spending past the limit, adding up receipts in date order (empty while it is not past
  it), so "aymta / bi aya daf3a tkhatayt el budget?" is a filter, not a running total the model has to write.
- `subscriptions`: the subscriptions the user entered (D065), with the next date each one is due.

"This month" is Beirut's (the app's ASSISTANT_TIME_ZONE default). Both tables under them have FORCE ROW LEVEL
SECURITY (0001, 0019), so like the other views they show only the rows of the user in `app.user_id`.

Revision ID: 0024
Revises: 0023 (feature/photos-in-azure's file_archive: that branch merges into main first)
"""

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

_THIS_MONTH = "date_trunc('month', now() AT TIME ZONE 'Asia/Beirut')::date"

BUDGETS = f"""
    WITH spans AS (
        SELECT category_id, MIN(month) AS first_month, GREATEST(MAX(month), {_THIS_MONTH}) AS last_month
        FROM public.budgets
        GROUP BY category_id
    ),
    months AS (
        SELECT s.category_id, m::date AS month
        FROM spans s, generate_series(s.first_month, s.last_month, INTERVAL '1 month') AS m
    ),
    applying AS (
        SELECT DISTINCT ON (m.category_id, m.month) m.month, m.category_id, b.currency, b.limit_amount
        FROM months m
        JOIN public.budgets b ON b.category_id = m.category_id AND b.month <= m.month
        ORDER BY m.category_id, m.month, b.month DESC
    ),
    per_receipt AS (
        SELECT category, date_trunc('month', receipt_date)::date AS month, receipt_date, receipt_id, vendor,
               SUM(amount_usd) AS usd, SUM(amount_lbp) AS lbp
        FROM assistant.category_spending
        GROUP BY category, date_trunc('month', receipt_date), receipt_date, receipt_id, vendor
    ),
    running AS (
        SELECT a.month, a.category_id, c.name AS category, a.currency, a.limit_amount, p.receipt_date, p.receipt_id,
               p.vendor, CASE WHEN a.currency = 'USD' THEN p.usd ELSE p.lbp END AS amount,
               SUM(CASE WHEN a.currency = 'USD' THEN p.usd ELSE p.lbp END)
                   OVER (PARTITION BY a.category_id, a.month ORDER BY p.receipt_date, p.receipt_id) AS so_far,
               SUM(CASE WHEN a.currency = 'USD' THEN p.usd ELSE p.lbp END)
                   OVER (PARTITION BY a.category_id, a.month) AS total
        FROM applying a
        JOIN public.categories c ON c.id = a.category_id
        LEFT JOIN per_receipt p ON p.category = c.name AND p.month = a.month
    ),
    over AS (
        SELECT DISTINCT ON (category_id, month) category_id, month, receipt_date, vendor, amount
        FROM running
        WHERE ROUND(so_far, 2) > limit_amount
        ORDER BY category_id, month, receipt_date, receipt_id
    )
    SELECT r.month, r.category, r.currency, r.limit_amount AS monthly_limit,
           ROUND(COALESCE(r.total, 0), 2) AS spent,
           r.limit_amount - ROUND(COALESCE(r.total, 0), 2) AS remaining,
           o.receipt_date AS went_over_on, o.vendor AS went_over_at, ROUND(o.amount, 2) AS went_over_amount
    FROM (SELECT DISTINCT ON (category_id, month) category_id, month, category, currency, limit_amount, total
          FROM running ORDER BY category_id, month) r
    LEFT JOIN over o ON o.category_id = r.category_id AND o.month = r.month
"""

SUBSCRIPTIONS = """
    SELECT s.name, COALESCE(c.name, 'Uncategorized') AS category, s.amount, s.currency, s.repeats, s.next_payment
    FROM public.subscriptions s
    LEFT JOIN public.categories c ON c.id = s.category_id
"""


def upgrade() -> None:
    op.execute("CREATE VIEW assistant.budgets AS " + BUDGETS)
    op.execute("CREATE VIEW assistant.subscriptions AS " + SUBSCRIPTIONS)
    op.execute("GRANT SELECT ON assistant.budgets, assistant.subscriptions TO ai_readonly")


def downgrade() -> None:
    op.execute("DROP VIEW assistant.subscriptions")
    op.execute("DROP VIEW assistant.budgets")
