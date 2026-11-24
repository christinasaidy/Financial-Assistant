"""Batch 5: the talk set's SQL, prepare and replay (talk_build.py; talk.py's plan and her reviewed lines, 2026-11-24).
The shapes are the batches' approved ones (T1, T3, T4, T5, T6, T8, T9, B11, M1 highest, M15 top day, the first
question again via batch5._target); a trend is one USD number a month (her Q1); her 4 "simpler" chats stay out. Do not
change an expected value to make a test pass. These tests read the saved jobs."""

import json
from collections import Counter
from datetime import date

from research.dataset import batch5, talk, talk_build as tb
from research.dataset import templates as t
from research.dataset.rerender import read_prompt
from research.dataset.users import gender_of

SAVED = [json.loads(line) for line in tb.JOBS_FILE.read_text(encoding="utf-8").splitlines()]
REVIEWED = tb.with_x(json.loads(talk.REVIEWED.read_text(encoding="utf-8")))
TODAY = date(2026, 11, 24)
THIS_MONTH = talk._period("this_month", TODAY).sql


def _rows(tmp_path):
    report = tb.replay(out_dir=tmp_path, held_out=())
    rows = [json.loads(x) for s in ("train", "validation")
            for x in (tmp_path / f"talk_{s}.jsonl").read_text(encoding="utf-8").splitlines()]  # fmt: skip
    return report, rows


def test_the_slots_get_the_approved_shapes():
    assert tb.target({"kind": "money total", "period": "this_month"}, TODAY) == t.money("receipts", "total", THIS_MONTH)
    assert tb.target({"kind": "money item", "item": "laban", "period": "this_month"}, TODAY) == t.money(
        "purchases", "line_total", "item_name = 'laban'", THIS_MONTH)  # fmt: skip
    assert tb.target({"kind": "categories", "period": "this_month"}, TODAY) == (
        "SELECT category, currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd FROM "
        f"category_spending WHERE {THIS_MONTH} GROUP BY category, currency ORDER BY total_spent_usd DESC")  # fmt: skip
    assert tb.target({"kind": "last time item", "item": "laban", "period": "none"}, TODAY) == (
        "SELECT MAX(receipt_date) AS last_time FROM purchases WHERE item_name = 'laban'")  # B11
    assert tb.target({"kind": "times shop", "shop": "Spinneys", "period": "this_month"}, TODAY) == (
        f"SELECT COUNT(DISTINCT receipt_id) AS visits FROM receipts WHERE vendor = 'Spinneys' AND {THIS_MONTH}")
    again = {"kind": "again", "period": "last_month", "view": "purchases", "measure": "money", "what": "item_name = 'x'"}
    assert tb.target(again, TODAY) == batch5._target("purchases", "money", "item_name = 'x'",
                                                     talk._period("last_month", TODAY).sql)  # fmt: skip
    per_month = tb.target({**again, "kind": "again per month", "period": "since_start_of_year"}, TODAY)
    assert per_month.startswith("SELECT date_trunc('month', receipt_date) AS month, SUM(line_total_usd) AS total_spent_usd")
    assert per_month.endswith("GROUP BY month ORDER BY month")  # one USD number a month (her Q1)
    year_ago = tb.target({"kind": "money total", "period": "this_month_last_year"}, TODAY)
    assert "date_trunc('month', CURRENT_DATE) - INTERVAL '1 year'" in year_ago
    assert tb.target({"kind": "top month", "period": "last_year"}, TODAY).endswith("ORDER BY total_spent_usd DESC LIMIT 1")
    assert tb.target({"kind": "time before", "item": "x", "period": "none"}, TODAY).endswith(
        "ORDER BY receipt_date DESC LIMIT 1 OFFSET 1")  # fmt: skip
    behind = {"kind": "receipts behind", "period": "this_month", "what": "vendor = 'Allo Taxi'"}
    assert tb.target(behind, TODAY) == ("SELECT receipt_date, vendor, currency, total FROM receipts WHERE vendor = "
                                        f"'Allo Taxi' AND {THIS_MONTH} ORDER BY receipt_date")  # fmt: skip


def test_every_chat_ran_and_simpler_stays_out():
    planned = json.loads(talk.PLAN_FILE.read_text(encoding="utf-8"))
    assert len(planned) == 353 and len(SAVED) == 349
    assert not any(j["situation"] == "simpler" for j in SAVED)
    for job in SAVED:
        for turn in job["turns"]:
            if turn["who"] == "new" and turn["kind"] == "sql":
                assert turn["reply"] == tb.target(turn["slot"], date.fromisoformat(job["today"]))
        assert tb._answered(job), job["job_id"]


def test_the_replay_gives_these_lines(tmp_path):
    report, rows = _rows(tmp_path)
    assert {s: sum(report[s].values()) for s in ("train", "validation")} == {"train": 322, "validation": 27}
    assert report["train"] == {"clarify": 29, "reply": 176, "sql": 117} and report["validation"] == {"reply": 18, "sql": 9}
    assert report["empty, left out"] == [] and report["left out until she decides"] == 4
    by_id = {j["job_id"]: j for j in SAVED}
    for row in rows:
        job = by_id[row["labels"]["spec"]]
        v = REVIEWED[job["job_id"]]
        parts = read_prompt(row["messages"][0]["content"])
        assert parts.question == v["lines"][-1] and len(parts.history) == len(job["turns"]) - 1
        last, reply = job["turns"][-1], row["messages"][1]["content"]
        if last["kind"] == "sql":
            assert reply == last["reply"]
        elif last["kind"] == "reply":
            assert reply == talk.reply_of(v["replies"][-1], v["language"])
        else:
            assert reply.startswith("CLARIFY")
        assert row["labels"]["split"] == job["split"] and f"The user is a {gender_of(job['user'])}" in row["messages"][0][
            "content"] or gender_of(job["user"]).value == "not given"  # fmt: skip
    assert Counter(r["labels"]["kind"] for r in rows)["sql"] == 126


def test_a_line_near_a_test_question_is_dropped(tmp_path):
    question = REVIEWED[SAVED[0]["job_id"]]["lines"][-1]
    report = tb.replay(out_dir=tmp_path, held_out=(question,))
    assert report["near test questions, dropped"] >= 1


def test_a_chat_whose_last_turn_has_no_answer_is_left_out():
    job = json.loads(json.dumps(next(j for j in SAVED if j["turns"][-1]["kind"] == "sql")))
    job["turns"][-1]["rows"] = 0
    found, empty = tb.examples([job], REVIEWED)
    assert found == [] and empty == [job["job_id"]]
