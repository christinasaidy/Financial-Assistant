"""The answer step's "Period:" line in the training answers (her call of 2026-12-05).

The app now tells the answer step which days the query looked at (prompt.period_words): in her ft8 chat the query
for "aktar ma7alet reht 3alaya" read every receipt, but the answer said "hal shaher", taken from the question before
it. Every answer line in the mix gets the same line the app would write, from the query it answered:

- the query is found by the answer's spec (its source_spec first; the ft10 "nothing else" and "simpler" lines and the
  answer repairs lead back to the answer they were made from), among every SQL line of the datasets;
- it must give exactly the result columns the answer was shown, so a spec reused for another query never counts;
- the line is the app's own (SqlGlotQueryRules.period) with the answer's today.

When the query was edited after the answer was written, the period every version of it has is used; the "list
everything" answers take their spec's period, and five "Eh" answers the one their chat names (read by hand).
A line with none of these would be left out rather than given a guessed period (none is, 2026-12-05).
"""

import json
import re
from collections import defaultdict
from datetime import date
from functools import cache

from research.dataset import build

_TODAY = re.compile(r"^Today: (\d{4}-\d\d-\d\d)$", re.M)
_COLUMNS = re.compile(r"^Result columns: (.*)$", re.M)
SIMPLER = build.RAW_DIR / "ft10" / "simpler.json"


def is_answer(row: dict) -> bool:
    return "The user's vendors" not in row["messages"][0]["content"] and _COLUMNS.search(row["messages"][0]["content"])


@cache
def _indexes():
    sqls, answers = defaultdict(set), defaultdict(set)
    for path in build.DATA_DIR.rglob("*.jsonl"):
        if path.relative_to(build.DATA_DIR).parts[0].startswith("mix"):
            continue
        for line in path.open(encoding="utf-8"):
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if not isinstance(row, dict) or "messages" not in row:
                continue
            labels, gold = row.get("labels", {}), row["messages"][-1]["content"]
            if gold.startswith(("SELECT", "WITH")):
                sqls[labels.get("spec")].add(gold)
            elif labels.get("source_spec"):
                answers[labels.get("spec")].add(labels["source_spec"])
    simpler = {x["id"]: x["spec"] for x in json.loads(SIMPLER.read_text(encoding="utf-8"))} if SIMPLER.exists() else {}
    return sqls, answers, simpler


def _specs(labels: dict) -> list[str]:
    _, answers, simpler = _indexes()
    found, todo = [], [labels.get("source_spec"), labels.get("spec")]
    while todo:
        spec = todo.pop(0)
        if not spec or spec in found:
            continue
        found.append(spec)
        if spec.startswith("f10-nothing-"):
            todo.append(spec.removeprefix("f10-nothing-"))
        if spec in simpler:
            todo.append(simpler[spec])
        if (base := re.sub(r"[b-z]$", "", spec)) in simpler:  # her extra "ma fhmt" forms: f10-simpler-05b ...
            todo.append(simpler[base])
        todo += sorted(answers.get(spec, ()))
    return found


@cache
def _columns(sql: str) -> tuple[str, ...] | None:
    from app.infrastructure.sql.query_rules import _parse  # noqa: PLC0415

    try:
        return tuple(_parse(sql).named_selects)
    except Exception:  # noqa: BLE001  (an unreadable query just does not match)
        return None


# The "list everything" answers of batch 5 name their period in the spec instead of a query line.
LISTING = {"listing/this_month": "receipt_date >= date_trunc('month', CURRENT_DATE) AND receipt_date < "
                                 "date_trunc('month', CURRENT_DATE) + INTERVAL '1 month'",
           "listing/last_month": "receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '1 month' AND "
                                 "receipt_date < date_trunc('month', CURRENT_DATE)",
           "listing/since_start_of_year": "receipt_date >= date_trunc('year', CURRENT_DATE)"}  # fmt: skip
# Five answers to "Eh" (yes, to a question back) whose spec has queries for several periods; the earlier question
# in each one's chat names it (read by hand, 2026-12-05): "ekher shaher" is last month (her ruling), "hal sene" this
# year, no period is every receipt.
EH = {"ca-t-41": "lm", "ca-t-29": "lm", "ca-t-35": "all", "ca-t-62": "all", "ca-v-132": "yr"}
_EH_SQL = {"lm": LISTING["listing/last_month"], "yr": LISTING["listing/since_start_of_year"], "all": None}


def query_of(row: dict) -> str | None:
    """The SQL the answer line answered, or None when no single one gives its result columns."""
    sqls, _, _ = _indexes()
    columns = tuple(name.strip() for name in _COLUMNS.search(row["messages"][0]["content"]).group(1).split(" | "))
    for spec in _specs(row["labels"]):
        matching = sorted(sql for sql in sqls.get(spec, ()) if _columns(sql) == columns)
        if matching:
            return matching[0] if len({period_of(sql, row) for sql in matching}) == 1 else None
    return None


def _sql(condition: str | None) -> str:
    return "SELECT 1 FROM receipts" + (f" WHERE {condition}" if condition else "")


def period_for(row: dict) -> str | None:
    """The answer's period: its query's (above); else, when the query was edited since the answer was written (a
    column added), the period every version of it has; else the listing spec's or the hand-read "Eh" chat's."""
    sql = query_of(row)
    if sql:
        return period_of(sql, row)
    sqls, _, _ = _indexes()
    specs = _specs(row["labels"])
    versions = {period_of(sql, row) for spec in specs for sql in sqls.get(spec, ())}
    if len(versions) == 1 and None not in versions:
        return versions.pop()
    if (spec := next((s for s in specs if s in LISTING), None)) is not None:
        return period_of(_sql(LISTING[spec]), row)
    if (key := EH.get(row["labels"].get("job_id"))) is not None:
        return period_of(_sql(_EH_SQL[key]), row)
    return None


def period_of(sql: str, row: dict) -> str | None:
    from app.infrastructure.sql.query_rules import SqlGlotQueryRules  # noqa: PLC0415

    today = date.fromisoformat(_TODAY.search(row["messages"][0]["content"]).group(1))
    return SqlGlotQueryRules().period(sql, today)


def with_period(row: dict) -> dict | None:
    """The answer line with its "Period:" line before the result, or None when its query cannot be found."""
    prompt = row["messages"][0]["content"]
    if "\nPeriod: " in prompt or row["labels"].get("app_prompt") or row["labels"].get("source") == "ft10/budget_answers":
        # already the app's own prompt (ft10_budget_answers, built before the label, and every line labelled
        # app_prompt record it): the app writes no Period line for a budget's or a subscription's query
        return row
    period = period_for(row)
    if period is None:
        return None
    found = _COLUMNS.search(prompt)
    new = prompt[:found.start()] + f"Period: {period}\n" + prompt[found.start():]
    return {"messages": [{**row["messages"][0], "content": new}, *row["messages"][1:]],
            "labels": {**row["labels"], "period_line": period}}
