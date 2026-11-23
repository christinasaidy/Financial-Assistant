"""Batch 5: amounts in lira (lira.py), her rulings of 2026-11-23 ("bel lira" like "bel dollar", the receipts paid in
lira, "dont forget bl"); her review: all approved, ", bas li dafa3to bel lira" natural. Do not change an expected value
to make a test pass. These tests read the saved jobs."""

import json
import re

from research.dataset import lira
from research.dataset.answers_build import REJECTED
from research.dataset.rerender import read_prompt

JOBS = {j["job_id"]: j for j in map(json.loads, lira.JOBS_FILE.read_text(encoding="utf-8").splitlines())}


def _rows(tmp_path):
    report = lira.replay(out_dir=tmp_path)
    rows = [json.loads(x) for split in ("train", "validation")
            for x in (tmp_path / f"lira_{split}.jsonl").read_text(encoding="utf-8").splitlines()]  # fmt: skip
    return report, rows


def test_the_saved_jobs_give_these_lines_and_empty_answers_are_left_out(tmp_path):
    report, _ = _rows(tmp_path)
    assert report == {"train": {"LI1": 13, "LI2": 12, "LI3": 11}, "validation": {"LI1": 2, "LI2": 2},
                      "empty, left out": ["li2-23", "li3-31", "li3-34", "li3-35", "li3-36"]}  # fmt: skip


def test_a_dollar_line_changes_only_its_currency_word_and_sums_the_lbp_value():
    approved = lira._approved()  # several versions share a spec: the source is the one with the same wording
    for job in (j for j in JOBS.values() if j["kind"] == "LI1"):
        said = re.sub(r"(bel|bl) (lira|LBP|lebnene)", "X", job["question"], count=1)
        source = next(a for a in approved if a["spec"] == job["from"] and lira._DOLLAR.sub("X", a["question"], count=1) == said)
        assert job["sql"] == source["sql"].replace("SUM(total_usd) AS total_spent_usd", "SUM(total_lbp) AS total_spent_lbp")


def test_in_lira_sums_the_lbp_value_and_paid_in_lira_keeps_only_lbp_receipts():
    for job in JOBS.values():
        if job["kind"] == "LI2":
            assert job["sql"].startswith("SELECT SUM(total_lbp) AS total_spent_lbp FROM receipts WHERE ")
        if job["kind"] == "LI3":
            assert job["question"].endswith(", bas li dafa3to bel lira")
            assert job["sql"].startswith("SELECT SUM(total) AS total_spent FROM receipts WHERE currency = 'LBP' AND ")


def test_her_spellings_are_all_used_bl_included_and_no_rejected_spelling():
    questions = [j["question"] for j in JOBS.values()]
    for word in ("bel lira", "bl lira", "bel LBP", "bel lebnene"):
        assert any(word in q for q in questions), word
    for q in questions:
        assert not any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", q, re.IGNORECASE) for w in REJECTED), q


def test_a_line_reads_back_with_its_users_names_and_day(tmp_path):
    _, rows = _rows(tmp_path)
    row = rows[0]
    job = JOBS[row["labels"]["spec"]]
    parts = read_prompt(row["messages"][0]["content"])
    assert parts.question == job["question"] and parts.today.isoformat() == job["today"]
    assert "total_lbp" in row["messages"][0]["content"]  # the prompt lists the LBP columns
