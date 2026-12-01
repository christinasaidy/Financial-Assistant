"""The Standard mode's query tool and the brand check (2026-11-30): the rules now want the user's brands, so the tool
reads them (only when the query says brand) and a listed brand still runs. The database and the model are fakes."""

import json
from contextlib import contextmanager
from datetime import date
from types import SimpleNamespace

from app.application.assistant.dtos import QueryResult, ToolCall
from app.application.assistant.standard_tools import StandardTools, ToolContext
from app.domain.assistant.names import KnownName
from app.infrastructure.sql.query_rules import SqlGlotQueryRules
from app.infrastructure.sql.sql_guard import SqlGlotGuard

CONTEXT = ToolContext(date(2026, 11, 23), "how much did I spend on terea?")
ASKED: list[int] = []


def tools() -> StandardTools:
    names = SimpleNamespace(existing=lambda kind, wanted: set(wanted),
                            brands=lambda limit: ASKED.append(limit) or [KnownName("terea", 2, date(2026, 11, 20))])

    @contextmanager
    def uow(user_id):
        yield SimpleNamespace(names=names)

    runner = SimpleNamespace(run=lambda user_id, sql: QueryResult(sql, ["total"], [(1,)], False))
    nothing = object()
    return StandardTools(uow, SqlGlotGuard(), SqlGlotQueryRules(), runner, nothing, nothing, nothing)


def query(sql: str):
    outcome = tools().run(1, ToolCall("toolu_1", "query_receipts", {"sql": sql}), CONTEXT)
    return outcome, json.loads(outcome.content)


def test_a_brand_the_user_has_runs():
    outcome, body = query("SELECT SUM(line_total) FROM purchases WHERE brand = 'terea'")
    assert not outcome.is_error and body["row_count"] == 1


def test_a_brand_the_user_does_not_have_is_sent_back():
    outcome, body = query("SELECT SUM(line_total) FROM purchases WHERE brand IN ('terea', 'marlboro')")
    assert outcome.is_error and "'marlboro' is not one of the user's brands" in body["error"]


def test_the_brands_are_read_only_for_a_query_that_says_brand():
    ASKED.clear()
    query("SELECT SUM(line_total) FROM purchases WHERE item_name = 'bread'")
    assert ASKED == []
    query("SELECT SUM(line_total) FROM purchases WHERE brand = 'terea'")
    assert len(ASKED) == 1 and ASKED[0] >= 1000
