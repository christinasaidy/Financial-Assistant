import json

import pytest



ft13_answers = None  # imported by the fixture below, inside ft6_restored: it registers builders in ft6_chats and
# imports the later batches, which rebind ft6_chats' functions (conftest.ft6_chats_restored)


@pytest.fixture(scope="module", autouse=True)
def _module(ft6_restored):
    global ft13_answers
    from research.dataset import ft13_answers as module  # noqa: PLC0415

    ft13_answers = module
    yield


def _job(ident, passed, last):
    return {"id": ident, "passed": passed, "turns": [{"gold_reply": "REPLY: Ahla!"}, {"gold_reply": last}]}


def test_items_are_the_passed_chats_that_end_in_a_query_in_file_order(tmp_path):
    first, second = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    first.write_text("".join(json.dumps(j) + "\n" for j in (
        _job("q-1", True, "SELECT 1"), _job("q-2", False, "SELECT 1"), _job("q-3", True, "REPLY: Tamem"))),
        encoding="utf-8")  # fmt: skip
    second.write_text("".join(json.dumps(j) + "\n" for j in (
        _job("q-4", True, "WITH lines AS (SELECT 1) SELECT * FROM lines"), _job("q-5", True, "CLARIFY: shu?"))),
        encoding="utf-8")  # fmt: skip
    assert ft13_answers.items((first, second), tmp_path / "none.json") == ("q-1", "q-4")


def test_chats_already_recorded_keep_their_place_and_a_new_one_joins_at_the_end(tmp_path):
    jobs = tmp_path / "a.jsonl"
    jobs.write_text("".join(json.dumps(_job(i, True, "SELECT 1")) + "\n" for i in ("q-1", "q-2", "q-3", "q-4")),
                    encoding="utf-8")  # fmt: skip
    recorded = tmp_path / "inputs.json"
    recorded.write_text(json.dumps([{"id": "q-3"}, {"id": "q-1"}, {"id": "q-gone"}, {"id": "q-4"}]), encoding="utf-8")
    assert ft13_answers.items((jobs,), recorded) == ("q-3", "q-1", "q-4", "q-2")
    assert ft13_answers.items((jobs,), tmp_path / "none.json") == ("q-1", "q-2", "q-3", "q-4")


def test_a_recorded_prompt_is_the_same_with_its_rows_in_another_order_but_not_with_other_rows():
    from research.dataset.ft11_answers import same_prompt  # noqa: PLC0415

    recorded = "Question: aday?\nRow: LBP | 2620000 | 29.27\nRow: USD | 88.65 | 88.65\n\nAnswer:"
    assert same_prompt(recorded, recorded)
    assert same_prompt("Question: aday?\nRow: USD | 88.65 | 88.65\nRow: LBP | 2620000 | 29.27\n\nAnswer:", recorded)
    assert not same_prompt("Question: aday?\nRow: USD | 88.65 | 88.65\nRow: LBP | 2620000 | 30.00\n\nAnswer:", recorded)
    assert not same_prompt("Question: adesh?\nRow: USD | 88.65 | 88.65\nRow: LBP | 2620000 | 29.27\n\nAnswer:", recorded)
    assert not same_prompt(recorded, None)
