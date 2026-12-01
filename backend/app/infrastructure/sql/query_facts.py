"""What a query filters on, read from its SQL for the meaning checks (domain/assistant/checks.py, 2026-11-25).

- the names it keeps: item_name, category or vendor compared with = or IN anywhere in the query (in FILTER and CASE
  too), and apart from them the names it leaves out (<>, NOT IN, NOT (...));
- its period: the first and last day its receipt_date conditions allow (CURRENT_DATE read as `today`), when every
  one of them is a plain bound joined by AND in the main WHERE; otherwise only that it is dated;
- its money: only USD values, only LBP values, both, or none, and a currency = '...' filter;
- whether it shows only the latest rows (ORDER BY receipt_date DESC with a LIMIT: "the last time");
- its shape: a list of purchase lines, a total, or other ("keep the list", C1 2026-11-25).
"""

from datetime import date

from sqlglot import exp

from app.domain.assistant.checks import Money, NameFilter, QueryFacts
from app.infrastructure.sql.query_rules import _date_bound, _parse

_NAME_COLUMNS = ("item_name", "vendor", "category")
_PLAIN_AMOUNTS = frozenset({"total", "line_total", "amount", "unit_price"})
_USD_AMOUNTS = frozenset({"total_usd", "line_total_usd", "amount_usd"})
_LBP_AMOUNTS = frozenset({"total_lbp", "line_total_lbp", "amount_lbp"})


def read_facts(sql: str, today: date) -> QueryFacts:
    tree = _parse(sql).transform(
        lambda node: exp.cast(exp.Literal.string(today.isoformat()), exp.DataType.Type.DATE)
        if isinstance(node, exp.CurrentDate)
        else node
    )
    dated, period = _period(tree)
    money, currency = _money(tree)
    return QueryFacts(names=tuple(_names(tree)), left_out=tuple(_names(tree, kept=False)), dated=dated,
                      period=period, money=money, currency=currency, latest=_latest(tree), shape=_shape(tree))


def _shape(tree: exp.Expression) -> str:
    """"list": it shows purchase lines (an item column, no sums or counts, no GROUP BY); "total": it adds up or counts
    with no item column (per currency, per shop, per month); "other" for anything else."""
    if not isinstance(tree, exp.Select):
        return "other"
    columns = {column.name for projection in tree.expressions for column in projection.find_all(exp.Column)}
    counted = any(projection.find(exp.AggFunc) for projection in tree.expressions)
    if columns & {"item_name", "item"}:
        return "list" if not counted and tree.args.get("group") is None else "other"
    return "total" if counted else "other"


def _latest(tree: exp.Expression) -> bool:
    if not isinstance(tree, exp.Select) or tree.args.get("limit") is None or tree.args.get("order") is None:
        return False
    return any(isinstance(key, exp.Ordered) and key.args.get("desc") and isinstance(key.this, exp.Column)
               and key.this.name == "receipt_date" for key in tree.args["order"].expressions)  # fmt: skip


def _names(tree: exp.Expression, kept: bool = True) -> list[NameFilter]:
    """The names compared with = or IN (kept), or the ones left out (<>, NOT IN, NOT (... = ...))."""
    found = []
    for node in tree.find_all(exp.EQ, exp.In, exp.NEQ):
        if (isinstance(node, exp.NEQ) or _left_out(node)) == kept:
            continue
        sides = [node.this, *node.expressions] if isinstance(node, exp.In) else [node.this, node.expression]
        columns = [side.name for side in sides if isinstance(side, exp.Column) and side.name in _NAME_COLUMNS]
        if not columns:
            continue
        found += [NameFilter(columns[0], side.this) for side in sides
                  if isinstance(side, exp.Literal) and side.is_string]  # fmt: skip
    return found


def _left_out(node: exp.Expression) -> bool:
    parent = node.parent
    while isinstance(parent, exp.Paren):
        parent = parent.parent
    return isinstance(parent, exp.Not)


def _period(tree: exp.Expression) -> tuple[bool, tuple[date | None, date | None] | None]:
    dated_wheres = [where for where in tree.find_all(exp.Where) if _filters_dates(where)]
    if not dated_wheres:
        return False, None
    main = tree.args.get("where") if isinstance(tree, exp.Select) else None
    if main is None or dated_wheres != [main]:
        return True, None
    condition = main.this
    while isinstance(condition, exp.Paren):
        condition = condition.this
    conditions = list(condition.flatten()) if isinstance(condition, exp.And) else [condition]
    start, end = None, None
    for part in conditions:
        if not any(column.name == "receipt_date" for column in part.find_all(exp.Column)):
            continue
        bound = _date_bound(part)
        if bound is None:
            return True, None
        start = max(filter(None, (start, bound[0])), default=None)
        end = min(filter(None, (end, bound[1])), default=None)
    return True, (start, end)


def _filters_dates(where: exp.Where) -> bool:
    """A condition of this WHERE (not of a subquery in it, nor an ORDER BY inside one) reads receipt_date."""
    for column in where.find_all(exp.Column):
        if column.name == "receipt_date" and column.find_ancestor(exp.Where, exp.Select, exp.Order) is where:
            return True
    return False


def _money(tree: exp.Expression) -> tuple[Money, str | None]:
    currency = None
    for node in tree.find_all(exp.EQ):
        if isinstance(node.this, exp.Column) and node.this.name == "currency" and not _left_out(node):
            value = node.expression
            if isinstance(value, exp.Literal) and value.is_string:
                currency = value.this.upper()
    selects = [tree] if isinstance(tree, exp.Select) else []
    selects += [node for node in tree.find_all(exp.Select) if node is not tree]
    used = {column.name for select in selects for projection in select.expressions
            for column in projection.find_all(exp.Column)}  # fmt: skip
    plain, usd, lbp = used & _PLAIN_AMOUNTS, used & _USD_AMOUNTS, used & _LBP_AMOUNTS
    if not (plain or usd or lbp):
        return Money.NONE, currency
    if usd and not plain and not lbp:
        return Money.USD, currency
    if lbp and not plain and not usd:
        return Money.LBP, currency
    return Money.BOTH, currency
