"""ft5_scoring: the stricter checks, the answer-step checks and the pass marks (design approved 2026-11-23)."""

from datetime import date
from decimal import Decimal

from app.application.assistant.dtos import QueryResult, QuestionOutcome
from app.domain.assistant.answer import ModelReply, ReplyForm
from app.domain.assistant.conversation import Attempt, Step
from app.domain.assistant.prompt import Gender

from research.evaluation import ft5_scoring as s
from research.evaluation.ft5_sets import AnswerItem, Checks, Ft5Question
from research.evaluation.questions import Accepted
from research.evaluation.scoring import Score

GOLD = "SELECT SUM(total_lbp) AS total_spent_lbp FROM receipts"


def question(checks=Checks(), accept=(Accepted(sql=GOLD),), behaviour="only LBP (bel lira)", **extra):
    return Ft5Question(id="Q", question="aday sarafet bel lira?", language="arabizi", type=behaviour, accept=accept,
                       behaviour=behaviour, checks=checks, **extra)  # fmt: skip


def result(columns, rows):
    return QueryResult("SELECT ...", columns, rows, False)


def answered(res):
    return QuestionOutcome(res, None, (Attempt(Step.SQL, "m", "SELECT ..."),))


def replied(form, text=""):
    return QuestionOutcome(None, ModelReply(form, text), (Attempt(Step.SQL, "m", f"{form.value}: {text}"),))


EXPECTED = (result(["total_spent_lbp"], [(Decimal("59367675"),)]),)


def test_exact_columns_refuses_an_extra_value():
    both = answered(result(["lbp", "usd"], [(Decimal("59367675"), Decimal("663.33"))]))
    assert s.score_question(question(), both, EXPECTED).correct  # scoring.py alone ignores the extra column
    strict = question(Checks(exact_columns=True))
    assert not s.score_question(strict, both, EXPECTED).correct
    assert "expected only 1" in s.score_question(strict, both, EXPECTED).reason
    only = answered(result(["x"], [(Decimal("59367675"),)]))
    assert s.score_question(strict, only, EXPECTED).correct


def test_clarify_must_name_both_pharmacies():
    q = question(Checks(clarify_names=("Mazloum", "Nassar")), (Accepted(reply=ReplyForm.CLARIFY),), "pharmacy CLARIFY")
    good = replied(ReplyForm.CLARIFY, "aya saydaliye, pharmacie mazloum aw Pharmacie Nassar?")
    vague = replied(ReplyForm.CLARIFY, "aya saydaliye bel zabt?")
    assert s.score_question(q, good, (None,)).correct
    wrong = s.score_question(q, vague, (None,))
    assert not wrong.correct and "Mazloum, Nassar" in wrong.reason
    assert not s.score_question(q, replied(ReplyForm.UNSUPPORTED), (None,)).correct



def test_reply_must_not_hold_a_stock_line():
    q = question(Checks(reply_not=("eh, ktir", "nshalla 3al kheir")), (Accepted(reply=ReplyForm.REPLY),), "wow")
    assert s.score_question(q, replied(ReplyForm.REPLY, "Baddik tshoufe 3a shu ra7o?"), (None,)).correct
    wrong = s.score_question(q, replied(ReplyForm.REPLY, "Eh, KTIR! Fi shi tene?"), (None,))
    assert not wrong.correct and "eh, ktir" in wrong.reason
    assert not s.score_question(q, replied(ReplyForm.REPLY, "Hahaha, nshalla 3al kheir!"), (None,)).correct
    assert not s.score_question(q, answered(EXPECTED[0]), (None,)).correct  # a query is still wrong for a REPLY

ITEM = AnswerItem("A", "T1", "aday sarafet hal shaher?", "arabizi", Gender.WOMAN, "SELECT ...",
                  ("19,840,000 LBP", "$441.65", "martain|2 marrat"), "ref")  # fmt: skip
ROWS = result(["currency", "total_spent", "total_spent_usd"],
              [("LBP", Decimal("19840000"), Decimal("221.68")), ("USD", Decimal("441.65"), Decimal("441.65"))])
ALLOWED = s.allowed_numbers(ITEM.question, ROWS, 2, date(2026, 11, 26))


def test_allowed_numbers_hold_the_rows_the_totals_and_the_day():
    assert Decimal("663.33") in ALLOWED and Decimal("19840000") in ALLOWED and Decimal("26") in ALLOWED
    assert s.numbers_ok("ya3ne ta2riban $663.33", ALLOWED)
    assert not s.numbers_ok("ya3ne ta2riban $700", ALLOWED)


def test_an_answer_is_right_only_with_every_check():
    good = "Sarafte 19,840,000 LBP w $441.65 hal shaher, martain."
    assert s.score_answer(ITEM, [good], ALLOWED).correct
    assert s.score_answer(ITEM, [good.replace("martain", "2 marrat")], ALLOWED).correct  # either form
    repaired = s.score_answer(ITEM, ["Sarafte $999 hal shaher", good], ALLOWED)
    assert not repaired.numbers_first_try and not repaired.missing and not repaired.correct
    missing = s.score_answer(ITEM, ["Sarafte 19,840,000 LBP hal shaher, martain."], ALLOWED)
    assert missing.missing == ("$441.65",)
    english = s.score_answer(ITEM, ["You spent 19,840,000 LBP and $441.65 this month, twice. martain"], ALLOWED)
    assert not english.language_ok
    man = s.score_answer(ITEM, ["Sarafet 19,840,000 LBP w $441.65 hal shaher, martain."], ALLOWED)
    assert man.wrong_gender == ("sarafet",) and not man.correct
    assert not s.score_answer(ITEM, [], ALLOWED).correct


def test_language_and_gender_words():
    assert s.language_of("You spent $5 and that is all") == "en"
    assert s.language_of("Sarafte $5 hal shaher") == "arabizi"
    assert s.language_of("$5") == "unclear"
    assert s.wrong_gender_words("Sarafte $5", Gender.MAN) == ("sarafte",)
    assert s.wrong_gender_words("Sarafte $5", Gender.WOMAN) == ()
    assert s.wrong_gender_words("Sarafet $5, dafa3te", Gender.NOT_GIVEN) == ("dafa3te", "sarafet")


def turn(chat, ok, behaviour="shop"):
    return Ft5Question(id=f"{chat}.x", question="q", language="arabizi", type=behaviour, accept=(), behaviour=behaviour,
                       chat=chat), Score(ok, ok, "")  # fmt: skip


def test_chats_pass_mark():
    right = [turn(f"C{i}", True) for i in range(40)] + [turn(f"C{i}", True, "refused (x)") for i in range(6)]
    assert s.chats_verdict(right).passed
    some = right[:34] + [turn(f"C{i}", False) for i in range(34, 40)] + right[40:]  # 40/46 turns, 34 whole chats
    assert s.chats_verdict(some).passed
    many = [turn(f"C{i}", i % 3 != 0) for i in range(40)] + right[40:]
    assert not s.chats_verdict(many).passed  # 26/46 turns
    refused = right[:40] + [turn(f"C{i}", i > 1, "refused (x)") for i in range(6)]
    assert not s.chats_verdict(refused).passed  # 4/6 refused


def pair(name, control, held, tags=()):
    a = Ft5Question(id=name + "c", question="q", language="en", type="", accept=(), pair=name, side="control", tags=tags)
    b = Ft5Question(id=name + "h", question="q", language="en", type="", accept=(), pair=name, side="held_out", tags=tags)
    return [(a, Score(control, control, "")), (b, Score(held, held, ""))]


def test_names_pass_mark_counts_name_failures():
    good = [x for i in range(30) for x in pair(f"N{i}", True, True)]
    assert s.names_verdict(good).passed
    three = [x for i in range(27) for x in pair(f"N{i}", True, True)] + [
        x for i in range(27, 30) for x in pair(f"N{i}", True, False)]  # fmt: skip
    verdict = s.names_verdict(three)
    assert not verdict.passed and any("FAIL right with catalogue names" in line for line in verdict.lines)
    both_wrong = [x for i in range(27) for x in pair(f"N{i}", True, True)] + [
        x for i in range(27, 30) for x in pair(f"N{i}", False, False)]  # fmt: skip
    assert s.names_verdict(both_wrong).passed  # 27/30 = 90%, and no failure is a name failure
    unaccented = good + [x for i in range(3) for x in pair(f"X{i}", True, False, ("no_accent",))]
    assert s.names_verdict(unaccented).passed  # their own group, not judged


def single(behaviour, ok):
    return Ft5Question(id="B", question="q", language="en", type=behaviour, accept=(), behaviour=behaviour), Score(
        ok, ok, "")  # fmt: skip


def test_behaviours_pass_mark():
    good = [single(f"g{i}", True) for i in range(40)] + [single("only USD (bel dollar)", True)] * 3
    assert s.behaviours_verdict(good).passed
    hard = good[:40] + [single("only USD (bel dollar)", False)] * 2 + [single("only USD (x)", True)]
    assert not s.behaviours_verdict(hard).passed  # 2 wrong on a hard ruling
    zero = good + [single("weekend", False), single("weekend", False)]
    assert not s.behaviours_verdict(zero).passed  # a behaviour at 0
    low = [single(f"g{i}", i % 4 != 0) for i in range(40)]
    assert not s.behaviours_verdict(low).passed  # 30/40


def test_answers_pass_mark():
    fine = s.AnswerScore(True, (), True, ())
    assert s.answers_verdict([fine] * 40).passed
    assert not s.answers_verdict([fine] * 39 + [s.AnswerScore(True, (), True, ("sarafet",))]).passed
    assert not s.answers_verdict([fine] * 37 + [s.AnswerScore(False, (), True, ())] * 3).passed
    assert s.answers_verdict([fine] * 38 + [s.AnswerScore(False, ("x",), True, ())] * 2).passed


def test_regression_pass_mark():
    assert s.FINE_TUNE_4 == {"without checks": 131, "with checks": 132}
    assert s.regression_verdict(129, with_checks=True).passed
    assert not s.regression_verdict(128, with_checks=True).passed
    assert s.regression_verdict(128, with_checks=False).passed
    assert not s.regression_verdict(127, with_checks=False).passed


def test_a_name_the_question_says_need_not_be_repeated():
    """Her ruling of 2026-12-09: "Martain hal shaher." answers "kam mara rehet 3a Cafe Younes hal shaher?"; a name
    the question does not say, and every number, is still required."""
    item = AnswerItem("A05", "T1", "kam mara rehet 3a Cafe Younes hal shaher?", "arabizi", Gender.WOMAN, "SELECT ...",
                      ("martain|2 marrat", "Cafe Younes"), "ref")  # fmt: skip
    allowed = [Decimal(2)]
    assert s.score_answer(item, ["Martain hal shaher."], allowed).correct
    assert s.score_answer(item, ["Rehte 3a Cafe Younes martain hal shaher."], allowed).correct
    assert s.score_answer(item, ["Mara wa7de hal shaher."], allowed).missing == ("martain|2 marrat",)
    other = AnswerItem("A", "T1", "kam mara rehet 3al cafe hal shaher?", "arabizi", Gender.WOMAN, "SELECT ...",
                       ("martain|2 marrat", "Cafe Younes"), "ref")  # fmt: skip
    assert s.score_answer(other, ["Martain hal shaher."], allowed).missing == ("Cafe Younes",)
    zara = AnswerItem("A", "T1", "aday sarafet bi zarabi?", "arabizi", Gender.WOMAN, "SELECT ...", ("Zara",), "ref")
    assert s.score_answer(zara, ["Ma fi shi."], allowed).missing == ("Zara",)  # a whole word, not part of one
    assert not s.said_in_question("2 marrat", "kam mara, 2 marrat?")  # numbers always required
