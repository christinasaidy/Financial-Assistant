"""A kind and search words on each receipt line, also in the assistant's `purchases` view (2026-11-30).

Christina's decision: an item keeps a specific name ("diet pepsi", "argileh two apples", never "tobacco" for an
argileh), so the generic group it belongs to is kept separately, and so are the words a Lebanese user may type for
it in Latin letters:
- `kind`: the general group in one or two words ("soda", "tobacco"), for questions such as "how much on soda"
  and for comparing the same kind of product across shops. Empty when the reader gave none.
- `search_words`: a few lower-case words in Latin letters, in English, French and Arabizi ("argileh", "argile",
  "argeele", "shisha"), so an item printed in Arabic is found from what the user types. Empty when none.
Both are written by the receipt reader in the call it already makes; lines saved before this have neither.

`kind` and `search_words` are added as the LAST columns of `assistant.purchases` (CREATE OR REPLACE VIEW can only
append), so every existing column, the grant to ai_readonly and the `category_spending` view built on it stay as
they were. The Beta assistant's frozen prompt does not mention them, so its queries are unchanged.

Revision ID: 0013
Revises: 0012
"""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

MAX_SEARCH_WORDS = 10

# An amount in USD and in LBP, as in 0009.
_USD = "CASE WHEN r.currency = 'USD' THEN {amount} ELSE {amount} / r.exchange_rate_used END"
_LBP = "CASE WHEN r.currency = 'LBP' THEN {amount} ELSE {amount} * r.exchange_rate_used END"

# The purchases view as 0009 left it, with room for extra columns at the end.
_PURCHASES = f"""
    SELECT ri.receipt_id, r.receipt_date, v.name AS vendor,
           ri.description AS item, ri.normalized_name AS item_name,
           COALESCE(c.name, 'Uncategorized') AS category,
           ri.quantity, ri.unit_price, ri.line_total, ri.size_amount, ri.size_unit, r.currency,
           {_USD.format(amount="ri.line_total")} AS line_total_usd, ri.brand,
           {_LBP.format(amount="ri.line_total")} AS line_total_lbp{{extra}}
    FROM public.receipt_items ri
    JOIN public.receipts r ON r.id = ri.receipt_id
    LEFT JOIN public.vendors v ON v.id = r.vendor_id
    LEFT JOIN public.categories c ON c.id = COALESCE(ri.category_id, r.primary_category_id)
    WHERE r.status = 'confirmed'
"""

# The category_spending view as 0009 left it, unchanged; needed only to rebuild it on downgrade.
_CATEGORY_SPENDING = f"""
    SELECT receipt_id, receipt_date, vendor, category, currency,
           line_total AS amount, line_total_usd AS amount_usd, line_total_lbp AS amount_lbp
    FROM assistant.purchases
    UNION ALL
    SELECT r.id, r.receipt_date, v.name, COALESCE(c.name, 'Uncategorized'), r.currency,
           r.total, {_USD.format(amount="r.total")}, {_LBP.format(amount="r.total")}
    FROM public.receipts r
    LEFT JOIN public.vendors v ON v.id = r.vendor_id
    LEFT JOIN public.categories c ON c.id = r.primary_category_id
    WHERE r.status = 'confirmed'
      AND NOT EXISTS (SELECT 1 FROM public.receipt_items ri WHERE ri.receipt_id = r.id)
    UNION ALL
    SELECT r.id, r.receipt_date, v.name, 'Tax, discounts & rounding', r.currency,
           r.total - items.total, {_USD.format(amount="(r.total - items.total)")},
           {_LBP.format(amount="(r.total - items.total)")}
    FROM public.receipts r
    JOIN (SELECT receipt_id, SUM(line_total) AS total FROM public.receipt_items GROUP BY receipt_id) items
      ON items.receipt_id = r.id
    LEFT JOIN public.vendors v ON v.id = r.vendor_id
    WHERE r.status = 'confirmed' AND r.total <> items.total
"""


def upgrade() -> None:
    op.execute("ALTER TABLE receipt_items ADD COLUMN kind text, ADD COLUMN search_words text[]")
    op.execute("ALTER TABLE receipt_items ADD CONSTRAINT receipt_items_kind_not_blank CHECK (btrim(kind) <> '')")
    op.execute(
        "ALTER TABLE receipt_items ADD CONSTRAINT receipt_items_search_words_size "
        f"CHECK (cardinality(search_words) BETWEEN 1 AND {MAX_SEARCH_WORDS})"
    )
    op.execute("CREATE OR REPLACE VIEW assistant.purchases AS " + _PURCHASES.format(extra=", ri.kind, ri.search_words"))


def downgrade() -> None:
    # A view cannot lose a column in place, so both views are rebuilt as 0009 left them.
    op.execute("DROP VIEW assistant.category_spending")
    op.execute("DROP VIEW assistant.purchases")
    op.execute("CREATE VIEW assistant.purchases AS " + _PURCHASES.format(extra=""))
    op.execute("CREATE VIEW assistant.category_spending AS " + _CATEGORY_SPENDING)
    op.execute("GRANT SELECT ON assistant.purchases, assistant.category_spending TO ai_readonly")
    op.execute("ALTER TABLE receipt_items DROP COLUMN search_words, DROP COLUMN kind")
