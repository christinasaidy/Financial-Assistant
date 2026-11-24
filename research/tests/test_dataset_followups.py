"""Batch 5 pre-flight set 13: the length shortcut (followups.py, approved 2026-11-24; her forms, new_phrases.md). The
rules: long follow-ups (6+ words) take the earlier turn's pieces; short questions (5 words or fewer) name their own
subject and take nothing from the chat. Do not change an expected value to make a test pass."""

import json
from collections import Counter

import pytest

from research.dataset import batch5, chat_gaps, followups
from research.evaluation.ft5_leak import leaks
from research.evaluation.ft5_sets import question_texts

JOBS = json.loads(followups.PLAN_FILE.read_text(encoding="utf-8"))
STORED = {s.spec: s for ss in batch5.load_stored().values() for s in ss}
HER_ARABIZI = ("nafs el shi bas ", "ok w adesh sarafet honik ", "ok w hayda bas li jebton mn ", "w hayda aktar aw a2al mn ",
               "w kam marra rehet honik kamen, msh bas adey sarafet?", "w adde sarafet honik bel majmou3 ",
               "ekher fatoura emta?", "kam fatoura 3ende bel majmou3?", "aktar ma7al bedfa3 3endo?",
               "aktar mahal def3a eendo?", "aktar mahal defe3 eendo?", "aktar category def3a aalaya?")  # fmt: skip


def test_the_saved_plan_is_the_plan_100_long_60_short():
    assert followups.plan() == JOBS
    assert Counter(j["kind"] for j in JOBS) == Counter(followups.COUNTS)
    assert Counter(j["role"] for j in JOBS) == {"dependent": 100, "independent": 60}


def test_long_ones_need_the_chat_short_ones_do_not():
    for job in JOBS:
        words = len(job["line"].split())
        first = STORED[job["first"]["spec"]]
        if job["role"] == "dependent":
            assert words > 5, job["job_id"]
            if job["kind"] in ("period", "measure", "compare"):
                assert first.what in job["reply"], job["job_id"]  # the earlier turn's shop or item
            if job["kind"] == "period":
                assert job["reply"] == batch5._target(first.view, batch5._measure(first), first.what,
                                                      chat_gaps._period(job["slot"]["period"], batch5.user_data(job["user"]).today).sql)
            if job["kind"] == "filter":
                assert f"vendor = '{job['slot']['shop']}'" in job["reply"].replace("''", "'") and job["slot"]["shop"] in job["line"]
        else:
            assert words <= 5 and not any(n in job["reply"] for n in ("vendor = ", "item_name = ")), job["job_id"]
    bad = json.loads(json.dumps(JOBS))
    next(j for j in bad if j["role"] == "dependent")["line"] = "w el shaher el madi?"
    with pytest.raises(followups.FollowupsError, match="5 words or fewer"):
        followups.check(bad)
    bad = json.loads(json.dumps(JOBS))
    short = next(j for j in bad if j["role"] == "independent")
    short["reply"] = short["reply"].replace("FROM receipts", "FROM receipts WHERE vendor = 'Spinneys'", 1)
    with pytest.raises(followups.FollowupsError, match="takes nothing"):
        followups.check(bad)


def test_arabizi_lines_are_her_forms_and_mixed_ones_are_flagged():
    for job in JOBS:
        if job["language"] == "arabizi":
            assert job["line"].startswith(HER_ARABIZI) or job["line"] in HER_ARABIZI, job["line"]
        assert "top shop hal" not in job["line"] and "aktar category kel" not in job["line"]  # her 19 deleted, 18 changed
    text = followups.review(JOBS)
    assert text.count("⚠") == sum(1 for j in JOBS if j["language"] == "mixed")


def test_no_leak():
    assert leaks(question_texts(), [j["line"] for j in JOBS]) == []
