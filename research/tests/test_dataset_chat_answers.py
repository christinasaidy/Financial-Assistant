"""Batch 5: chat answers naming what an earlier question asked about (chat_answers.py), her yes of 2026-11-23 and the
backend's answer prompt with the earlier questions. Do not change an expected value to make a test pass. These tests
read the frozen plan and the saved jobs."""

import json
from collections import Counter

import pytest

from research.dataset import chat_answers as ca

PLAN = ca.frozen_plan()
JOBS = [json.loads(line) for line in ca.JOBS_FILE.read_text(encoding="utf-8").splitlines()]


def test_the_rows_follow_on_from_an_earlier_question_and_splits_never_mix():
    assert Counter(j["split"] for j in PLAN) == {"train": 130, "validation": 20}
    for job in PLAN:
        assert job["earlier"] and (job["given"] or job["template"] == "CH1")
        for column, name in job["given"]:  # the current question does not say it: only an earlier one does
            assert f"{column} = " in job["sql"]
    assert len({(j["user"], j["question"]) for j in PLAN}) == len(PLAN)
    assert len(Counter(j["template"] for j in PLAN)) >= 6  # spread over the kinds
    assert {j["answer_id"] for j in JOBS} <= {j["answer_id"] for j in PLAN} and len(JOBS) >= 140


def test_the_prompt_lists_the_earlier_questions_oldest_first_before_the_question():
    for job in JOBS:
        prompt = job["prompt"]
        head = "Earlier questions in this chat (the question below may follow on from them; name what it is about):\n"
        assert head + "".join(f"- {q}\n" for q in job["earlier"]) + f"Question: {job['question']}\n" in prompt
        assert "Result columns: " + " | ".join(job["columns"]) in prompt


def test_the_prompt_function_gives_the_earlier_questions():
    from datetime import date

    job = JOBS[0]
    prompt = ca.answer_prompt(job, job["columns"], job["rows"], {}, None, False, date.fromisoformat(job["today"]))
    assert "".join(f"- {q}\n" for q in job["earlier"]) + f"Question: {job['question']}\n" in prompt


def test_the_answer_must_name_what_the_earlier_question_gives():
    job = next(j for j in JOBS if j["given"] and j["given"][0][0] == "item_name")
    name = job["given"][0][1]
    assert any(name in p for p in ca.answer_problems(job, "Sarafet kel shi."))
    assert not any("earlier question" in p for p in ca.answer_problems(job, f"3al {name}: ma fi shi tene."))


def test_review_flags_first_and_replay_reads_her_answers(tmp_path):
    job = next(j for j in JOBS if j["given"] and j["given"][0][0] == "item_name")
    text = f"El {job['given'][0][1]}, w bas."
    page = ca.review({job["answer_id"]: {"answer": text}}, JOBS)
    assert page.split("## The rest")[0].count("no answer written") == len(JOBS) - 1
    (tmp_path / "r.json").write_text(json.dumps({job["answer_id"]: text}), encoding="utf-8")
    assert not ca.answer_problems(job, text)
    report = ca.replay(tmp_path / "r.json", out_dir=tmp_path)
    assert report[job["split"]] == 1 and report["left out"] == {"not reviewed": len(JOBS) - 1}
    row = json.loads((tmp_path / f"chat_answers_{job['split']}.jsonl").read_text(encoding="utf-8"))
    assert row["messages"][0]["content"] == job["prompt"] and row["labels"]["earlier"] == len(job["earlier"])
    bad = f"El {job['given'][0][1]}: $999,999."  # names it, but a number the result does not have
    assert ca.answer_problems(job, bad) and not any("earlier question" in p for p in ca.answer_problems(job, bad))
    (tmp_path / "bad.json").write_text(json.dumps({job["answer_id"]: bad}), encoding="utf-8")
    with pytest.raises(ValueError):
        ca.replay(tmp_path / "bad.json", out_dir=tmp_path)
