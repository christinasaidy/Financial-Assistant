"""Fine-tune 5 is scored with the prompt it was trained on (research/evaluation/ft5_prompt.py, 2026-11-30)."""

from datetime import date
from types import SimpleNamespace

import pytest

from app.domain.assistant.prompt import Exchange, Gender, UserNames, build_prompt, repair_prompt

from research.evaluation import ft5_run
from research.evaluation.ft5_prompt import (
    ADVICE_BEFORE,
    ADVICE_NOW,
    CURRENT_RULE,
    FT5_RULE,
    Ft5PromptModel,
    NotTheCurrentPrompt,
    ft5_prompt,
)

NAMES = UserNames(items=["laban", "terea"], vendors=["Spinneys"], categories=["Groceries"], brands=["terea", "almarai"])
TODAY = date(2026, 11, 3)


def current(history=()):
    return build_prompt("aday sarafet 3al terea?", NAMES, TODAY, history, gender=Gender.MAN)


def test_the_ft5_prompt_is_the_current_one_without_the_brands_line_and_with_the_two_old_rules():
    prompt = current()
    expected = (prompt.replace('\nThe user\'s brands: "terea", "almarai"', "", 1).replace(CURRENT_RULE, FT5_RULE, 1)
                .replace(ADVICE_NOW, ADVICE_BEFORE, 1))  # fmt: skip
    assert ft5_prompt(prompt) == expected != prompt
    old = ft5_prompt(prompt).split("\n")
    assert "The user's brands" not in "\n".join(old) and FT5_RULE in old and CURRENT_RULE not in old
    assert "lezem khafef" not in "\n".join(old) and "CLARIFY the period." in "\n".join(old)
    assert FT5_RULE == CURRENT_RULE.split(",")[0] + "."


def test_a_chat_and_a_repair_keep_everything_else():
    history = (Exchange("aday sarafet?", "SELECT 1"),)
    prompt = current(history)
    assert ft5_prompt(prompt).endswith("Earlier in this chat:\nQuestion: aday sarafet?\nReply: SELECT 1\n\n"
                                       "Question: aday sarafet 3al terea?\nReply:")
    repaired = repair_prompt(prompt, "SELECT 2", "bad")
    assert ft5_prompt(repaired) == ft5_prompt(prompt) + repaired[len(prompt):]


def test_a_prompt_that_is_not_the_current_one_is_refused():
    with pytest.raises(NotTheCurrentPrompt):
        ft5_prompt(ft5_prompt(current()))  # already fine-tune 5's: nothing to take out
    with pytest.raises(NotTheCurrentPrompt):
        ft5_prompt("Question: hi\nReply:")


def test_the_wrapper_changes_only_the_sql_prompt_the_model_is_sent():
    seen = SimpleNamespace(sql=[], answer=[])
    inner = SimpleNamespace(sql_model="m", answer_model="a", write_sql=lambda p: seen.sql.append(p) or "SELECT 1",
                            write_answer=lambda p: seen.answer.append(p) or "ok")
    model = Ft5PromptModel(inner)
    assert model.write_sql(current()) == "SELECT 1" and model.write_answer("the answer prompt") == "ok"
    assert seen.sql == [ft5_prompt(current())] and seen.answer == ["the answer prompt"]
    assert (model.sql_model, model.answer_model) == ("m", "a")


def test_the_runner_wraps_the_pod_model_only_for_prompt_ft5(monkeypatch):
    class Pod:
        def __init__(self, *args, **kwargs) -> None:
            self.args = args

    monkeypatch.setattr("app.infrastructure.language_model.openai_compatible_assistant_model."
                        "OpenAiCompatibleAssistantModel", Pod)
    settings = SimpleNamespace(assistant_api_key="k", assistant_timeout_seconds=5)
    args = SimpleNamespace(base_url="http://x/v1", model="ft", thinking="off", prompt="current")
    assert isinstance(ft5_run._pod_model(args, settings), Pod)
    args.prompt = "ft5"
    wrapped = ft5_run._pod_model(args, settings)
    assert isinstance(wrapped, Ft5PromptModel) and isinstance(wrapped._model, Pod)
    with pytest.raises(SystemExit):  # the flag is on the parser, with two choices
        ft5_run.main(["--prompt", "nonsense"])
