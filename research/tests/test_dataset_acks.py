"""Batch 5 pre-flight set 17: thanks after a real answer (acks.py, approved 2026-11-24). The rules: her approved thanks
lines word for word, after one of her approved stored questions with its gold, with part 2's reply; no "ma fhemet",
none of the talk set's reactions. Do not change an expected value to make a test pass."""

import json
from collections import Counter

import pytest

from research.dataset import acks, batch5, smalltalk
from research.dataset.rerender import read_prompt
from research.evaluation.ft5_leak import leaks
from research.evaluation.ft5_sets import question_texts

JOBS = json.loads(acks.PLAN_FILE.read_text(encoding="utf-8"))
STORED = {s.spec: s for ss in batch5.load_stored().values() for s in ss}


def test_the_saved_plan_is_the_plan_40_chats():
    assert acks.plan() == JOBS
    assert len(JOBS) == 40 and len({j["job_id"] for j in JOBS}) == 40
    for split, counts in acks.COUNTS.items():
        assert Counter(j["language"] for j in JOBS if j["split"] == split) == Counter(counts)


def test_her_lines_after_a_real_answer_with_part_2s_reply():
    acks.check(JOBS)
    for job in JOBS:
        assert (job["kind"], job["language"], job["line"]) in acks.APPROVED
        first = STORED[job["first"]["spec"]]
        assert first.user == job["user"] and first.kind == "sql" and job["first"]["reply"] == first.target
        assert job["reply"] == smalltalk.reply_for(job["kind"], job["language"], job["line"], f"{job['job_id']}|{job['line']}")
    assert max(Counter(j["line"] for j in JOBS).values()) <= 2
    for change, why in ((lambda j: j.update(line="merci ktir ktir"), "not one of her approved"),
                        (lambda j: j["first"].update(reply="CLARIFY: aya mahal azdak?"), "not a real answer"),
                        (lambda j: j.update(reply="REPLY: Walaw!!"), "part 2's reply")):
        bad = json.loads(json.dumps(JOBS))
        change(bad[0])
        with pytest.raises(acks.AcksError, match=why):
            acks.check(bad)


def test_the_talk_sets_reactions_and_ma_fhemet_never_come_here(monkeypatch):
    for line in ("ok mnih", "ma fhemet"):
        monkeypatch.setattr(acks, "APPROVED", (*acks.APPROVED, ("thanks", "arabizi", line)))
        bad = json.loads(json.dumps(JOBS))
        bad[0].update(kind="thanks", language="arabizi", line=line)
        with pytest.raises(acks.AcksError, match="another set"):
            acks.check(bad)


def test_examples_hold_the_chat_and_none_leaks():
    out = acks.examples(JOBS)
    assert len(out) == 40
    for example, job in zip(out, JOBS):
        parts = read_prompt(example["messages"][0]["content"])
        assert parts.question == job["line"] and len(parts.history) == 1
        assert parts.history[0].reply == job["first"]["reply"]
        assert example["messages"][1]["content"] == job["reply"]
        assert example["labels"]["spec"].startswith("b5-") and example["labels"]["part"] == "acks"
    assert leaks(question_texts(), [j["line"] for j in JOBS]) == []
