"""The ft14 must-pass list: its parts, the verdict, and the check that the list is right about ft13."""

import json
from types import SimpleNamespace

import pytest

from research.evaluation import must_pass as m


def _line(part, ident="H001", set_name="her_chats"):
    return {"set": set_name, "id": ident, "question": "q", "part": part, "why": "w"}


def test_the_list_file_parses_and_names_known_sets_only():
    lines = m.load_list()
    known = {"her_chats", "her_untested", "her_answers", *m.FT5_SETS}
    assert {x["set"] for x in lines} <= known
    assert all(x["why"] and x["question"] for x in lines)
    assert {x["part"] for x in lines} == set(m.PARTS)


def test_a_line_listed_twice_or_in_an_unknown_part_is_refused(tmp_path):
    path = tmp_path / "list.json"
    path.write_text(json.dumps({"lines": [_line("keep"), _line("fix")]}), encoding="utf-8")
    with pytest.raises(ValueError, match="twice"):
        m.load_list(path)
    path.write_text(json.dumps({"lines": [_line("maybe")]}), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown part"):
        m.load_list(path)


def test_the_verdict_fails_on_a_missed_keep_line_and_ignores_fix_and_report_misses():
    lines = [_line("keep", "H001"), _line("fix", "H002"), _line("report", "H003")]
    all_right = {("her_chats", "H001"): True, ("her_chats", "H002"): False, ("her_chats", "H003"): False}
    assert m.report(m.judge(lines, all_right), "x")[1] is True
    assert m.report(m.judge(lines, {**all_right, ("her_chats", "H001"): False}), "x")[1] is False
    assert m.report(m.judge(lines, {k: v for k, v in all_right.items() if k[1] != "H001"}), "x")[1] is False  # no verdict


def test_the_same_id_in_two_sets_is_two_lines():
    lines = [_line("keep", "H003", "her_chats"), _line("fix", "H003", "her_answers")]
    judged = m.judge(lines, {("her_chats", "H003"): True, ("her_answers", "H003"): False})
    assert [ok for _, ok in judged["keep"]] == [True] and [ok for _, ok in judged["fix"]] == [False]


def test_the_ft13_check_finds_a_wrong_keep_line_and_a_right_fix_line_but_not_a_lost_turn():
    lines = [_line("keep", "H001"), _line("keep", "H002"), _line("fix", "H003"), _line("report", "H004")]
    found = {("her_chats", "H001"): False, ("her_chats", "H003"): True, ("her_chats", "H004"): False}
    problems = m.check_list_on_ft13(m.judge(lines, found))
    assert problems == ["keep line wrong on ft13: her_chats:H001", "fix line right on ft13: her_chats:H003"]
    assert m.unscored(m.judge(lines, found)) == ["her_chats:H002"]


def test_the_replay_model_gives_each_question_its_saved_reply():
    model = m.ReplayModel({"H001": "SELECT 1", "H002": None})
    model.add(("k1",), SimpleNamespace(id="H001"))
    model.add(("k2",), SimpleNamespace(id="H002"))
    assert model._answers == {("k1",): "SELECT 1", ("k2",): "UNSUPPORTED"}


def _saved_answer(text, **changes):
    entry = {"id": "A06", "answers": [text], "correct": False, "missing": ["marra wa7de|mara wa7de|1 marra"],
             "wrong_gender": [], "language_ok": True, "numbers_first_try": True}
    return entry | changes


A06_FIX = {"A06": {"marra wa7de|mara wa7de|1 marra": ("marra we7de", "marra wehde")}}


def test_a_saved_answer_is_right_with_an_added_spelling_only_if_nothing_else_was_wrong():
    assert m.answer_right_now(_saved_answer("Akalte aand Sushi Co marra we7de hal shaher."), A06_FIX)
    assert not m.answer_right_now(_saved_answer("Akalte aand Sushi Co martein hal shaher."), A06_FIX)
    assert not m.answer_right_now(_saved_answer("Akalt marra we7de.", wrong_gender=["akalt"]), A06_FIX)
    assert not m.answer_right_now(_saved_answer("Akalte marra we7de.", numbers_first_try=False), A06_FIX)
    assert not m.answer_right_now(_saved_answer("Akalte marra we7de.", missing=["marra wa7de|mara wa7de|1 marra",
                                                                                "Sushi Co"]), A06_FIX)  # fmt: skip
    assert not m.answer_right_now(_saved_answer("Akalte marra we7de."), {})  # no fix: the saved verdict stands
    assert m.answer_right_now(_saved_answer("x", correct=True), {})


def test_her_saved_answers_are_checked_again_with_the_set_as_it_is_now(tmp_path):
    set_file, result_file = tmp_path / "set.json", tmp_path / "result.json"
    set_file.write_text(json.dumps({"turns": [
        {"n": 11, "answer": {"must": ["awal|first"]}}, {"n": 12, "answer": {"must_not": ["concert"]}},
        {"n": 13, "answer": {}}]}), encoding="utf-8")  # fmt: skip
    result_file.write_text(json.dumps([
        {"id": "H011", "answer": "El awal el concert, ba3do el jeans.", "right": False, "why": "says 'concert'"},
        {"id": "H012", "answer": "El concert w el jeans.", "right": True, "why": ""},
        {"id": "H013", "answer": "", "right": False, "why": "failed: ModelUnavailable"}]), encoding="utf-8")
    assert m.her_answer_verdicts(result_file, set_file) == {"H011": True, "H012": False, "H013": False}
