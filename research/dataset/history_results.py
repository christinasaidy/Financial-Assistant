"""Each earlier query's result in a training line's chat history, as the app now sends it (2026-12-04).

The app saves every answer's query result in one line (prompt.history_result) and, with
ASSISTANT_HISTORY_RESULTS on, shows it under that query in the next question's history:

    Question: adesh dafa3et benzine hal shaher?
    Reply: SELECT currency, SUM(line_total) ... GROUP BY currency
    Result: USD | 84.00 | 84.00

so "wow", "hal2ad?!" or "explain this number" are answered knowing the amount. Here every SQL reply in a stored
line's history is run again, through the app's guard, answering rules and read-only role, against that user's seeded
receipts with the line's own "Today", and its result is put under it. Nothing else in the prompt changes; the gold
reply never does. As in the app (recent_exchanges), a history over 6,000 characters with its results drops its
oldest whole exchanges.

    python -m research.dataset.history_results <in.jsonl> <out.jsonl>
"""

import json
import re
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Callable

from app.domain.assistant import answer as answers
from app.domain.assistant.prompt import history_result

HEAD = "\n\nEarlier in this chat:\n"
_EXCHANGE = re.compile(r"Question: (.*)\nReply: (.*)")
_TODAY = re.compile(r"\n\nToday: (\d{4}-\d{2}-\d{2})")
MAX_CHARACTERS = 6000  # the app's assistant_history_characters

Run = Callable[[int, str, date], str | None]  # (user, sql, today) -> the result line, or None if it cannot run


class UnreadableHistory(ValueError):
    pass


def _split(prompt: str) -> tuple[str, list[tuple[str, str]], str]:
    """(the prompt before the history, its exchanges, the rest from the question on)."""
    before, after = prompt.split(HEAD, 1)
    block, rest = after.split("\n\nQuestion: ", 1)
    exchanges = [(m.group(1), m.group(2)) for m in _EXCHANGE.finditer(block)]
    if "\n".join(f"Question: {q}\nReply: {r}" for q, r in exchanges) != block:
        raise UnreadableHistory("the history is not question / reply pairs")
    return before, exchanges, "\n\nQuestion: " + rest


def _literal(name: str) -> str:
    return "'" + name.replace("'", "''") + "'"


def with_results(row: dict, run: Run) -> tuple[dict, Counter]:
    """The row with a Result line under each SQL reply of its history (rows with no history unchanged)."""
    counts: Counter = Counter()
    prompt = row["messages"][0]["content"]
    if row["labels"].get("kind") == "answer" or HEAD not in prompt:
        return row, counts
    before, exchanges, rest = _split(prompt)
    today = date.fromisoformat(_TODAY.search(prompt).group(1))
    swap = row["labels"].get("shop_swap") or {}  # the mix's new shop names {seeded name: name in the line}
    turns = []
    for question, reply in exchanges:
        result = ""
        if not reply.startswith(("REPLY:", "CLARIFY:", "UNSUPPORTED")):
            sql = reply
            for seeded, shown in swap.items():  # run it with the names the seeded receipts have
                sql = sql.replace(_literal(shown), _literal(seeded))
            found = run(row["labels"]["user"], sql, today)
            for seeded, shown in swap.items():  # and show the line's own names
                found = found.replace(seeded, shown) if found else found
            counts["results" if found is not None else "could not run"] += 1
            result = found or ""
        turns.append((question, reply, result))
    while turns and sum(len(q) + len(r) + len(res) for q, r, res in turns) > MAX_CHARACTERS:
        turns.pop(0)
        counts["oldest exchange dropped"] += 1
    if not turns:  # cannot happen with the app's caps, but a prompt with an empty history block would be wrong
        raise UnreadableHistory("no exchange left")
    block = "\n".join(f"Question: {q}\nReply: {r}" + (f"\nResult: {res}" if res else "") for q, r, res in turns)
    content = before + HEAD + block + rest
    return {**row, "messages": [{**row["messages"][0], "content": content}, *row["messages"][1:]]}, counts


def settled(sql: str, columns: list[str], rows: list[tuple]) -> list[tuple]:
    """The rows with their ties in one fixed order, so every build shows the same result line. Rows the query's ORDER
    BY leaves equal (three receipts of one day under "ORDER BY receipt_date") come back in the database's physical
    order, which changes from run to run as users are seeded and removed; within each run of equal sort keys they are
    put in the order of their values. With no ORDER BY every row is a tie. A sort key that is not one of the result's
    columns leaves the rows as they came (nothing to tell ties by), and a LIMIT is the database's own choice."""
    import sqlglot  # noqa: PLC0415
    from sqlglot import exp  # noqa: PLC0415

    def plain(row: tuple) -> tuple:
        return tuple((value is None, str(value)) for value in row)

    try:
        tree = sqlglot.parse_one(sql, read="postgres")
    except sqlglot.errors.ParseError:
        return rows
    first = tree  # a UNION's ORDER BY is its own; its columns are its first SELECT's
    while isinstance(first, exp.Union):
        first = first.this
    if not isinstance(first, exp.Select) or tree.args.get("limit"):
        return rows
    order = tree.args.get("order")
    if order is None:
        return sorted(rows, key=plain)
    shown = {e.sql(): i for i, e in enumerate(first.expressions) if not isinstance(e, exp.Alias)}
    shown |= {e.this.sql(): i for i, e in enumerate(first.expressions) if isinstance(e, exp.Alias)}
    keys = []
    for ordered in order.expressions:
        name = ordered.this.name if isinstance(ordered.this, exp.Column) else ""
        if name in columns:
            keys.append(columns.index(name))
        elif ordered.this.sql() in shown:
            keys.append(shown[ordered.this.sql()])
        else:
            return rows
    out, start = [], 0
    for end in range(1, len(rows) + 1):
        if end == len(rows) or [rows[end][k] for k in keys] != [rows[start][k] for k in keys]:
            out += sorted(rows[start:end], key=plain)
            start = end
    return out


def result_line(rows) -> str:
    """What the app saves for a query's rows (assistant_service): "nothing found" when nothing matched."""
    return history_result(()) if answers.is_empty_result(rows) else history_result(rows)


def seeded_runs(users: set[int]):
    """For each user in turn: seed them, yield (user, run), remove them, as the dataset builders do."""
    from research.dataset import build  # noqa: PLC0415
    from research.dataset import ft6_words as w  # noqa: PLC0415
    from research.dataset.ft6_chats import StandIn  # noqa: PLC0415
    from research.dataset.batch4 import load_batch4_catalogue  # noqa: PLC0415
    from research.dataset.users import SHORT_USERS, make_short_user, remove_user, seed_user  # noqa: PLC0415
    from app.domain.assistant.errors import QueryFailed, QueryRejected, UnsafeQuery  # noqa: PLC0415
    from app.infrastructure.sql.query_rules import SqlGlotQueryRules  # noqa: PLC0415
    from app.infrastructure.sql.sql_guard import SqlGlotGuard  # noqa: PLC0415

    settings = build.load_settings()
    if not settings.readonly_database_url:
        raise ValueError("needs the configured read-only database role")
    guard, rules = SqlGlotGuard(), SqlGlotQueryRules()
    hers: dict = {}
    for number in sorted(users):
        if number in SHORT_USERS:  # batch 5's short lists (short_lists_build.py)
            user = make_short_user(load_batch4_catalogue(), number)
        else:
            try:
                user = w.user_data(number).user
            except w.DraftError:  # not a batch 1-4 user: one of her sentences' users (held-out A, C, D)
                if not hers:
                    from research.dataset.her_lines import test_users  # noqa: PLC0415

                    hers = test_users()
                if number not in hers:
                    raise
                user = hers[number]
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, StandIn(), user.today, Path(storage))
            user_id = seed_user(services, user)
            try:
                names = services.assistant.prompt_names(user_id)
                cache: dict = {}

                def run(user: int, sql: str, today: date) -> str | None:
                    if (sql, today) not in cache:
                        try:
                            prepared = rules.prepare(guard.check(sql), names, today)
                            found = services.assistant.run_query(user_id, prepared)
                            cache[sql, today] = result_line(settled(prepared, found.columns, found.rows))
                        except (UnsafeQuery, QueryRejected, QueryFailed):
                            cache[sql, today] = None
                    return cache[sql, today]

                yield number, run
            finally:
                remove_user(services, user_id)


def add_results(rows: list[dict]) -> tuple[list[dict], Counter]:
    """Every row with its history's results, one seeded user at a time."""
    by_user: dict[int, list[int]] = defaultdict(list)
    for index, row in enumerate(rows):
        if row["labels"].get("kind") != "answer" and HEAD in row["messages"][0]["content"]:
            by_user[row["labels"]["user"]].append(index)
    out, total = list(rows), Counter()
    for number, run in seeded_runs(set(by_user)):
        for index in by_user[number]:
            out[index], counts = with_results(rows[index], run)
            total += counts
        print(f"user {number}: {len(by_user[number])} lines", flush=True)
    return out, total


def main(argv=None) -> int:
    source, target = map(Path, (argv or sys.argv[1:]))
    rows = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]
    out, counts = add_results(rows)
    target.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
    print(dict(counts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
