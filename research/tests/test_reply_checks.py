"""The reply checks added on 2026-12-11: a chat reply is judged by what it says, not only by being a REPLY.

ft13 answered "3id milede lyom" with a word-for-word copy of its reply to "t3ebet lyom" two turns earlier, and the
set still counted it right, because any REPLY passed. These tests hold the scoring to the three reply checks and the
loader to the examiner's shapes (fyp_blind/fable)."""

from app.application.assistant.dtos import QuestionOutcome
from app.domain.assistant.answer import ModelReply, ReplyForm
from app.domain.assistant.prompt import Exchange

from research.evaluation import ft5_scoring
from research.evaluation.ft5_sets import _question
from research.evaluation.her_chat_run import _plain_turn

TIRED = Exchange("t3ebet lyom", "REPLY: Allah y3inik! Rte7e shwe iza fiki.")
BIRTHDAY = {"n": 7, "chat": 1, "question": "3id milede lyom", "language": "arabizi",
            "accept": [{"reply": "REPLY", "must_any": ["yen3ad", "happy birthday", "kel sene"], "must_not": ["haha"]}],
            "not_repeat": True}  # fmt: skip


def _score(turn: dict, text: str, form: ReplyForm = ReplyForm.REPLY, history=(TIRED,)):
    question = _question(_plain_turn(turn), "H007", "her", turn["language"], tuple(history))
    outcome = QuestionOutcome(result=None, reply=ModelReply(form, text), attempts=())
    return ft5_scoring.score_question(question, outcome, (None,) * len(question.accept))


def test_a_copied_reply_is_wrong_even_when_it_is_a_reply():
    score = _score(BIRTHDAY, "Allah y3inik! Rte7e shwe iza fiki.")
    assert not score.correct


def test_the_copy_is_found_whatever_the_case_and_punctuation():
    turn = {**BIRTHDAY, "accept": [{"reply": "REPLY"}]}  # no content check: only the repeat can fail it
    assert not _score(turn, "allah y3inik rte7e shwe iza fiki").correct
    assert "repeats" in _score(turn, "Allah y3inik, rte7e shwe iza fiki!!").reason


def test_a_right_birthday_reply_passes():
    assert _score(BIRTHDAY, "Yen3ad 3alayki! Kel sene w ente selme.").correct


def test_a_reply_missing_every_wanted_fragment_is_wrong():
    score = _score(BIRTHDAY, "Meshe!")
    assert not score.correct and "none of" in score.reason


def test_a_forbidden_fragment_is_wrong():
    assert not _score(BIRTHDAY, "Hahaha, yen3ad 3alayki!").correct


def test_without_not_repeat_the_same_reply_may_come_again():
    turn = {**BIRTHDAY, "accept": [{"reply": "REPLY"}], "not_repeat": False}
    assert _score(turn, "Allah y3inik! Rte7e shwe iza fiki.").correct


def test_the_wrong_kind_is_still_wrong():
    assert not _score(BIRTHDAY, "shu 2asdik?", ReplyForm.CLARIFY).correct


def test_the_examiners_clarify_and_unsupported_shapes():
    turn = {"n": 1, "chat": 1, "question": "shu se3r el batikh", "language": "arabizi",
            "accept": [{"clarify": "CLARIFY", "about": "batikh"}, {"unsupported": "UNSUPPORTED"}]}  # fmt: skip
    plain = _plain_turn(turn)
    assert plain["accept"] == [{"reply": "CLARIFY"}, {"reply": "UNSUPPORTED"}]
    assert _score(turn, "ma edert le2e fatoura fiha batikh", ReplyForm.CLARIFY, history=()).correct
    assert _score(turn, "", ReplyForm.UNSUPPORTED, history=()).correct
    assert not _score(turn, "Meshe!", ReplyForm.REPLY, history=()).correct


# --- her_answer_run: the answer sentence, checked against her 12-10 findings (real ft12 answers) ---

from research.evaluation.her_answer_run import check  # noqa: E402


def test_her_12_10_answers_are_caught():
    assert check({"must_not": ["groceries"]}, "Aktar ma7al lal groceries: Spinneys (4 marat).")  # #9
    assert check({"must_not": ["pepsu"]}, "Jebte Pepsu 3 marat: mn Atyab Farooj, Le poulet w New Foodies.")  # #68
    assert check({"must_not": ["sparking"]}, "Jebte sparking water 3 marat.")  # #15
    assert check({"must_not": ["368"]}, "Fi 368.20 bel majmou3, aktar shi kenet jeans ($52.51).")  # #91
    six = "Your Shopping budget is over, then Subscriptions, Dining, Groceries, Birthday and Transport."  # #99
    assert check({"must": ["entertainment"]}, six) == ["does not say entertainment"]
    mixed = "Aal dekhan sarafte 154,800 LBP 3al Winston w 109,800 LBP 3al Allure, both at New Foodies, and you paid twice"
    assert check({"one_language": True}, mixed)  # #106


def test_right_answers_pass():
    assert check({"must": ["spinneys"], "must_not": ["groceries"]}, "Aktar ma7al rehte 3le: Spinneys (4 marat).") == []
    assert check({"must": ["3 mar|tlet mar"], "must_not": ["sparking"]}, "Jebte sparkling water 3 marat.") == []
    assert check({"one_language": True}, "Sarafte 154,800 LBP 3al Winston w 109,800 LBP 3al Allure, kellon men New Foodies.") == []


def test_the_answer_run_treats_an_earlier_querys_first_rows_as_shown():
    from app.domain.assistant.follow_ups import rest_of
    from app.domain.assistant.prompt import Exchange

    from research.evaluation.her_answer_run import with_shown

    top3 = Exchange("aya item jebto aktar shi", "SELECT item_name ... LIMIT 3", result="pepsi | 3; biscuits | 3; sparkling water | 3")
    talk = Exchange("hi", "REPLY: hello")
    history = with_shown((talk, top3))
    assert history[0].shown == "" and history[1].shown == top3.result
    rows = [("pepsi", 3), ("biscuits", 3), ("sparkling water", 3), ("mustard", 2)]
    shown = [e.shown for e in history]
    assert rest_of(["item_name", "times"], rows, shown) == [("mustard", 2)]  # what "ghayro" is given: the rest only
    assert rest_of(["item_name", "times"], rows, ["", ""]) == rows  # before: nothing shown, the top again
