"""Old comparison answers given the rows the app gives in USD (research/dataset/usd_answers.py, 2026-12-10)."""

import json

import pytest

from research.dataset import ft11_mix as m
from research.dataset import usd_answers as u

# Training line b4-43-18 (user 43) as it was: the rows split by currency, the answer says al kamal is cheaper.
OLD = "\n".join([
    "Write the answer ...", "", "Today: 2026-06-24", "The user's gender is not given.", "Question: aya brand t7ine arkhasle?",
    "Period: all receipts", "Result columns: brand | currency | purchase_count | average_price_per_100",
    "Row: al kamal | USD | 1 | 0.73", "Row: al wadi | USD | 1 | 0.75", "Row: al kamal | LBP | 1 | 77777.78",
    "Number of receipts used: 3", "", "Answer:",
])
NEW_BLOCK = ["Result columns: brand | purchase_count | average_price_per_100_usd", "Row: al wadi | 1 | 0.75",
             "Row: al kamal | 2 | 0.80", "Number of receipts used: 3"]
OLD_ANSWER = "Al kamal, bel dollar: $0.73 la kel 100 g, w al wadi $0.75. Fi kamen al kamal b 77,778 LBP la kel 100 g."
NEW_ANSWER = "Al wadi: $0.75 la kel 100 g, w al kamal $0.80."


def test_only_the_result_block_changes():
    new = u.with_result(OLD, NEW_BLOCK)
    assert u.result_block(new) == NEW_BLOCK
    rest = [line for line in OLD.split("\n") if not line.startswith(u._RESULT)]
    assert [line for line in new.split("\n") if not line.startswith(u._RESULT)] == rest


@pytest.fixture
def recorded(tmp_path, monkeypatch):
    line = {"split": "train", "spec": "b4-43-18", "user": 43, "gender": "not given", "question": "aya brand t7ine arkhasle?",
            "answer": OLD_ANSWER, "prompt": OLD, "sql": "SELECT ...", "sql_swap": {}, "shop_swap": {},
            "new_prompt": u.with_result(OLD, NEW_BLOCK)}
    same = {**line, "spec": "5-1", "answer": "Al wadi: $0.75.", "question": "wen?"}
    monkeypatch.setattr(u, "INPUTS", tmp_path / "inputs.json")
    monkeypatch.setattr(u, "WRITTEN", tmp_path / "answers.json")
    u.INPUTS.write_text(json.dumps([line, same]), encoding="utf-8")
    u.WRITTEN.write_text(json.dumps({u.key(line): NEW_ANSWER, u.key(same): same["answer"]}), encoding="utf-8")
    return line, same


def test_a_redrafted_answer_waits_for_her_review_and_an_unchanged_one_does_not(recorded, monkeypatch):
    line, same = recorded
    monkeypatch.setattr(u, "REVIEWED_BY_HER", False)
    assert set(u.replacements()) == {("train", "5-1", "wen?", "Al wadi: $0.75.")}
    monkeypatch.setattr(u, "REVIEWED_BY_HER", True)
    assert u.replacements()[("train", "b4-43-18", line["question"], OLD_ANSWER)] == (line["new_prompt"], NEW_ANSWER)


def test_the_mix_takes_the_new_rows_and_answer_and_stops_on_a_line_it_cannot_find(recorded, monkeypatch):
    line, _ = recorded
    monkeypatch.setattr(u, "REVIEWED_BY_HER", True)
    row = {"messages": [{"role": "user", "content": OLD}, {"role": "assistant", "content": OLD_ANSWER}],
           "labels": {"spec": "b4-43-18"}}
    with pytest.raises(m.MixError, match="match no line"):  # the unchanged line 5-1 is not in this mix
        m.in_dollars_answers([row], "train")
    monkeypatch.setattr(u, "replacements", lambda: {("train", "b4-43-18", line["question"], OLD_ANSWER):
                                                    (line["new_prompt"], NEW_ANSWER)})
    (out,), used = m.in_dollars_answers([row], "train")
    assert used == 1
    assert out["messages"][-1]["content"] == NEW_ANSWER
    assert "average_price_per_100_usd" in out["messages"][0]["content"]
    assert out["labels"]["prices_in_dollars"] is True


def test_a_redraft_with_a_number_not_in_the_new_rows_stops_the_mix(recorded, monkeypatch):
    line, _ = recorded
    row = {"messages": [{"role": "user", "content": OLD}, {"role": "assistant", "content": OLD_ANSWER}],
           "labels": {"spec": "b4-43-18"}}
    monkeypatch.setattr(u, "replacements", lambda: {("train", "b4-43-18", line["question"], OLD_ANSWER):
                                                    (line["new_prompt"], "Al kamal: $0.73.")})  # the old number
    with pytest.raises(m.MixError, match="not in the prompt"):
        m.in_dollars_answers([row], "train")
