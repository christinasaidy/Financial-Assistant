"""Batch 5 plan item A6: questions naming a year, and teshreen alone (named_years.py), her answers of 2026-11-23: a
year alone is the whole calendar year; a month with a year is that month of that year even when not the most recent;
her year forms, "bi" never "fi"; "mn 2025" = since 1 January; no future year; teshreen alone asked back like kanoun.
Do not change an expected value to make a test pass. These tests read the saved jobs."""

import json
import re
from collections import Counter
from datetime import date

from research.dataset import named_years as ny
from research.dataset.genders import TESHREEN
from research.dataset.users import gender_of
from research.dataset.words import users

JOBS = [json.loads(line) for line in ny.JOBS_FILE.read_text(encoding="utf-8").splitlines()]
DATA = {n: d for n, _, d in users()}
SPLITS = {n: s for n, s, _ in users()}


def test_the_lines_and_their_users():
    assert Counter((j["kind"], j["split"]) for j in JOBS) == {("Y1", "train"): 29, ("Y1", "validation"): 1,
                                                              ("Y2", "train"): 23, ("Y2", "validation"): 2,
                                                              ("Y3", "train"): 5, ("C4t", "train"): 6,
                                                              ("C4t", "validation"): 1}  # fmt: skip
    for job in JOBS:
        assert SPLITS[job["user"]] == job["split"]
        assert job["target"] is None or job["rows"], job["job_id"]  # every query has an answer
        assert not re.search(r"(?<!\w)fi (\d|kanoun|teshreen)", job["question"])  # "bi", never "fi"
    assert max(Counter(j["user"] for j in JOBS).values()) <= 3


def test_a_month_with_a_year_is_that_month_of_that_year():
    y1 = [j for j in JOBS if j["kind"] == "Y1"]
    for job in y1:
        year = job["year"]
        assert str(year) in job["question"] and year <= date.fromisoformat(job["today"]).year
        found = re.search(r"receipt_date >= '(\d{4})-(\d\d)-01' AND receipt_date < '(\d{4})-(\d\d)-01'", job["target"])
        assert found and int(found.group(1)) == year
        recent = date.fromisoformat(job["today"]).year - (int(found.group(2)) > date.fromisoformat(job["today"]).month)
        assert job["most_recent"] == (year == recent)
    assert sum(not j["most_recent"] for j in y1) == 20  # 2 in 3 name a year that is not the most recent


def test_a_year_alone_is_its_calendar_year_and_mn_a_year_is_since_its_first_day():
    for job in (j for j in JOBS if j["kind"] == "Y2"):
        year = job["year"]
        assert f"receipt_date >= '{year}-01-01' AND receipt_date < '{year + 1}-01-01'" in job["target"]
        assert re.search(rf"(?<!\d)({year}|'{str(year)[2:]}|{str(year)[2:]})(?!\d)", job["question"])
        assert "CURRENT_DATE" not in job["target"] and year <= DATA[job["user"]].today.year
    for job in (j for j in JOBS if j["kind"] == "Y3"):
        assert f"receipt_date >= '{job['year']}-01-01'" in job["target"]
        assert f"{'since' if job['language'] == 'english' else 'mn'} {job['year']}" in job["question"]
    forms = Counter(re.sub(r"\d{2,4}", "Y", m.group(0)) for j in JOBS if j["kind"] == "Y2" and j["language"] != "english"
                    for m in [re.search(r"(bi |b |sene |sint |senet |el )?'?\d{2,4}", j["question"])] if m)  # fmt: skip
    assert len(forms) >= 6  # her forms in turn


def test_teshreen_alone_is_her_kanoun_question_back():
    for job in (j for j in JOBS if j["kind"] == "C4t"):
        assert job["reply"] == TESHREEN.man and job["target"] is None
        assert job["question"] == re.sub(r"(?<!\w)kanoun(?!\w)", "teshreen", job["from_question"])
        assert gender_of(job["user"]) is not None
    assert all(j["reply"] == TESHREEN.man for j in ny.plan() if j["kind"] == "C4t")  # the code as it is now


def test_replay_reads_her_reviewed_lines(tmp_path):
    reviewed = {j["job_id"]: j["question"] for j in JOBS[:-1]}
    (tmp_path / "r.json").write_text(json.dumps(reviewed), encoding="utf-8")
    leak = JOBS[0]["question"]
    report = ny.replay(tmp_path / "r.json", out_dir=tmp_path, leak_tests=(leak,))
    assert report["left out"] == {"not approved": 1, "leaks a test question or a rejected spelling": 1}
    rows = [json.loads(x) for s in ("train", "validation")
            for x in (tmp_path / f"named_years_{s}.jsonl").read_text(encoding="utf-8").splitlines()]  # fmt: skip
    assert len(rows) == len(JOBS) - 2
    by_id = {j["job_id"]: j for j in JOBS}
    for row in rows:
        job = by_id[row["labels"]["spec"]]
        assert row["messages"][1]["content"] == (job["target"] or TESHREEN.man)
        assert row["labels"]["kind"] == ("clarify" if job["kind"] == "C4t" else "sql")


def test_an_empty_answer_is_left_out(tmp_path):
    jobs = [dict(j) for j in JOBS]
    first_sql = next(j for j in jobs if j["target"])
    first_sql["rows"] = 0
    (tmp_path / "jobs.jsonl").write_text("".join(json.dumps(j) + "\n" for j in jobs), encoding="utf-8")
    (tmp_path / "r.json").write_text(json.dumps({j["job_id"]: j["question"] for j in jobs}), encoding="utf-8")
    report = ny.replay(tmp_path / "r.json", jobs_file=tmp_path / "jobs.jsonl", out_dir=tmp_path, leak_tests=())
    assert report["left out"] == {"empty answer": 1}
