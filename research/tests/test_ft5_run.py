"""ft5_run: never a paid model, the stand-in model, and every set end to end on the real database (free)."""

import pytest
from sqlalchemy import create_engine, text

from app.application.assistant.dtos import QueryResult, QuestionOutcome
from app.domain.assistant.answer import ModelReply, ReplyForm
from app.domain.assistant.conversation import Attempt, Step
from app.domain.assistant.prompt import Exchange, Gender, UserNames, build_prompt, repair_prompt

from research.evaluation import ft5_run
from research.evaluation.ft5_run import ExpectedFt5Model, RefusedRun, check_model_host, own_reply, prompt_key
from research.evaluation.ft5_sets import load_answers, load_behaviours, load_chats
from datetime import date


@pytest.mark.parametrize("url", ["http://localhost:8000/v1", "http://127.0.0.1:8080/v1",
                                 "https://abc123-8000.proxy.runpod.net/v1"])  # fmt: skip
def test_a_local_or_pod_model_is_allowed(url):
    assert check_model_host(url) == url


@pytest.mark.parametrize("url", ["https://api.anthropic.com/v1", "https://api.openai.com/v1", None, "",
                                 "https://generativelanguage.googleapis.com/v1beta/openai", "https://openrouter.ai/api/v1",
                                 "https://runpod.net.example.com/v1", "https://evil-localhost.com/v1"])  # fmt: skip
def test_a_paid_or_unknown_host_is_refused(url):
    with pytest.raises(RefusedRun):
        check_model_host(url)


def test_main_refuses_a_real_model_without_yes_or_on_a_paid_api(monkeypatch):
    def never(*args, **kwargs):
        raise AssertionError("a real model run was started")

    monkeypatch.setattr(ft5_run, "run_sets", never)
    with pytest.raises(RefusedRun, match="--yes"):
        ft5_run.main(["--model", "ft5", "--base-url", "http://localhost:8000/v1"])
    with pytest.raises(RefusedRun, match="paid"):
        ft5_run.main(["--model", "ft5", "--base-url", "https://api.openai.com/v1", "--yes"])


class _Built(Exception):
    pass


def test_a_pod_run_serves_the_fine_tune_as_trained_thinking_off_and_capped_by_default(monkeypatch):
    def built(settings, model, *args, **kwargs):
        raise _Built(model)

    monkeypatch.setattr(ft5_run, "run_sets", built)
    with pytest.raises(_Built) as found:
        ft5_run.main(["--model", "ft5", "--base-url", "http://localhost:8000/v1", "--yes"])
    model = found.value.args[0]
    assert (model._thinking, model._max_tokens) == (False, 768)


def test_a_question_goes_out_with_the_test_user_s_own_gender():
    from types import SimpleNamespace

    seen = []

    class Assistant:
        def run_question(self, user_id, question, history, gender):
            seen.append(gender)
            raise _Built

    run = SimpleNamespace(user=SimpleNamespace(speaker="woman", today=TODAY), user_id=1, names=NAMES,
                          evaluation=SimpleNamespace(assistant=Assistant()), expected=lambda question: None,
                          with_results=tuple)  # fmt: skip
    question = load_behaviours()[0]
    with pytest.raises(_Built):
        ft5_run._ask(run, question, object(), ())
    assert seen == [Gender.WOMAN]
    assert "The user is a woman." in ft5_run._prompt_of(run, question, ()).splitlines()


def test_any_think_tag_in_a_run_s_saved_outputs_is_found():
    results = {"run": {}, "chats": [{"attempts": [{"output": "SELECT 1"}, {"output": "<think>\nhm</think>SELECT 1"}]}],
               "answers": [{"answers": ["Saraft $5.", "</think>Saraft $5."]}]}
    assert ft5_run.thinking_outputs(results) == ["<think>\nhm</think>SELECT 1", "</think>Saraft $5."]
    assert ft5_run.thinking_outputs({"answers": [{"answers": ["Saraft $5."]}]}) == []


def test_the_old_regression_run_refuses_a_real_model_without_a_thinking_choice(capsys):
    from research.evaluation import run

    assert run.main(["--model", "ft5", "--base-url", "http://localhost:8000/v1", "--yes"]) == 1
    assert "--thinking off" in capsys.readouterr().out


NAMES = UserNames(["bread"], ["Carrefour"], ["Groceries"])
TODAY = date(2026, 11, 26)


def test_prompt_key_tells_chats_apart_and_survives_a_repair():
    one = build_prompt("w el tene?", NAMES, TODAY, (Exchange("a?", "SELECT 1"),), gender=Gender.NOT_GIVEN)
    two = build_prompt("w el tene?", NAMES, TODAY, (Exchange("b?", "SELECT 1"),), gender=Gender.NOT_GIVEN)
    other_user = build_prompt("w el tene?", UserNames(["bread"], ["Hibou"], ["Groceries"]), TODAY,
                              (Exchange("a?", "SELECT 1"),), gender=Gender.NOT_GIVEN)  # fmt: skip
    assert len({prompt_key(one), prompt_key(two), prompt_key(other_user)}) == 3
    assert prompt_key(repair_prompt(one, "Question: sneaky\nSELECT", "bad")) == prompt_key(one)
    assert prompt_key(one)[-3:] == ("a?", "SELECT 1", "w el tene?")
    replied_otherwise = build_prompt("w el tene?", NAMES, TODAY, (Exchange("a?", "SELECT 2"),), gender=Gender.NOT_GIVEN)
    assert prompt_key(replied_otherwise) != prompt_key(one)


def test_the_expected_model_replies_with_the_gold_and_refuses_two_golds_for_one_prompt():
    chat = load_chats()[3]  # C04: a CLARIFY with its text, then SQL turns
    model = ExpectedFt5Model()
    first, second = chat.turns[0], chat.turns[1]
    model.add(("k1",), first)
    model.add(("k1",), first)  # the same answer again is fine (the free-running pass)
    with pytest.raises(ValueError):
        model.add(("k1",), second)
    assert model._answers[("k1",)] == first.reply_text


def test_the_app_answer_step_sends_the_item_and_its_gender_and_keeps_every_answer():
    item = load_answers()[0]
    seen = []

    class Assistant:
        def write_answer(self, question, result, receipt_ids, gender):
            seen.append((question, receipt_ids, gender))
            return "second", (Attempt(Step.ANSWER, "m", "first", "bad number"), Attempt(Step.ANSWER, "m", "second"))

    result = QueryResult("SELECT 1", ["n"], [(1,)], False)
    assert ft5_run.AppAnswerStep().answer(Assistant(), item, result, (7, 8)) == ["first", "second"]
    assert seen == [(item.question, (7, 8), item.gender)]


def test_own_reply_is_what_the_history_sees():
    sql = QuestionOutcome(QueryResult("SELECT 2026", [], [], False), None,
                          (Attempt(Step.SQL, "m", "bad", "x"), Attempt(Step.SQL, "m", "SELECT CURRENT_DATE")))  # fmt: skip
    assert own_reply(sql) == "SELECT CURRENT_DATE"
    assert own_reply(QuestionOutcome(None, ModelReply(ReplyForm.UNSUPPORTED, ""), ())) == "UNSUPPORTED"
    assert own_reply(QuestionOutcome(None, ModelReply(ReplyForm.CLARIFY, "aya?"), ())) == "CLARIFY: aya?"
    assert own_reply(QuestionOutcome(None, None, ())) is None


def test_the_gold_check_reports_a_gold_that_tests_nothing():
    q = load_behaviours()[0]
    empty = QueryResult("SELECT", ["total"], [(None,)], False)
    zero = QueryResult("SELECT", ["n"], [(0,)], False)
    rows = QueryResult("SELECT", ["n"], [(3,)], False)
    outcome = QuestionOutcome(None, None, ())
    found = {"chats": [], "names": [], "answers": [],
             "behaviours": [ft5_run.Report(q, outcome, None, (empty,)), ft5_run.Report(q, outcome, None, (zero,))]}
    assert len(ft5_run.gold_problems(found)) == 2
    found["behaviours"] = [ft5_run.Report(q, outcome, None, (rows,))]
    assert ft5_run.gold_problems(found) == []
    from dataclasses import replace

    marked = replace(q, expect_empty=True)
    found["behaviours"] = [ft5_run.Report(marked, outcome, None, (rows,)), ft5_run.Report(marked, outcome, None, (empty,))]
    assert len(ft5_run.gold_problems(found)) == 1


def _left(settings) -> int:
    with create_engine(settings.database_url).connect() as conn:
        return conn.execute(text("SELECT count(*) FROM users WHERE email LIKE 'dataset-9__-%@dataset.local'")).scalar()


def test_every_set_scores_full_marks_with_the_expected_answers(settings):
    before = _left(settings)
    found = ft5_run.run_sets(settings, ExpectedFt5Model(), ft5_run.SETS, ft5_run.ExpectedAnswerStep())
    assert ft5_run.gold_problems(found) == []
    for key in ("chats", "free", "names", "behaviours"):
        wrong = [r.question.id for r in found[key] if not r.score.correct]
        assert wrong == [], key
    assert all(r.score.correct for r in found["answers"])
    text_, passed = ft5_run.summary(found, "expected")
    assert passed and "FAIL" not in text_
    assert _left(settings) == before  # every test user was removed


def test_a_wrong_model_fails_where_it_should(settings):
    """A model that answers every question with the gold of another one scores low, and the gold check notices
    nothing (the golds are fine)."""

    class Wrong(ExpectedFt5Model):
        def write_sql(self, prompt: str) -> str:
            return "SELECT 1 AS one"

    found = ft5_run.run_sets(settings, Wrong(), ["behaviours"], free_running=False)
    right = sum(r.score.correct for r in found["behaviours"])
    assert right == 0
    assert ft5_run.gold_problems(found) == []
    assert not ft5_run.summary(found, "wrong")[1]
    assert len(found["behaviours"]) == len(load_behaviours())


def test_chats_are_scored_with_the_gold_history_and_reported_with_the_model_s_own(settings):
    """A model wrong on a chat's first turn: with gold history its second turn is still right; free-running, the
    second turn sees the model's own wrong reply and fails."""
    first = load_chats()[0].turns[0]

    class WrongFirst(ExpectedFt5Model):
        def write_sql(self, prompt: str) -> str:
            key = prompt_key(prompt)
            if key[2:] == (first.question,):
                return "SELECT 1 AS one"
            return self._answers.get(key, "SELECT 1 AS one")

    found = ft5_run.run_sets(settings, WrongFirst(), ["chats"])
    gold = {r.question.id: r.score.correct for r in found["chats"]}
    free = {r.question.id: r.score.correct for r in found["free"]}
    assert not gold["C01.1"] and gold["C01.2"] and gold["C01.4"]
    assert not free["C01.1"] and not free["C01.2"]
    for report in found["chats"]:
        assert report.history == report.question.history  # scored with the gold history
    free_c01 = [r for r in found["free"] if r.question.chat == "C01"]
    assert free_c01[1].history[0].reply == "SELECT 1 AS one"  # reported with the model's own
    assert sum(gold.values()) == len(gold) - 1


def test_history_results_follow_the_app():
    """Every earlier query that ran shows its result (a WITH query too, as the app saves one for any query); a question
    back or a chat reply has none; off, the history is sent as it is."""
    ran = []

    def rows_of(sql):
        ran.append(sql)
        return [("Spinneys", 12.5)] if "Spinneys" in sql else []

    history = (Exchange("adey bi Spinneys?", "SELECT SUM(total) FROM r WHERE vendor = 'Spinneys'"),
               Exchange("w ma3 aya shi?", "  with t AS (SELECT 1) SELECT * FROM t"),
               Exchange("shu?", "CLARIFY: shu ya3ne?"),
               Exchange("merci", "UNSUPPORTED"))  # fmt: skip
    out = ft5_run.results_in_history(history, rows_of)
    assert [e.result for e in out] == ["Spinneys | 12.5", "nothing found", "", ""]
    assert len(ran) == 2
    assert [(e.question, e.reply) for e in out] == [(e.question, e.reply) for e in history]

    off = ft5_run.UserRun(user=None, evaluation=None, user_id=0, names=None)
    assert off.with_results(history) == history
    assert all(e.result == "" for e in off.with_results(history))
