"""Batch 5: the answer step's examples for the new kinds (new_kinds_answers.py), her answers of 2026-11-23 to
answer_decisions.md (Q1 one USD number a month, Q2 percent and amounts, Q3 top 3 shares, Q4 Eh / La2, Q6 Arabizi day
names, Q7 a price history's dates, Q8 "15 shaghle" never shaghlet, Q11 written after her question review). The good
answers here are her approved shapes; do not change an expected value to make a test pass. These tests read the
saved jobs."""

import json

import pytest

from research.dataset import new_kinds, new_kinds_answers as na

JOBS = [json.loads(line) for line in na.JOBS_FILE.read_text(encoding="utf-8").splitlines()]
REVIEWED = json.loads(new_kinds.REVIEWED.read_text(encoding="utf-8"))


def _job(kind, columns, rows, language="arabizi", gender="woman"):
    allowed = sorted({str(c) for r in rows for c in r if str(c).replace(".", "").isdigit()} | {"1", "2", "3", str(len(rows))})
    return {"answer_id": "x", "kind": kind, "language": language, "gender": gender, "columns": columns, "rows": rows,
            "allowed": allowed}


def test_one_answer_job_per_new_kind_job_on_one_of_its_reviewed_questions():
    kinds = {j["job_id"]: j for j in new_kinds.plan()}
    assert [j["job_id"] for j in JOBS] == list(kinds)  # all 209 have an answer to write (a "no" included)
    leak_tests = new_kinds.ft5_questions()
    for job in JOBS:
        approved = {v["question"]: v["language"] for v in new_kinds.kept_versions(REVIEWED[job["job_id"]])}
        assert approved[job["question"]] == job["language"]
        assert not new_kinds.test_leaks(job["question"], leak_tests)
        assert job["user"] == kinds[job["job_id"]]["user"] and job["split"] == kinds[job["job_id"]]["split"]
    english = sum(1 for j in JOBS if j["language"] == "english")
    assert 0.28 <= english / len(JOBS) <= 0.36
    assert sum(1 for j in JOBS if j["kind"].endswith(" no")) == 6


def test_the_prompt_is_the_apps_answer_prompt_for_the_result():
    for job in JOBS:
        prompt = job["prompt"]
        assert f"Question: {job['question']}\n" in prompt and f"Today: {job['today']}" in prompt
        assert "Result columns: " + " | ".join(job["columns"]) in prompt
        assert prompt.endswith("Answer:") or prompt.rstrip().endswith("Answer:")
    trend = [j for j in JOBS if j["kind"] == "M1 trend"]
    assert trend and all(j["columns"] == ["month", "total_spent_usd"] for j in trend)  # one USD number a month (Q1)


def test_her_yes_no_rule():
    no = _job("M7 item no", ["times", "last_date"], [[0, None]], gender="not given")
    assert not na.kind_problems(no, "La2, ma fi wala fatoura fiha tissues hal jem3a.")
    assert na.kind_problems(no, "Ma fi wala fatoura fiha tissues hal jem3a.")
    yes = _job("M7 shop yes", ["visits", "last_date"], [[1, "2026-09-22"]], gender="not given")
    assert not na.kind_problems(yes, "Eh, marra wa7de ekher jemaa: 22 September 2026, 3and Charcutier Aoun.")
    assert na.kind_problems(yes, "La2, marra wa7de ekher jemaa.")


def test_the_right_name_first_and_every_name_given():
    every = _job("M4 every", ["category", "share_percent"], [["Groceries", "32.0"], ["Utilities", "28.8"],
                                                             ["Shopping", "14.9"], ["Transport", "10.8"]])  # fmt: skip
    good = "Ekher shaher, 32% men masroufik ra7o 3al Groceries, ba3da Utilities (28.8%) w Shopping (14.9%)."
    assert not na.kind_problems(every, good)
    assert na.kind_problems(every, "Utilities (28.8%), ba3da Groceries (32%) w Shopping (14.9%).")
    assert na.kind_problems(every, "Groceries 32%, ba3da Utilities (28.8%).")  # the top 3 (Q3)
    two = _job("M5", ["vendor", "currency", "total_spent", "total_spent_usd"], [["Fitness Lab", "USD", "35.95", "35.95"],
                                                                               ["Kadri", "USD", "8.85", "8.85"]])  # fmt: skip
    assert not na.kind_problems(two, "Ekher shaher: $35.95 la Fitness Lab w $8.85 la Kadri.")
    assert na.kind_problems(two, "Ekher shaher: $35.95 la Fitness Lab.")
    where = _job("M9", ["vendor", "times"], [["Hawa Chicken", 13], ["Burger King", 6]])
    assert not na.kind_problems(where, "Aktar shi men Hawa Chicken: 13 marrat, ba3da Burger King 6 marrat.")
    assert na.kind_problems(where, "Burger King 6 marrat w Hawa Chicken 13 marrat.")


def test_arabizi_day_names_her_shaghle_and_a_price_historys_dates():
    day = _job("M8 day", ["weekday", "total_spent_usd", "days"], [["Thursday", "208.15", 6], ["Wednesday", "152.72", 6]])
    assert na.kind_problems(day, "Aktar yom: Thursday (ta2riban $208.15).")
    assert not na.kind_problems(day, "Aktar yom: el khamis (ta2riban $208.15), ba3da el erb3a ($152.72).")
    assert not na.kind_problems({**day, "language": "english"}, "Thursday is your top day: about $208.15.")
    once = _job("M13 items", ["item_name", "receipt_date", "vendor"], [["toy", "2025-12-23", "ABC"]] * 15)
    assert not na.kind_problems(once, "15 shaghle jebta marra wa7de bas, men benon toy.")
    assert na.kind_problems(once, "15 shaghlet jebta marra wa7de bas, men benon toy.")
    history = _job("M10 history", ["receipt_date", "vendor", "currency", "price"],
                   [["2025-10-18", "Coop", "USD", "7.10"], ["2026-09-12", "Coop", "USD", "6.60"]])  # fmt: skip
    assert not na.kind_problems(history, "$7.10 bi 18 October 2025 (Coop), w $6.60 bi 12 September 2026 (Coop).")
    assert na.kind_problems(history, "$7.10 bi 18 October 2025 (Coop).")


def test_her_review_file_and_replay(tmp_path):
    job = next(j for j in JOBS if j["kind"] == "M7 item no")
    text = "La2, ma fi wala fatoura fiha " + job["question"].split()[0] + "."
    written = {job["answer_id"]: {"answer": text, "confident": True}}
    page = na.review(written, JOBS)
    flagged = page.split("## The rest")[0]
    assert flagged.count("no answer written") == len(JOBS) - 1
    (tmp_path / "reviewed.json").write_text(json.dumps({job["answer_id"]: text}), encoding="utf-8")
    assert not na.answer_problems(job, text)
    report = na.replay(tmp_path / "reviewed.json", out_dir=tmp_path)
    assert report[job["split"]] == 1 and report["left out"] == {"not reviewed": len(JOBS) - 1}
    row = json.loads((tmp_path / f"new_kinds_answers_{job['split']}.jsonl").read_text(encoding="utf-8"))
    assert row["messages"] == [{"role": "user", "content": job["prompt"]}, {"role": "assistant", "content": text}]
    assert row["labels"]["template"] == "ANSWER" and row["labels"]["result"] == "M7 item no"


def test_replay_refuses_a_failing_answer(tmp_path):
    job = next(j for j in JOBS if j["kind"] == "M7 item no")
    (tmp_path / "reviewed.json").write_text(json.dumps({job["answer_id"]: "Eh, 7 marrat."}), encoding="utf-8")
    with pytest.raises(ValueError):
        na.replay(tmp_path / "reviewed.json", out_dir=tmp_path)


def test_the_stored_answers_checks_run_too():  # numbers only from the result, gender words, ... (answers_build)
    job = next(j for j in JOBS if j["kind"] == "M7 item no")
    assert not na.kind_problems(job, "La2, 7 marrat.")
    assert any("number" in p.lower() or "7" in p for p in na.answer_problems(job, "La2, 7 marrat."))
