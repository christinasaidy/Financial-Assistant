"""Her chat as a regression set (C3, approved 2026-11-26): research/evaluation/data/c3_her_chat.json and its answer
items. Offline checks; the keys are run on test user T1 by research.evaluation.c3_sets.run_her_chat (free, with the
expected stand-in: 76/76 on 2026-11-26)."""

import re
from pathlib import Path

import pytest
import sqlglot
from app.domain.assistant.answer import ReplyForm
from app.domain.assistant.prompt import VIEW_CATEGORIES
from app.infrastructure.sql.sql_guard import SqlGlotGuard
from sqlglot import exp

from research.dataset.catalogue import (
    BATCH3_EXTENSION,
    BATCH4_EXTENSION,
    load_catalogue,
)
from research.evaluation import c3_sets, ft5_scoring
from research.evaluation.ft5_sets import load_answers, load_users, make_test_user

CHATS, APP_TURNS = c3_sets.load_her_chat()
TURNS = {t.id: t for c in CHATS for t in c.turns}
ANSWERS = load_answers(c3_sets.HER_CHAT_FILE.with_name("c3_her_chat_answers.json"))
REVIEW = Path(__file__).resolve().parents[2] / "reports" / "ft5_chat_review.md"


def test_every_turn_of_her_chat_but_the_dropped_and_the_unsaved():
    assert sorted(int(i[2:]) for i in TURNS) == [n for n in range(1, 82) if n != 70]  # 70: the pod dropped; 82: lost
    assert [c.id for c in CHATS] == ["H1", "H2", "H3", "H4", "H5", "H6", "H7"]
    assert {c.user for c in CHATS} == {"T1"}


def test_the_app_turns():
    assert APP_TURNS == {"HC20": "what_else", "HC62": "what_else", "HC77": "explain_again", "HC78": "explain_again"}


def test_the_questions_are_hers_word_for_word():
    if not REVIEW.exists():
        pytest.skip("Her chat review is not here (reports/ft5_chat_review.md)")
    asked = dict(re.findall(r"^(\d+)\. \S+ \*\*(.+?)\*\*$", REVIEW.read_text(encoding="utf-8"), re.MULTILINE))
    for ident, turn in TURNS.items():
        assert turn.question == " ".join(asked[str(int(ident[2:]))].split()), ident


def test_her_rulings():
    assert "'2026-09-01'" in TURNS["HC13"].accept[0].sql and "'2026-10-01'" in TURNS["HC13"].accept[0].sql
    assert TURNS["HC23"].accept[0].reply is ReplyForm.UNSUPPORTED  # pure advice (2026-11-26)
    assert TURNS["HC81"].accept[0].sql  # advice with a spending part: the spending part
    assert TURNS["HC45"].accept[0].reply is ReplyForm.CLARIFY  # food alone is asked back
    assert TURNS["HC03"].accept[0].reply is ReplyForm.UNSUPPORTED  # another person
    assert TURNS["HC68"].expect_empty  # no ABC purchases last month: the honest answer is nothing


def test_every_gold_is_safe_and_names_only_what_t1_has():
    catalogue = load_catalogue(extension=(BATCH3_EXTENSION, BATCH4_EXTENSION))
    plan = make_test_user(load_users()["T1"], catalogue)
    known = (set(plan.shops) | set(plan.items) | set(catalogue.default_categories) | set(VIEW_CATEGORIES)
             | {"USD", "LBP", "month", "week", "year", ""})  # fmt: skip
    golds = [a.sql for t in TURNS.values() for a in t.accept if a.sql] + [a.sql for a in ANSWERS]
    for sql in golds:
        SqlGlotGuard().check(sql)
        tree = sqlglot.parse_one(sql, read="postgres")
        for literal in (lit.this for lit in tree.find_all(exp.Literal) if lit.is_string):
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}|\d+( (day|week|month|year)s?)?", literal) or literal in known, sql


def test_history_is_the_gold_trimmed_as_the_app_trims_it():
    for chat in CHATS:
        for before, turn in zip(chat.turns, chat.turns[1:]):
            assert turn.history and turn.history[-1].question == before.question, turn.id
            assert len(turn.history) <= 6, turn.id
            assert sum(len(e.question) + len(e.reply) for e in turn.history) <= 6000, turn.id
        assert chat.turns[0].history == ()
    assert TURNS["HC05"].history[-1].reply == "CLARIFY: ma la2ayt fatoura mn Spinneys, ya3ne Bou Khalil?"


def test_trimming_drops_the_oldest_first():
    from app.domain.assistant.prompt import Exchange

    many = [Exchange(f"q{i}", "x" * 10) for i in range(9)]
    assert [e.question for e in c3_sets.trimmed(many)] == ["q3", "q4", "q5", "q6", "q7", "q8"]
    long = [Exchange("q0", "x" * 5000), Exchange("q1", "x" * 2000)]
    assert [e.question for e in c3_sets.trimmed(long)] == ["q1"]


def test_answer_items_are_consistent():
    assert [a.id for a in ANSWERS] == ["HA09", "HA10", "HA19", "HA21", "HA37", "HA61", "HA63", "HA71"]
    for item in ANSWERS:
        assert item.sql == TURNS[f"HC{item.id[2:]}"].accept[0].sql, item.id  # the turn's own key
        folded = " ".join(item.reference.lower().split())
        assert all(any(o.lower() in folded for o in fact.split("|")) for fact in item.must), item.id
        assert ft5_scoring.wrong_gender_words(item.reference, item.gender) == (), item.id
        assert ft5_scoring.language_of(item.reference) in (item.language, "unclear"), item.id


# Her chat questions in the ft5 mix were "aday sarafet Bi Cafe Younes" and "w shu jebet men honik?" (counted
# 2026-11-26). Since 2026-11-26 the mix leaves out copies of every test set's questions (mix.py: held_out_questions),
# so none is left, as planned for fine-tune 6.
KNOWN_OVERLAPS: set[str] = set()


def test_no_new_overlap_with_the_training_mix():
    from research.evaluation.ft5_leak import (
        DATASET_DATA,
        leaks,
        near_copies,
        training_questions,
    )

    mix = DATASET_DATA / "mix"
    if not mix.exists() or not any(mix.glob("*.jsonl")):
        pytest.skip("No training mix here (research/dataset/data/mix)")
    training = training_questions(mix)
    asked = [t.question for t in TURNS.values()]
    found = {q for q in near_copies(asked, training)} | {f.split(": ", 1)[1] for f in leaks(asked, training)}
    assert found == KNOWN_OVERLAPS
