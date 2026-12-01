"""The C3 test sets' gold check (free: no model, no paid call).

    PYTHONPATH="backend;." backend/.venv/Scripts/python.exe -m research.evaluation.c3_check

Sets (written 2026-11-26 by the examiner, blind):
- data/c3_list_top.json: list vs top (behaviours format), in pairs, plus the price of one item at one shop;
- data/c3_list_top_answers.json: answer items whose gold lists 6 to 29 rows (answers format);
- data/c3_two_readings.json: ten words, each asked in both readings (behaviours format, plus tyeb chats).
Users: T1-T3 from ft5_users.json, T4 (user 942, who buys cigarettes) from c3_users.json.

Each test user is seeded through the app as ft5_run does and always removed. Every question is asked through the
app's SQL step with the expected stand-in (the first accepted answer), so the app's own guard, rules and checks see
each gold; every answer item runs its gold and scores its reference answer. It fails on:
- a gold that errors, or that the stand-in cannot get through the app;
- an empty gold without expect_empty (or an expect_empty gold with rows);
- a gold naming a shop, item or category the user does not have;
- a list wording with a LIMIT, or fewer than 2 rows (then list and top cannot differ);
- a top wording whose LIMIT is not its number, that changes nothing, or that cuts a tie (or has a tie inside, which
  would make the ordered comparison depend on how the database breaks it);
- a list answer item with fewer than 6 or more than 29 rows, a row name missing from `must`, or a reference that
  fails its own scoring (numbers, facts, language, gender);
- a dekhan question whose reading does not fit the user's data (has / has no cigarettes);
- a rejected spelling (ft5_sets.rejected_in) in a question, a reply text or a reference.
"""

import argparse
import json
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import sqlglot
from sqlglot import exp

from app.domain.assistant.prompt import VIEW_CATEGORIES

from research.evaluation.ft5_run import ExpectedAnswerStep, ExpectedFt5Model, _answer, _ask, _chat, _nothing, _remove, seeded
from research.evaluation.ft5_sets import (
    DATA_DIR,
    AnswerItem,
    Chat,
    Ft5Question,
    expand_sql,
    load_answers,
    load_behaviours,
    load_chats,
    load_users,
    rejected_in,
)

LIST_TOP_FILE = DATA_DIR / "c3_list_top.json"
ANSWERS_FILE = DATA_DIR / "c3_list_top_answers.json"
TWO_READINGS_FILE = DATA_DIR / "c3_two_readings.json"
USERS_FILE = DATA_DIR / "c3_users.json"
FEWEST_ROWS, MOST_ROWS = 6, 29  # a list answer item's gold rows (her rule: the answer names every row)
NAME_COLUMNS = ("vendor", "item_name", "category", "brand", "receipt_date")  # a row's name, first found
FIXED = {"USD", "LBP", "g", "ml", "pcs", "month", "week", "year", ""}
CIGARETTES = "cigarettes"


@dataclass
class Found:
    problems: list[str] = field(default_factory=list)
    rows: dict[str, list[int]] = field(default_factory=dict)  # question / answer id -> rows of each gold


@dataclass(frozen=True)
class Sets:
    list_top: list[Ft5Question]
    two_readings: list[Ft5Question]
    chats: list[Chat]
    answers: list[AnswerItem]
    entries: dict[str, dict]  # question id (chat turns as WC01.2) -> its raw entry: word, reading, wording, top


def all_users():
    users = load_users()
    users.update(load_users(USERS_FILE))
    return users


def load_sets(list_top: Path = LIST_TOP_FILE, two_readings: Path = TWO_READINGS_FILE,
              answers: Path = ANSWERS_FILE) -> Sets:  # fmt: skip
    entries = {}
    for path in (list_top, two_readings):
        data = json.loads(path.read_text(encoding="utf-8"))
        entries.update({entry["id"]: entry for entry in data["questions"]})
        for chat in data.get("chats", ()):
            for number, turn in enumerate(chat["turns"], 1):
                entries[f"{chat['id']}.{number}"] = {**turn, "word": chat.get("word"), "user": chat["user"]}
    return Sets(load_behaviours(list_top), load_behaviours(two_readings), load_chats(two_readings),
                load_answers(answers), entries)  # fmt: skip


def literals(sql: str) -> set[str]:
    tree = sqlglot.parse_one(sql, read="postgres")
    return {lit.this for lit in tree.find_all(exp.Literal) if lit.is_string}


def limit_of(sql: str) -> int | None:
    tree = sqlglot.parse_one(sql, read="postgres")
    limit = tree.args.get("limit")
    return int(limit.expression.this) if limit is not None else None


def ranking_sql(sql: str) -> tuple[str, int]:
    """The query without its LIMIT, with its ORDER BY keys added as the last columns (how many)."""
    tree = sqlglot.parse_one(sql, read="postgres")
    keys = [ordered.this.copy() for ordered in tree.args["order"].expressions]
    tree.set("limit", None)
    tree.set("offset", None)
    for number, key in enumerate(keys):
        tree = tree.select(exp.alias_(key, f"rank_key_{number}"), copy=False)
    return tree.sql(dialect="postgres"), len(keys)


def tie_problem(run, sql: str) -> str | None:
    """A top-N gold must keep exactly N rows that no tie decides: N+1 distinct ranks at the top."""
    n = limit_of(sql)
    tree = sqlglot.parse_one(sql, read="postgres")
    if n is None or not tree.args.get("order"):
        return None
    ranked, width = ranking_sql(expand_sql(sql))
    ranks = [tuple(row[-width:]) for row in run.gold(ranked).rows]
    if len(ranks) <= n:
        return f"LIMIT {n} changes nothing: only {len(ranks)} rows without it"
    if len(set(ranks[: n + 1])) != n + 1:
        return f"LIMIT {n} cuts a tie or has one inside: ranks {ranks[: n + 1]}"
    return None


def known_names(run) -> set[str]:
    names = run.names
    return set(names.items) | set(names.vendors) | set(names.categories) | set(VIEW_CATEGORIES) | FIXED


def name_problems(ident: str, user: str, sql: str, run) -> list[str]:
    known = known_names(run)
    found = []
    for literal in literals(expand_sql(sql)):
        if literal[:1].isdigit() or literal in known:
            continue
        found.append(f"{ident} [{user}] names '{literal}', which the user does not have")
    return found


def shown(value) -> str:
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return f"{value.day} {value.strftime('%B')} {value.year}"
    return str(value)


def row_names(columns, rows) -> list[str]:
    """Each row's name: the first name column that tells the rows apart (a date list's vendor is the same on every
    row, so its dates are the names)."""
    found = []
    for column in (c for c in NAME_COLUMNS if c in columns):
        index = list(columns).index(column)
        found.append(list(dict.fromkeys(shown(row[index]) for row in rows)))
    return next((names for names in found if len(names) > 1), found[0] if found else [])


def check_question(run, question: Ft5Question, report, entry: dict, found: Found) -> None:
    ident, user = question.id, question.user
    if not report.score.correct:
        found.problems.append(f"{ident} [{user}] the expected stand-in fails through the app: {report.score.reason}")
    counts = []
    for accepted, result in zip(question.accept, report.expected):
        if accepted.sql is None:
            continue
        counts.append(len(result.rows))
        found.problems += name_problems(ident, user, accepted.sql, run)
        if _nothing(result) and not question.expect_empty:
            found.problems.append(f"{ident} [{user}] a gold returns nothing: {question.question}")
        if not _nothing(result) and question.expect_empty:
            found.problems.append(f"{ident} [{user}] marked expect_empty but a gold returns rows")
        if (problem := tie_problem(run, accepted.sql)) is not None:
            found.problems.append(f"{ident} [{user}] {problem}")
    found.rows[ident] = counts
    wording = entry.get("wording")
    sqls = [a.sql for a in question.accept if a.sql]
    if wording == "list":
        if any(limit_of(sql) is not None for sql in sqls):
            found.problems.append(f"{ident} [{user}] a list wording has a LIMIT")
        if any(count < 2 for count in counts):
            found.problems.append(f"{ident} [{user}] a list gold has fewer than 2 rows: list and top would agree")
    if wording == "top" and limit_of(sqls[0]) != entry.get("top"):
        found.problems.append(f"{ident} [{user}] the top gold's LIMIT is not {entry.get('top')}")
    if entry.get("word") == "dekhan":
        has = CIGARETTES in run.names.items
        reading = entry.get("reading")
        if reading == "user has them" and not has or reading == "user has none" and has:
            found.problems.append(f"{ident} [{user}] reading '{reading}' does not fit the user's data")


def check_answer(run, item: AnswerItem, found: Found) -> None:
    report = _answer(run, item, ExpectedAnswerStep())
    found.rows[item.id] = [report.rows]
    found.problems += name_problems(item.id, item.user, item.sql, run)
    is_list = not item.behaviour.startswith("price")
    if is_list and not FEWEST_ROWS <= report.rows <= MOST_ROWS:
        found.problems.append(f"{item.id} [{item.user}] {report.rows} rows, not {FEWEST_ROWS} to {MOST_ROWS}")
    if not report.score.correct:
        found.problems.append(f"{item.id} [{item.user}] the reference fails its own scoring: missing "
                              f"{list(report.score.missing)}, gender {list(report.score.wrong_gender)}, language "
                              f"{report.score.language_ok}, numbers {report.score.numbers_first_try}")  # fmt: skip
    if is_list:
        result = run.gold(item.sql)
        must = {fact.lower() for fact in item.must}
        missing = [name for name in row_names(result.columns, result.rows) if name.lower() not in must]
        if missing:
            found.problems.append(f"{item.id} [{item.user}] rows not named in must: {missing}")


def spelling_problems(sets: Sets) -> list[str]:
    texts = [(q.id, q.question) for q in sets.list_top + sets.two_readings]
    texts += [(t.id, t.question) for chat in sets.chats for t in chat.turns]
    texts += [(q.id, q.reply_text) for q in sets.list_top + sets.two_readings if q.reply_text]
    texts += [(a.id, a.question) for a in sets.answers] + [(a.id, a.reference) for a in sets.answers]
    return [f"{ident} rejected spelling {bad}: {text}" for ident, text in texts if (bad := rejected_in(text))]


def run_check(settings, sets: Sets) -> Found:
    from research.dataset.catalogue import BATCH3_EXTENSION, BATCH4_EXTENSION, load_catalogue

    catalogue = load_catalogue(extension=(BATCH3_EXTENSION, BATCH4_EXTENSION))
    users = all_users()
    found = Found(problems=spelling_problems(sets))
    keys = sorted({q.user for q in sets.list_top + sets.two_readings} | {c.user for c in sets.chats}
                  | {a.user for a in sets.answers})  # fmt: skip
    for key in keys:
        model = ExpectedFt5Model()
        with tempfile.TemporaryDirectory() as storage:
            run = seeded(settings, model, users[key], Path(storage), catalogue)
            try:
                for question in [q for q in sets.list_top + sets.two_readings if q.user == key]:
                    try:
                        report = _ask(run, question, model, question.history)
                    except Exception as error:  # a guard or rules error: the gold cannot run
                        found.problems.append(f"{question.id} [{key}] the gold errors: {error}")
                        continue
                    check_question(run, question, report, sets.entries[question.id], found)
                for chat in [c for c in sets.chats if c.user == key]:
                    try:
                        reports = _chat(run, chat, model, gold=True)
                    except Exception as error:
                        found.problems.append(f"{chat.id} [{key}] a gold errors: {error}")
                        continue
                    for turn, report in zip(chat.turns, reports):
                        check_question(run, turn, report, sets.entries[turn.id], found)
                for item in [a for a in sets.answers if a.user == key]:
                    try:
                        check_answer(run, item, found)
                    except Exception as error:
                        found.problems.append(f"{item.id} [{key}] the gold errors: {error}")
            finally:
                _remove(run.evaluation, run.user_id)
    return found


def main(argv=None) -> int:
    from research.evaluation.wiring import load_settings

    parser = argparse.ArgumentParser(description="Check the C3 sets' golds on the seeded test users (free).")
    parser.add_argument("--list-top", type=Path, default=LIST_TOP_FILE)
    parser.add_argument("--two-readings", type=Path, default=TWO_READINGS_FILE)
    parser.add_argument("--answers", type=Path, default=ANSWERS_FILE)
    args = parser.parse_args(argv)
    sets = load_sets(args.list_top, args.two_readings, args.answers)
    found = run_check(load_settings(), sets)
    for ident in sorted(found.rows):
        print(f"{ident}: rows {found.rows[ident]}")
    print("\n".join(found.problems) or "\nEvery gold runs, returns what it should and passes the checks.")
    return 1 if found.problems else 0


if __name__ == "__main__":
    sys.exit(main())
