"""Results in a training line's chat history (research/dataset/history_results.py), as the app shows them with
ASSISTANT_HISTORY_RESULTS on (2026-12-04)."""

from datetime import date
from decimal import Decimal

import pytest

from app.domain.assistant.prompt import Exchange, Gender, UserNames, build_prompt, history_result
from research.dataset import history_results as h

NAMES = UserNames(items=["fuel"], vendors=["Medco"], categories=["Transport"])
TODAY = date(2026, 11, 20)


def row(history, question="wow", gold="REPLY: Badak nshuf el tafasil?", kind="reply", user=7):
    prompt = build_prompt(question, NAMES, TODAY, [Exchange(q, r) for q, r in history], gender=Gender.WOMAN)
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": gold}],
            "labels": {"kind": kind, "user": user}}


def fake(results):
    seen = []

    def run(user, sql, today):
        seen.append((user, sql, today))
        return results.get(sql)

    return run, seen


def test_each_sql_reply_gets_its_result_exactly_as_the_app_would_show_it():
    old = row([("benzine hal shaher?", "SELECT 84"), ("hi", "REPLY: Ahla!"), ("w Medco?", "SELECT 9")])
    run, seen = fake({"SELECT 84": "USD | 84.00 | 84.00", "SELECT 9": "nothing found"})
    new, counts = h.with_results(old, run)
    app = build_prompt("wow", NAMES, TODAY, [Exchange("benzine hal shaher?", "SELECT 84", result="USD | 84.00 | 84.00"),
                                             Exchange("hi", "REPLY: Ahla!"),
                                             Exchange("w Medco?", "SELECT 9", result="nothing found")],
                       gender=Gender.WOMAN)  # fmt: skip
    assert new["messages"][0]["content"] == app
    assert new["messages"][1] == old["messages"][1]  # the gold never changes
    assert seen == [(7, "SELECT 84", TODAY), (7, "SELECT 9", TODAY)]  # replies are never run
    assert counts == {"results": 2}


def test_a_line_whose_shops_the_mix_renamed_runs_with_the_seeded_names_and_shows_its_own():
    old = row([("where?", "SELECT vendor FROM receipts WHERE vendor = 'Boutique Akl'")])
    old["labels"]["shop_swap"] = {"Pull and Bear": "Boutique Akl"}
    run, seen = fake({"SELECT vendor FROM receipts WHERE vendor = 'Pull and Bear'": "Pull and Bear | USD | 5"})
    new, _ = h.with_results(old, run)
    assert "Reply: SELECT vendor FROM receipts WHERE vendor = 'Boutique Akl'\nResult: Boutique Akl | USD | 5" in (
        new["messages"][0]["content"])
    assert "Pull and Bear" not in new["messages"][0]["content"]


def test_a_query_that_cannot_run_gets_no_line_and_is_counted():
    new, counts = h.with_results(row([("benzine?", "SELECT broken")]), fake({})[0])
    assert "Result:" not in new["messages"][0]["content"] and counts == {"could not run": 1}


def test_lines_with_no_history_and_answer_lines_are_left_alone():
    plain = row([])
    assert h.with_results(plain, fake({})[0])[0] is plain
    answer = row([("benzine?", "SELECT 84")], kind="answer")
    assert h.with_results(answer, fake({"SELECT 84": "x"})[0])[0] is answer


def test_like_the_app_the_oldest_exchanges_go_when_the_results_pass_the_character_cap(monkeypatch):
    monkeypatch.setattr(h, "MAX_CHARACTERS", 60)
    new, counts = h.with_results(row([("a" * 10, "SELECT 1"), ("b" * 10, "SELECT 2")]),
                                 fake({"SELECT 1": "R" * 20, "SELECT 2": "R" * 20})[0])  # fmt: skip
    assert "a" * 10 not in new["messages"][0]["content"] and "Result: " + "R" * 20 in new["messages"][0]["content"]
    assert counts["oldest exchange dropped"] == 1


def test_a_history_that_is_not_question_reply_pairs_is_refused():
    broken = row([("benzine?", "SELECT 84")])
    broken["messages"][0]["content"] = broken["messages"][0]["content"].replace("Reply: SELECT 84", "Reply: SELECT 84\nx")
    with pytest.raises(h.UnreadableHistory):
        h.with_results(broken, fake({})[0])


def test_the_result_line_is_the_apps():
    assert h.result_line([("USD", Decimal("84"), Decimal("84"))]) == history_result([("USD", Decimal("84"), Decimal("84"))])
    assert h.result_line([(None, None)]) == "nothing found"
