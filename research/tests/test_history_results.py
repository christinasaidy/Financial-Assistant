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


def test_ties_are_settled_so_every_build_shows_the_same_rows():
    from research.dataset.history_results import settled

    sql = "SELECT 'items' AS part, receipt_date, item_name FROM purchases ORDER BY part, receipt_date"
    columns = ["part", "receipt_date", "item_name"]
    one = [("items", "2026-02-17", "salad"), ("items", "2026-02-17", "crepe"), ("items", "2026-04-17", "donut")]
    other = [one[1], one[0], one[2]]  # the same day's two lines the other way round, as another run gave them
    assert settled(sql, columns, one) == settled(sql, columns, other) == [one[1], one[0], one[2]]
    # the sort itself is the database's: only equal keys are reordered
    later_first = [("items", "2026-04-17", "a"), ("items", "2026-02-17", "z")]
    assert settled(sql.replace("receipt_date", "receipt_date DESC", 1).replace(
        "ORDER BY part, receipt_date", "ORDER BY part, receipt_date DESC"), columns, later_first) == later_first
    # a key that is not a result column, or a LIMIT, leaves the rows as they came
    hidden = "SELECT item_name FROM purchases ORDER BY receipt_date"
    assert settled(hidden, ["item_name"], [("z",), ("a",)]) == [("z",), ("a",)]
    limited = sql + " LIMIT 2"
    assert settled(limited, columns, other[:2]) == other[:2]
    # no ORDER BY: every row is a tie
    assert settled("SELECT vendor, COUNT(*) FROM receipts GROUP BY vendor", ["vendor", "count"],
                   [("b", 1), ("a", 2)]) == [("a", 2), ("b", 1)]
    # an ordered expression found by its SELECT expression's alias
    agg = "SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM receipts GROUP BY vendor ORDER BY COUNT(DISTINCT receipt_id) DESC"
    assert settled(agg, ["vendor", "visits"], [("z", 2), ("a", 2), ("m", 1)]) == [("a", 2), ("z", 2), ("m", 1)]


def test_a_union_s_ties_are_settled_by_its_own_order_by():
    from research.dataset.history_results import settled

    sql = ("SELECT 'items' AS part, receipt_date, item_name, line_total FROM purchases UNION ALL SELECT 'total' AS part, "
           "NULL, NULL, SUM(line_total) FROM purchases ORDER BY part, receipt_date")
    columns = ["part", "receipt_date", "item_name", "line_total"]
    one = [("items", "2027-03-05", "iced coffee", 6.35), ("items", "2027-03-05", "crepe", 7.75), ("total", None, None, 14.1)]
    other = [one[1], one[0], one[2]]
    assert settled(sql, columns, one) == settled(sql, columns, other) == [one[1], one[0], one[2]]
