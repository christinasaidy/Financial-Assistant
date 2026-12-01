"""Batch 5 pre-flight set 10: no period named, so all receipts (no_period.py, approved 2026-11-24). The rules: a first
message with no time word at all; every name is the user's own; the gold has no date filter. Do not change an
expected value to make a test pass. These tests read the saved plan and lines."""

import json
from collections import Counter

import pytest

from research.dataset import batch5, no_period
from research.evaluation.ft5_leak import leaks
from research.evaluation.ft5_sets import question_texts

JOBS = json.loads(no_period.PLAN_FILE.read_text(encoding="utf-8"))
BY_ID = {j["job_id"]: j for j in JOBS}
VERSIONS = json.loads(no_period.VERSIONS_FILE.read_text(encoding="utf-8"))


def test_the_saved_plan_is_the_plan_80_jobs_20_per_kind():
    assert no_period.plan() == JOBS
    assert len(JOBS) == 80 and len({j["job_id"] for j in JOBS}) == 80
    assert Counter((j["split"], j["kind"]) for j in JOBS) == Counter(
        {(s, k): n for s, n in no_period.COUNTS.items() for k in no_period.KINDS})  # fmt: skip
    assert all(j["user"] in (batch5.TRAIN if j["split"] == "train" else batch5.VALIDATION) for j in JOBS)


def test_every_name_is_the_users_own_and_the_gold_has_no_date_filter():
    for job in JOBS:
        data = batch5.user_data(job["user"])
        own = {"shop total": data.shops, "shop visits": data.shops, "category total": data.categories,
               "item total": data.items}[job["kind"]]  # fmt: skip
        assert job["name"] in own, job["job_id"]
        assert "receipt_date" not in job["reply"] and "CURRENT_DATE" not in job["reply"], job["job_id"]
        where = {"shop total": "FROM receipts WHERE vendor = ", "shop visits": "FROM receipts WHERE vendor = ",
                 "category total": "FROM category_spending WHERE category = ",
                 "item total": "FROM purchases WHERE item_name = "}[job["kind"]]  # fmt: skip
        assert where in job["reply"], job["job_id"]
    assert all("COUNT(DISTINCT receipt_id) AS visits" in j["reply"] for j in JOBS if j["kind"] == "shop visits")
    assert all("SUM(" in j["reply"] for j in JOBS if j["kind"] != "shop visits")


def test_every_line_names_its_thing_and_no_time_at_all():
    no_period.check_versions(JOBS, VERSIONS)
    some = next(iter(VERSIONS))
    for bad_line, why in ((VERSIONS[some]["line"].rstrip("?") + " hal shaher?", "time word"),
                          (VERSIONS[some]["line"] + " lately", "time word"),
                          (VERSIONS[some]["line"].rstrip("?") + " hal fatra?", "time word"),
                          (VERSIONS[some]["line"].rstrip("?") + ", fik tshra7a abssat?", "abssat")):
        bad = json.loads(json.dumps(VERSIONS))
        bad[some]["line"] = bad_line
        with pytest.raises(no_period.NoPeriodError, match=why):
            no_period.check_versions(JOBS, bad)
    bad = json.loads(json.dumps(VERSIONS))
    bad[some]["says"] = "something else"
    with pytest.raises(no_period.NoPeriodError, match="does not say"):
        no_period.check_versions(JOBS, bad)


def test_languages_review_sample_and_no_leak():
    languages = Counter(v["language"] for v in VERSIONS.values())
    assert languages["arabizi"] >= 40 and languages["mixed"] >= 8 and languages["english"] >= 20
    text = no_period.review(JOBS, VERSIONS)
    assert all(text.count(f"`{j['job_id']}`") == 1 for j in JOBS)
    assert f"## Flagged ({sum(not v['confident'] for v in VERSIONS.values())})" in text
    sample = no_period.sample30(JOBS, VERSIONS)
    assert sample == no_period.sample30(JOBS, VERSIONS) and sample.count("\n- `") == 30
    assert leaks(question_texts(), [v["line"] for v in VERSIONS.values()]) == []


def test_no_category_that_is_not_one():
    for number in (*batch5.TRAIN, *batch5.VALIDATION):
        assert not set(no_period.NOT_CATEGORIES) & set(no_period._options("category total", batch5.user_data(number)))
