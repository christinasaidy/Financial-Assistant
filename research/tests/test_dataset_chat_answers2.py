"""Batch 5 pre-flight set 14: the answer-step jobs (chat_answers2.py, approved 2026-11-24; agreed with the BUILDER).
The rules: an unrelated earlier question is about another thing; related ones are her reviewed chats; long results
are 30-150 rows, cut ones over 200. Do not change an expected value to make a test pass."""

import json
import re
from collections import Counter

import pytest

from research.dataset import answers, batch5, chat_answers2
from research.evaluation.ft5_leak import leaks
from research.evaluation.ft5_sets import question_texts

JOBS = [json.loads(line) for line in chat_answers2.JOBS_FILE.read_text(encoding="utf-8").splitlines()]


def test_the_jobs_file_is_the_jobs_with_the_builders_fields():
    assert chat_answers2.jobs() == JOBS
    assert Counter(j["kind"] for j in JOBS) == Counter(chat_answers2.COUNTS) + Counter(chat_answers2.SWAP)
    assert all(set(j) >= {"job_id", "user", "split", "language", "earlier", "question", "gold", "kind"} for j in JOBS)
    assert len({j["job_id"] for j in JOBS}) == len(JOBS)


def test_unrelated_earlier_questions_are_about_something_else():
    for job in (j for j in JOBS if j["kind"] == "unrelated"):
        assert job["earlier_names"] and not set(job["earlier_names"]) & chat_answers2._names_in(job["gold"])
        assert not any(n.lower() in job["question"].lower() for n in job["earlier_names"])
    bad = json.loads(json.dumps(JOBS))
    one = next(j for j in bad if j["kind"] == "unrelated")
    one["earlier_names"] = sorted(chat_answers2._names_in(one["gold"]))
    with pytest.raises(chat_answers2.ChatAnswersError, match="same thing"):
        chat_answers2.check(bad)


def test_long_and_cut_results_have_the_rows_they_need():
    for job in JOBS:
        if job["kind"] in ("long", "cut"):
            data = batch5.user_data(job["user"])
            name = job["spec"].split("/")[1]
            rows = len(data.bought(chat_answers2._period(name, data.today)))
            assert rows == job["expected_rows"]
            low, high = chat_answers2.LONG_ROWS if job["kind"] == "long" else (chat_answers2.CUT_ROWS + 1, 10**6)
            assert low <= rows <= high, job["job_id"]
            assert job["gold"].startswith("SELECT receipt_date, vendor, item_name") and "LIMIT" not in job["gold"]


def test_related_are_her_reviewed_chats_and_nothing_leaks():
    assert all(j["spec"].startswith("b5-cg-") and j["earlier"] for j in JOBS if j["kind"] == "related")
    assert leaks(question_texts(), [q for j in JOBS for q in (j["question"], *j["earlier"])]) == []


def test_the_swap_jobs_have_an_approved_answer_pattern_and_repeat_nothing():
    swap = [j for j in JOBS if j.get("swap")]
    assert Counter(j["kind"] for j in swap) == Counter(chat_answers2.SWAP)
    assert JOBS[: len(JOBS) - len(swap)] == [j for j in JOBS if not j.get("swap")]  # after the first jobs: no id moved
    first = {(j["user"], j["question"]) for j in JOBS if not j.get("swap")} | {j["spec"] for j in JOBS if not j.get("swap")}
    for job in swap:
        assert answers.layout(chat_answers2.columns_of(job["gold"])) in (  # her patterns, not the constant itself
            "total", "visits", "times", "top shop money", "top shop visits", "last time"), job["job_id"]
        assert (job["user"], job["question"]) not in first and job["spec"] not in first, job["job_id"]
    assert chat_answers2.columns_of("SELECT vendor, SUM(total_usd) AS total_spent_usd FROM receipts") == ("vendor", "total_spent_usd")


# --- the answers (write_answers) ---
ANSWERS = json.loads(chat_answers2.ANSWERS_FILE.read_text(encoding="utf-8"))
PREPARED = {j["job_id"]: j for j in map(json.loads, chat_answers2.PREPARED_FILE.read_text(encoding="utf-8").splitlines())}
ENGLISH_ONLY = {"you", "spent", "went", "bought", "the", "there", "are", "was", "were", "and", "about", "in", "total",
                "times", "once", "twice", "receipts", "cheaper", "shop", "your", "last", "time", "biggest", "lines"}
ARABIZI_ONLY = {"sarafet", "sarafte", "jebet", "jebte", "rehet", "rehte", "marra", "marrat", "martain", "kenet", "kan",
                "ya3ne", "ta2riban", "bel", "3al", "la", "w", "fi", "fatoura", "aktar", "shi", "el", "masruf", "ekher",
                "hal", "shaher", "jem3a", "hayda", "bas", "awal", "arkhas", "bi", "wa7de", "3endak", "3endik", "3ende",
                "fwatir", "fatourit", "mata3em", "mn", "men", "ekhed", "dafa3et", "dafa3te", "akalet", "akalte"}  # fmt: skip


def _words(text):
    return set(re.findall(r"[a-z0-9']+", text.lower()))


def test_an_answer_is_in_its_questions_language():
    assert len(ANSWERS) >= 160
    for job_id, text in ANSWERS.items():
        english, arabizi = len(_words(text) & ENGLISH_ONLY), len(_words(text) & ARABIZI_ONLY)
        if PREPARED[job_id]["language"] == "english":
            assert english > arabizi, (job_id, text)
        else:
            assert arabizi > english, (job_id, text)


def test_an_unrelated_answer_names_no_earlier_shop_or_item():
    for job_id, text in ANSWERS.items():
        job = PREPARED[job_id]
        if job["kind"] == "unrelated":
            assert not chat_answers2.earlier_named(job, text), job_id
    job = next(PREPARED[k] for k in ANSWERS if PREPARED[k]["kind"] == "unrelated" and PREPARED[k]["earlier_names"])
    assert chat_answers2.earlier_named(job, ANSWERS[job["job_id"]] + " " + job["earlier_names"][0])


def test_the_answers_regenerate_byte_for_byte_and_never_is_left_out(tmp_path):
    out, left = chat_answers2.write_answers(out_file=tmp_path / "answers.json")
    assert (tmp_path / "answers.json").read_bytes() == chat_answers2.ANSWERS_FILE.read_bytes()
    assert out == ANSWERS and "b5-ca2-t-196" not in out and left["no approved pattern (times)"] == 1
    assert not set(out) - {j["job_id"] for j in JOBS}  # every answer is one of the jobs'


def test_an_answer_naming_an_earlier_shop_is_left_out():
    from research.dataset import batch4, chat_gaps

    stored = {s.spec: s for ss in batch5.load_stored().values() for s in ss}
    chats = {j["job_id"]: j for j in chat_gaps.load_jobs()}
    catalogue = batch4.load_batch4_catalogue()
    job = next(PREPARED[k] for k, a in ANSWERS.items() if PREPARED[k]["kind"] == "unrelated"
               and PREPARED[k]["columns"] == ["vendor", "visits"])  # fmt: skip
    shop = job["rows"][0][0]
    assert shop.lower() not in job["question"].lower()
    text, why = chat_answers2.answer_for({**job, "earlier_names": [shop]}, stored, chats, catalogue)
    assert text is None and why == "names an earlier shop or item"
    assert chat_answers2.answer_for(job, stored, chats, catalogue)[0] == ANSWERS[job["job_id"]]
