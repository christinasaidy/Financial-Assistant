"""Batch 5 pre-flight set 15: new users with short lists (short_lists.py, approved 2026-11-24). The rules: a question
about something on the user's lists gets its SQL, about something not on them the stored can't-find question back;
users 61 (nothing) and 65 (no items) are "none-yet". Do not change an expected value to make a test pass."""

import json
from collections import Counter

import pytest

from research.dataset import short_lists, users
from research.evaluation.ft5_leak import leaks
from research.evaluation.ft5_sets import question_texts

LINES = json.loads(short_lists.LINES_FILE.read_text(encoding="utf-8"))
JOBS = [json.loads(line) for line in short_lists.JOBS_FILE.read_text(encoding="utf-8").splitlines()]
OWN = {n: short_lists.lists(n) for n in users.SHORT_USERS}


def test_the_jobs_file_is_the_lines_jobs_80_over_the_8_users():
    assert short_lists.jobs(LINES) == JOBS
    assert len(JOBS) == 80 and len({j["job_id"] for j in JOBS}) == 80
    assert {j["user"] for j in JOBS} == set(users.SHORT_USERS)
    assert all(j["split"] == users.SHORT_USERS[j["user"]][0] for j in JOBS)
    assert set(JOBS[0]) >= {"job_id", "user", "split", "language", "question", "gold", "kind"}  # the BUILDER's fields
    kinds = Counter(j["kind"] for j in JOBS)
    assert kinds["sql"] >= 45 and kinds["cant-find"] >= 15 and kinds["none-yet"] >= 6


def test_on_the_lists_sql_off_them_the_cant_find_question():
    for job in JOBS:
        own = OWN[job["user"]]
        if job["asks"] in ("shop total", "shop visits", "cant shop"):
            assert (job["name"] in own["shops"]) == (job["asks"] != "cant shop"), job["job_id"]
        if job["asks"] in ("item total", "cant item"):
            assert (job["name"] in own["items"]) == (job["asks"] != "cant item"), job["job_id"]
        if job["asks"].startswith("cant"):
            assert job["gold"].startswith("CLARIFY: ") and ("I can't find" in job["gold"]) == (job["language"] == "english")
        else:
            assert job["gold"].startswith("SELECT") and ("receipt_date" in job["gold"]) == (job["period"] != "none")
    assert not OWN[61]["items"] and not OWN[61]["shops"] and not OWN[65]["items"] and OWN[65]["shops"]
    for job in JOBS:
        if job["user"] in (61, 65) and job["asks"] == "cant item" or job["user"] == 61:
            assert job["kind"] == "none-yet", job["job_id"]


def test_a_line_that_breaks_a_rule_is_refused():
    for change, why in ((lambda x: x.update(kind="item total", name="tawouk"), "not on the user's items"),
                        (lambda x: x.update(kind="cant item", name="bread"), "is on the user's items"),
                        (lambda x: x.update(question="aday sarafet 3al shi?"), "does not say"),
                        (lambda x: x.update(question=x["question"] + " fik tshra7a abssat"), "abssat")):
        bad = json.loads(json.dumps(LINES))
        first = next(x for x in bad if x["user"] == 60 and x["kind"] == "item total")
        change(first)
        with pytest.raises(short_lists.ShortListsError, match=why):
            short_lists.jobs(bad)


def test_languages_and_no_leak():
    languages = Counter(j["language"] for j in JOBS)
    assert languages["arabizi"] >= 40 and languages["mixed"] >= 8 and languages["english"] >= 16
    assert leaks(question_texts(), [j["question"] for j in JOBS]) == []
