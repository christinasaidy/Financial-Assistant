"""Batch 5 pre-flight set 16: rare behaviours topped up the reask way (rare.py, approved 2026-11-24). The rules: her
approved lines word for word, on other users of the same split and gender; no shop or item named; the bills clause
rebuilt for the new user; the pharmacy question back only where the two pharmacies are the same; chats only where her
reviewed chat means the same. Do not change an expected value to make a test pass."""

import json
from collections import Counter

import pytest

from research.dataset import chat_gaps, rare, reask
from research.dataset.pharmacies import BOTH
from research.dataset.users import gender_of
from research.dataset.words import users
from research.evaluation.ft5_leak import leaks
from research.evaluation.ft5_sets import question_texts

JOBS = json.loads(rare.PLAN_FILE.read_text(encoding="utf-8"))
DATA = {n: d for n, _, d in users()}


def test_the_saved_plan_is_the_plan():
    assert rare.plan() == JOBS
    rare.check(JOBS)
    assert set(Counter(j["behaviour"] for j in JOBS)) == set(rare.TOPUP)
    assert max(Counter((j["from_spec"], j["question"]) for j in JOBS).values()) <= rare.PER_LINE


def test_moved_to_another_user_of_the_same_gender_with_its_own_bills_clause():
    for job in JOBS:
        assert job["user"] != job["from_user"] and gender_of(job["user"]) == gender_of(job["from_user"])
        assert rare.behaviour(job["target"]) == job["behaviour"]
        assert not reask._NAMED.search(reask._BILLS.sub("", job["target"]).replace(reask._BOTH_PHARMACIES, "")) or (
            job["behaviour"] == "pharmacy rule")  # fmt: skip
        if job["behaviour"] == "pharmacy rule":
            assert reask._pharmacies(DATA[job["user"]].shops) == list(BOTH) and job["target"] in rare.PHARMACY_BACK
    bad = json.loads(json.dumps(JOBS))
    other = next(n for n in DATA if gender_of(n) != gender_of(bad[0]["from_user"]))
    bad[0]["user"] = other
    with pytest.raises(rare.RareError, match="gender"):
        rare.check(bad)
    bad = json.loads(json.dumps(JOBS))
    bad[0]["target"] = "SELECT COUNT(*) AS receipt_count FROM receipts"
    with pytest.raises(rare.RareError, match="target is not"):
        rare.check(bad)


def test_chats_copy_only_her_reviewed_chat_that_means_the_same():
    approved = {j["job_id"]: j for j in chat_gaps.load_jobs()}
    for chat in rare.plan_chats():
        source = approved[chat["versions_from"]]
        assert chat["kind"] == source["kind"] and chat["turns"][-1]["say"] == source["turns"][-1]["say"]
        assert chat["turns"][0]["spec"] not in {j["turns"][0]["spec"] for j in approved.values()}


def test_no_leak():
    assert leaks(question_texts(), [j["question"] for j in JOBS]) == []
