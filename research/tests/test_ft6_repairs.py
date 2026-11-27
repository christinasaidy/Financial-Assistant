"""Second attempts (research/dataset/ft6_repairs.py, the pre-ft6 audit of 2026-11-27): approved lines, unchanged,
after the app's own message for a wrong first reply. The messages are the app's (its checks are called), so a test
here never states one by hand."""

import json
from datetime import date
from pathlib import Path

import pytest

from app.domain.assistant import answer as answers
from app.domain.assistant.errors import UnusableReply
from app.domain.assistant.prompt import UserNames, answer_repair_prompt, repair_prompt
from app.infrastructure.sql.query_rules import SqlGlotQueryRules
from research.dataset import ft6_repairs
from research.dataset.ft6_repairs import SQL_KINDS, allowed_numbers, query_problem, wrong_answer, wrong_sql

NAMES = UserNames(items=["cucumber"], vendors=["Bou Khalil"], categories=["Groceries"])
TODAY = date(2026, 5, 20)
GOLD = ("SELECT currency, SUM(line_total) AS total_spent, SUM(line_total_usd) AS total_spent_usd FROM purchases WHERE "
        "item_name = 'cucumber' AND vendor = 'Bou Khalil' AND receipt_date >= date_trunc('month', CURRENT_DATE) "
        "GROUP BY currency")
RULES = SqlGlotQueryRules()
DATA = Path(ft6_repairs.__file__).parent / "data" / "ft6"


def _problem(sql):
    return query_problem(RULES, sql, NAMES, TODAY, "aday sarafet 3al khyar 3and Bou Khalil hal shaher?",
                         "aday sarafet 3al khyar 3and Bou Khalil hal shaher?", ())


def test_the_gold_passes_the_apps_checks():
    assert _problem(GOLD) is None


@pytest.mark.parametrize("kind", SQL_KINDS)
def test_every_wrong_first_reply_is_one_the_app_sends_back(kind):
    wrong = wrong_sql(GOLD, kind)
    assert wrong is not None and wrong != GOLD
    assert _problem(wrong) is not None


def test_a_repair_example_is_the_apps_second_prompt_and_the_gold():
    wrong = wrong_sql(GOLD, "loose item")
    problem = _problem(wrong)
    prompt = repair_prompt("...\nQuestion: aday sarafet 3al khyar 3and Bou Khalil hal shaher?\nReply:", wrong, problem)
    assert prompt.endswith(f"Reply:\n{wrong}\n\nThat reply could not be used: {problem}\n"
                           "Reply again, following the rules above.\nReply:")


ANSWER_PROMPT = ("Write the answer.\nToday: 2026-05-20\nQuestion: adde sarafet 3and Bou Khalil hal shaher?\n"
                 "Result columns: currency | total_spent | total_spent_usd\nRow: LBP | 2865000.00 | 32.01\n"
                 "Row: USD | 23.20 | 23.20\nColumn totals: total_spent_usd = 55.21\nNumber of receipts used: 6\n\nAnswer:")
ANSWER = "Sarafet 2,865,000 LBP w $23.20 hal shaher, ya3ne ta2riban $55.21 bel majmou3."


def test_an_answer_with_a_made_up_total_is_sent_back_and_the_approved_one_is_not():
    allowed = allowed_numbers(ANSWER_PROMPT)
    answers.check_numbers(ANSWER, allowed, "the result")
    wrong = wrong_answer(ANSWER, ANSWER_PROMPT)
    assert wrong == "Sarafet 2,865,000 LBP w $78.41 hal shaher, ya3ne ta2riban $55.21 bel majmou3."
    with pytest.raises(UnusableReply):
        answers.check_numbers(wrong, allowed, "the result")


def _rows(split):
    path = DATA / f"repairs_{split}.jsonl"
    if not path.exists():
        pytest.skip("data/ft6/repairs_*.jsonl not built")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_the_built_examples_hold_the_counts_mostly_arabizi_and_the_apps_own_messages():
    rows = _rows("train")
    sql = [r for r in rows if "That reply could not be used: " in r["messages"][0]["content"]]
    answer = [r for r in rows if "That answer could not be used: " in r["messages"][0]["content"]]
    assert len(sql) >= 40 and len(answer) >= 15 and len(sql) + len(answer) == len(rows)
    assert sum(r["labels"]["language"] != "english" for r in rows) >= 0.75 * len(rows)
    for row in rows:
        prompt, gold = row["messages"][0]["content"], row["messages"][1]["content"]
        assert row["labels"]["repair"] and row["labels"]["template"] == "REPAIR"
        assert f"could not be used: {row['labels']['repair_problem']}\n" in prompt
        first = prompt.rsplit("\n\nThat ", 1)[0].rsplit("\n", 1)[1]  # the wrong first reply, as the app quotes it
        assert first != gold and prompt.endswith(("Reply:", "Answer:"))


def test_each_built_example_is_rebuilt_exactly_from_its_parts():
    for row in _rows("train") + _rows("validation"):
        prompt = row["messages"][0]["content"]
        head, rest = prompt.rsplit("\n\nThat ", 1)
        base, first = head.rsplit("\n", 1)
        problem = row["labels"]["repair_problem"]
        build = answer_repair_prompt if rest.startswith("answer") else repair_prompt
        assert build(base, first, problem) == prompt


@pytest.mark.parametrize("kind, wrote, told", [
    ("loose shop", "vendor ILIKE '%bou khalil%'", "must match exactly"),
    ("loose item", "item_name LIKE '%cucumber%'", "must match exactly"),
    ("lower case shop", "vendor = 'bou khalil'", "is not one of the user's vendors"),
    ("lower() shop", "lower(vendor) = 'bou khalil'", "without functions around it"),
    ("now()", "now()", "Use CURRENT_DATE"),
    ("current_timestamp", "CURRENT_TIMESTAMP", "Use CURRENT_DATE"),
    ("'today'", "'today'::date", "Use CURRENT_DATE"),
])  # fmt: skip
def test_each_kind_breaks_one_thing_and_gets_the_apps_message_for_it(kind, wrote, told):
    wrong = wrong_sql(GOLD, kind)
    assert wrote in wrong and told in _problem(wrong)


def test_a_total_the_result_gives_is_never_used_as_the_wrong_number():
    prompt = ANSWER_PROMPT.replace("Column totals: total_spent_usd = 55.21", "Column totals: total_spent_usd = 78.41")
    assert wrong_answer("Sarafet $23.20 w $55.21.", prompt) is None


def test_the_mix_spelling_pass_leaves_a_second_attempt_as_it_was():
    from research.dataset.fixes import spelled

    for row in _rows("train"):
        assert spelled(row) is row
