"""Batch 5 pre-flight sets 15 (short_lists_build.py) and 14 (chat_answers2_build.py), 2026-11-24: the lead's rules
(user 61's empty totals kept; an empty answer otherwise left out; long 30-150 rows; cut = the app's 200-row cut;
prompts under 8,192 tokens at 3.5 characters a token) and the WRITER's answer rules. Do not change an expected value
to make a test pass. These tests read the prepared files."""

import json
from collections import Counter

import pytest

from research.dataset import chat_answers2_build as ca2, short_lists_build as sl
from research.dataset.rerender import read_prompt
from research.dataset.users import SHORT_USERS

SL = sl.load(sl.PREPARED)
CA2 = ca2.load(ca2.PREPARED)


def test_set_15_lines(tmp_path):
    report = sl.replay(out_dir=tmp_path, held_out=())
    assert report["train"] == {"SL-cant-find": 14, "SL-none-yet": 7, "SL-sql": 41}
    assert report["validation"] == {"SL-cant-find": 5, "SL-sql": 13}
    assert report["empty, left out"] == [] and report["kept although empty (user 61)"] == ["b5-sl-t-48", "b5-sl-t-49"]
    rows = [json.loads(x) for s in ("train", "validation")
            for x in (tmp_path / f"short_lists_{s}.jsonl").read_text(encoding="utf-8").splitlines()]  # fmt: skip
    by_id = {j["job_id"]: j for j in SL}
    for row in rows:
        job = by_id[row["labels"]["spec"]]
        parts = read_prompt(row["messages"][0]["content"])
        assert parts.question == job["question"] and row["messages"][1]["content"] == job["gold"]
        assert list(parts.names.items) == job["names"]["items"] and SHORT_USERS[job["user"]][0] == row["labels"]["split"]
    assert sl.replay(out_dir=tmp_path)["near test questions, dropped"] == 1  # ft5_leak's rule: only t-52, a test question (the lead fixed skeleton: sushi is not shay)


def test_set_15_empty_answers_out_but_user_61s_totals_kept():
    job = next(j for j in SL if j["gold"].startswith("SELECT") and j["user"] != 61)
    assert not sl.kept({**job, "rows": 0}) and sl.kept(job)
    total_61 = next(j for j in SL if j["user"] == 61 and j["gold"].startswith("SELECT"))
    assert total_61["rows"] == 0 and sl.kept(total_61)


def test_set_14_prepared():
    assert len(CA2) == 216 and [j["job_id"] for j in CA2 if j.get("empty")] == ["b5-ca2-t-1", "b5-ca2-t-61"]
    assert sum(1 for j in CA2 if j.get("swap")) == 50  # the WRITER's 50 replacement jobs (2026-11-24)
    for job in (j for j in CA2 if not j.get("empty")):
        assert job["refused"] is None and job["prompt_tokens"] <= 8192
        assert job["prompt_tokens"] == round(len(job["prompt"]) / 3.5)
        head = "Earlier questions in this chat (the question below may follow on from them; name what it is about):\n"
        assert head + "".join(f"- {q}\n" for q in job["earlier"]) + f"Question: {job['question']}\n" in job["prompt"]
        if job["kind"] == "long":
            assert 30 <= len(job["rows"]) <= 150 and len(job["rows"]) == job["expected_rows"] and not job["truncated"]
        if job["kind"] == "cut":
            assert job["truncated"] and len(job["rows"]) == 200 and job["expected_rows"] > 200
            assert "The result was cut off: only the first 200 rows are shown." in job["prompt"]
    assert Counter(j["kind"] for j in CA2) == {"unrelated": 132, "related": 68, "long": 12, "cut": 4}


def test_set_14_refusals():
    long = next(j for j in CA2 if j["kind"] == "long")
    assert ca2.refusal({**long, "rows": long["rows"][:29]}) and ca2.refusal({**long, "rows": long["rows"] * 6})
    cut = next(j for j in CA2 if j["kind"] == "cut")
    assert ca2.refusal({**cut, "truncated": False}) and ca2.refusal({**long, "truncated": True})
    assert ca2.refusal({**long, "prompt_tokens": 8193}) and ca2.refusal(long) is None


def test_set_14_answer_rules(tmp_path):
    unrelated = next(j for j in CA2 if j["kind"] == "unrelated" and j.get("earlier_names") and not j.get("empty")
                     and not any(n.lower() in j["question"].lower() for n in j["earlier_names"]))  # fmt: skip
    name = unrelated["earlier_names"][0]
    assert any("unrelated" in p for p in ca2.answer_problems(unrelated, f"{name}, w bas."))
    long = next(j for j in CA2 if j["kind"] == "long")
    assert any("3 sentences" in p for p in ca2.answer_problems(long, "A. B. C. D."))
    cut = next(j for j in CA2 if j["kind"] == "cut")
    assert any("cut off" in p for p in ca2.answer_problems(cut, "Ktir ghrad."))
    assert not any("cut off" in p for p in ca2.answer_problems(cut, "The list was cut off."))
    good = {j["job_id"]: "W bas." for j in CA2 if j["kind"] == "related"}
    (tmp_path / "a.json").write_text(json.dumps(good), encoding="utf-8")
    report = ca2.replay(answers_file=tmp_path / "a.json", out_dir=tmp_path)
    assert report["left out"] == {"empty": 2, "no answer": 146} and sum(sum(v.values()) for k, v in report.items()
                                                                        if k != "left out") == 68  # fmt: skip
    (tmp_path / "b.json").write_text(json.dumps({cut["job_id"]: "Ktir ghrad."}), encoding="utf-8")
    with pytest.raises(ValueError):
        ca2.replay(answers_file=tmp_path / "b.json", out_dir=tmp_path)


def test_set_14_a_refused_job_is_left_out(tmp_path):
    jobs = [dict(j) for j in CA2]
    related = next(j for j in jobs if j["kind"] == "related")
    related["refused"] = "long: 12 rows, not 30-150"
    (tmp_path / "p.jsonl").write_text("".join(json.dumps(j) + "\n" for j in jobs), encoding="utf-8")
    (tmp_path / "a.json").write_text(json.dumps({related["job_id"]: "W bas."}), encoding="utf-8")
    report = ca2.replay(prepared_file=tmp_path / "p.jsonl", answers_file=tmp_path / "a.json", out_dir=tmp_path)
    assert report["left out"]["refused"] == 1 and report["left out"]["no answer"] == 213


def test_the_copy_rule_is_ft5_leaks_not_the_template():  # the lead's correction, 2026-11-24
    from research.dataset import test_copies

    assert test_copies.copies("How much did I spend this month?", ("How much did I spend this month?",))
    assert test_copies.copies("aadatan aday bsrof bel shaher?", ("3adatan aday bsrof bel shaher",))  # spelling only
    run = "adde sarafet 3al khebez hal shaher bel majmou3"  # 8 words in a row (leaks), not the same skeleton
    assert test_copies.copies(f"bala ma t2elle kam marra, {run}", (f"{run} w 3al ka3ke?",))
    assert not test_copies.copies("aday sarafet el shaher li mara2?", ("aday sarafit el shaher li ata3",))
    assert not test_copies.copies("How much did I spend on coffee?", ("How much did I spend in October?",))
    assert not test_copies.copies("How much did I spend this week?", ("How much did I spend this month?",))


def test_set_14_answer_in_the_questions_language(tmp_path):  # the lead's rule (2026-11-24), ft5_scoring's judge
    assert ca2.language_problem("english", "Sarafte 555,000 LBP w $19.80 3al bira hal shaher.")
    assert ca2.language_problem("arabizi", "You spent $19.80 on beer and the total was $26.00.")
    assert ca2.language_problem("mixed", "You spent $19.80 on beer and the total was $26.00.")
    assert not ca2.language_problem("english", "You spent $19.80 on beer this month.")
    assert not ca2.language_problem("arabizi", "Sarafte $19.80 3al bira hal shaher.")
    assert not ca2.language_problem("mixed", "Sarafte $19.80 3al bira hal shaher.")
    assert not ca2.language_problem("english", "$4.50 at Malak el Tawouk.")  # too few markers to tell: passes
    job = next(j for j in CA2 if j["kind"] == "related" and j["language"] == "english" and not j.get("empty"))
    (tmp_path / "a.json").write_text(json.dumps({job["job_id"]: "Sarafte hal shaher kel shi ken ma3 bira, ya3ne ta2riban."}),
                                     encoding="utf-8")  # fmt: skip
    with pytest.raises(ValueError, match="english question"):
        ca2.replay(answers_file=tmp_path / "a.json", out_dir=tmp_path)
