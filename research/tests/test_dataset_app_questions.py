"""Batch 5 pre-flight set 18 (the lead's decisions, 2026-11-24): how-to questions are UNSUPPORTED; a receipts list is
each receipt's date, shop and total; a threshold's gold is the period's total with the amount in the question; no
budgets. Do not change an expected value to make a test pass."""

import json
from collections import Counter

import pytest

from research.dataset import app_questions, chat_gaps
from research.evaluation.ft5_leak import leaks
from research.evaluation.ft5_sets import question_texts

JOBS = json.loads(app_questions.PLAN_FILE.read_text(encoding="utf-8"))


def test_the_saved_plan_is_the_plan():
    assert app_questions.plan() == JOBS
    assert Counter(j["kind"] for j in JOBS) == Counter(app_questions.COUNTS)
    how = [j for j in JOBS if j["kind"] == "how to"]
    assert any(j["first"] for j in how) and any(not j["first"] for j in how)  # first messages and after an answer


def test_each_kind_gets_its_gold():
    for job in JOBS:
        if job["kind"] == "how to":
            assert job["reply"] == "UNSUPPORTED"
        else:
            p = chat_gaps._period(job["slot"]["period"], __import__("datetime").date.fromisoformat(job["today"]))
            assert p.sql in job["reply"]
        if job["kind"] == "threshold":
            assert str(job["slot"]["amount"]) in job["line"] and str(job["slot"]["amount"]) not in job["reply"]
    for change, why in ((lambda j: j.update(reply="SELECT 1"), "UNSUPPORTED"),):
        bad = json.loads(json.dumps(JOBS))
        change(next(j for j in bad if j["kind"] == "how to"))
        with pytest.raises(app_questions.AppQuestionsError, match=why):
            app_questions.check(bad)
    bad = json.loads(json.dumps(JOBS))
    one = next(j for j in bad if j["kind"] == "threshold")
    one["line"] = one["line"].replace(str(one["slot"]["amount"]), "some")
    with pytest.raises(app_questions.AppQuestionsError, match="amount"):
        app_questions.check(bad)
    bad = json.loads(json.dumps(JOBS))
    bad[0]["line"] = "how do I set a budget?"
    with pytest.raises(app_questions.AppQuestionsError, match="budget"):
        app_questions.check(bad)


def test_no_leak():
    assert leaks(question_texts(), [j["line"] for j in JOBS]) == []
