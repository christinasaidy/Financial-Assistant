"""Scoring fine-tune 5's test sets (design approved by the user on 2026-11-23: data/ft5_design.md, sections 5-6).

The SQL step is scored as in scoring.py (results compared), plus two stricter checks a question may ask for:
- exact_columns: the model's result has exactly the gold's number of columns (only "bel dollar" / "bel lira":
  scoring.py ignores extra columns, so a result with both values would pass a ruling that says "only");
- clarify_names: a CLARIFY names every listed shop (two pharmacies -> CLARIFY which, naming them);
- reply_not: a REPLY / CLARIFY holds none of the listed phrases (her ft7 chat: "Eh, ktir!" for $3.57, the laugh
  "nshalla 3al kheir" to her "ktir mniha", "fiki" echoed back to her "eh fik").
The answer step is scored automatically on numbers, facts, language and gender; Christina then reads the answers.
The pass marks were fixed before any fine-tune 5 result (PASS_MARKS).
"""

import json
import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from app.application.assistant.dtos import QueryResult, QuestionOutcome
from app.domain.assistant import answer as answers
from app.domain.assistant.answer import ReplyForm
from app.domain.assistant.errors import UnusableReply
from app.domain.assistant.prompt import Gender

from research.evaluation.ft5_sets import AnswerItem, Ft5Question
from research.evaluation.scoring import Score, score

FORMS_FILE = Path(__file__).resolve().parents[2] / "backend" / "app" / "assistant_assets" / "arabizi" / "forms.json"
# Words that make an answer English, or Arabizi; two different ones decide (a single "w" or "total" does not).
ENGLISH_WORDS = {"you", "your", "spent", "paid", "bought", "did", "was", "were", "have", "has", "and", "the", "is",
                 "are", "times", "once", "twice", "about"}  # fmt: skip
ARABIZI_WORDS = {"sarafet", "sarafte", "dafa3et", "dafa3te", "jebet", "jebte", "ya3ne", "ta2riban", "w", "bi", "men",
                 "mn", "hal", "shaher", "el", "ma", "ken", "kenet", "marra", "mara", "marrat", "martain", "wa7de",
                 "kel", "masruf", "masarif", "fi", "aa", "3a", "3and", "aand"}  # fmt: skip

# Fixed before training (her approval, 2026-11-23). Fractions are of the questions in the set.
PASS_MARKS = {
    "chats": {"turns": 0.85, "whole_chats": 26, "refused": (5, 6)},
    "names": {"held_out": 0.90, "most_name_failures": 2},
    "behaviours": {"overall": 0.80, "hard_most_wrong": 1},
    "answers": {"numbers_first_try": 38, "must": 36, "gender": 40, "language": 40},
    "regression": {"below_fine_tune_4": 3},
}
# Fine-tune 4 on the old test set (test_questions.json, thinking off, 16 Nov: results 20261116-171750 / -171513).
FINE_TUNE_4 = {"without checks": 131, "with checks": 132}
HARD_RULINGS = ("only USD", "only LBP", "pharmacy CLARIFY")  # behaviour prefixes (the quarter was dropped, 2026-11-23)


def score_question(question: Ft5Question, outcome: QuestionOutcome, expected: Sequence[QueryResult | None]) -> Score:
    base = score(question, outcome, expected)
    if not base.correct:
        return base
    if question.checks.exact_columns and outcome.result is not None:
        wanted = next((len(r.columns) for r in expected if r is not None), None)
        if wanted is not None and len(outcome.result.columns) != wanted:
            return Score(False, False, f"returned {len(outcome.result.columns)} columns, expected only {wanted}")
    if question.checks.clarify_names and outcome.reply is not None and outcome.reply.form is ReplyForm.CLARIFY:
        missing = [n for n in question.checks.clarify_names if n.lower() not in outcome.reply.text.lower()]
        if missing:
            return Score(False, False, "the CLARIFY does not name " + ", ".join(missing))
    if question.checks.reply_not and outcome.reply is not None:
        found = [n for n in question.checks.reply_not if n.lower() in (outcome.reply.text or "").lower()]
        if found:
            return Score(False, False, "the reply says " + ", ".join(found))
    if outcome.reply is not None and outcome.reply.form is ReplyForm.REPLY:
        text = (outcome.reply.text or "").lower()
        if question.checks.reply_any and not any(n.lower() in text for n in question.checks.reply_any):
            return Score(False, False, "the reply says none of " + ", ".join(question.checks.reply_any))
        if question.checks.not_repeat and _plain(text) in {_plain(e.reply.split(":", 1)[-1]) for e in question.history
                                                          if e.reply.startswith(("REPLY", "CLARIFY"))}:
            return Score(False, False, "the reply repeats an earlier reply")
    return base


def _plain(text: str) -> str:
    """A reply with case, punctuation and spacing dropped: "Allah y3inik!" and "allah y3inik" are the same reply."""
    return " ".join(re.findall(r"[a-z0-9']+", text.lower()))


# --- the answer step ---


@dataclass(frozen=True)
class AnswerScore:
    numbers_first_try: bool  # the app's number check passed on the first answer
    missing: tuple[str, ...]  # `must` facts not in the final answer
    language_ok: bool
    wrong_gender: tuple[str, ...]  # words addressed to the other gender

    @property
    def correct(self) -> bool:
        return self.numbers_first_try and not self.missing and self.language_ok and not self.wrong_gender


def allowed_numbers(question: str, result: QueryResult, receipt_count: int | None, today: date) -> list[Decimal]:
    """The numbers an answer may state: the same list the app's answer step checks against."""
    totals = answers.column_totals(result.columns, result.rows)
    return [
        *answers.result_numbers(result.rows), *totals.values(), *answers.date_numbers(today),
        Decimal(len(result.rows)), *([Decimal(receipt_count)] if receipt_count is not None else []),
        *answers.numbers_in(question), *answers.numbers_in(result.sql),
    ]  # fmt: skip


def numbers_ok(text: str, allowed: Sequence[Decimal]) -> bool:
    try:
        answers.check_numbers(text, allowed, "the result")
    except UnusableReply:
        return False
    return True


def score_answer(item: AnswerItem, answers_given: Sequence[str | None], allowed: Sequence[Decimal]) -> AnswerScore:
    """`answers_given`: every answer the step wrote, first try first (the app repairs once)."""
    first = answers_given[0] if answers_given else None
    final = next((a for a in reversed(answers_given) if a and numbers_ok(a, allowed)), None)
    text = final or ""
    folded = _fold(text)
    missing = tuple(fact for fact in item.must
                    if not said_in_question(fact, item.question) and not any(_fold(o) in folded for o in fact.split("|")))
    return AnswerScore(
        numbers_first_try=bool(first) and numbers_ok(first, allowed),
        missing=missing if final else tuple(item.must),
        language_ok=bool(final) and language_of(text) in (item.language, "unclear") if item.language != "mixed"
        else bool(final),
        wrong_gender=wrong_gender_words(text, item.gender),
    )  # fmt: skip


def said_in_question(fact: str, question: str) -> bool:
    """A name the question itself says need not be repeated in the answer ("kam mara rehet 3a Cafe Younes?" ->
    "Martain hal shaher."): her ruling of 2026-12-09, as the app's answer checks have it since D090. Facts with a
    number (amounts, counts, dates) are always required."""
    if any(ch.isdigit() for ch in fact):
        return False
    folded = _fold(question)
    return any(re.search(rf"(?<!\w){re.escape(_fold(o))}(?!\w)", folded) for o in fact.split("|"))


def language_of(text: str) -> str:
    words = set(re.findall(r"[a-z0-9']+", text.lower()))
    english, arabizi = len(words & ENGLISH_WORDS), len(words & ARABIZI_WORDS)
    if english >= 2 and arabizi < 2:
        return "en"
    if arabizi >= 2 and english < 2:
        return "arabizi"
    return "unclear" if english < 2 and arabizi < 2 else "mixed"


def wrong_gender_words(text: str, gender: Gender) -> tuple[str, ...]:
    lists = json.loads(FORMS_FILE.read_text(encoding="utf-8"))["answer_words"]
    man, woman = set(lists["man_only"]), set(lists["woman_only"])
    banned = {Gender.WOMAN: man, Gender.MAN: woman, Gender.NOT_GIVEN: man | woman}[gender]
    words = re.findall(r"[a-z0-9']+", text.lower())
    return tuple(sorted({w for w in words if w in banned}))


def _fold(text: str) -> str:
    return " ".join(text.lower().split())


# --- pass marks ---


@dataclass(frozen=True)
class Verdict:
    passed: bool
    lines: tuple[str, ...]


def chats_verdict(turns: Sequence[tuple[Ft5Question, Score]]) -> Verdict:
    marks = PASS_MARKS["chats"]
    right = sum(s.correct for _, s in turns)
    by_chat: dict[str, list[bool]] = defaultdict(list)
    for q, s in turns:
        by_chat[q.chat or q.id].append(s.correct)
    whole = sum(all(v) for v in by_chat.values())
    refused = [s.correct for q, s in turns if q.behaviour.startswith("refused")]
    need_refused = marks["refused"][0] * len(refused) / marks["refused"][1]
    checks = [
        (right >= marks["turns"] * len(turns), f"turns right {right}/{len(turns)} (need {marks['turns']:.0%})"),
        (whole >= marks["whole_chats"] * len(by_chat) / 40, f"whole chats right {whole}/{len(by_chat)} "
                                                           f"(need {marks['whole_chats']}/40)"),
        (sum(refused) >= need_refused, f"refused follow-ups {sum(refused)}/{len(refused)} (need 5/6)"),
    ]  # fmt: skip
    return _verdict(checks)


def names_verdict(pairs: Sequence[tuple[Ft5Question, Score]]) -> Verdict:
    marks = PASS_MARKS["names"]
    sides: dict[str, dict[str, bool]] = defaultdict(dict)
    apart: dict[str, dict[str, bool]] = defaultdict(dict)  # typed without the accent: their own group, not judged
    for q, s in pairs:
        (apart if "no_accent" in q.tags else sides)[q.pair or q.id][q.side or "control"] = s.correct
    unaccented = [v.get("held_out", False) for v in apart.values()]
    held = [v.get("held_out", False) for v in sides.values()]
    name_failures = sum(v.get("control", False) and not v.get("held_out", False) for v in sides.values())
    checks = [
        (sum(held) >= marks["held_out"] * len(held), f"held-out side right {sum(held)}/{len(held)} (need 90%)"),
        (name_failures <= marks["most_name_failures"], f"right with catalogue names but wrong with held-out names: "
                                                       f"{name_failures} (at most {marks['most_name_failures']})"),
    ]  # fmt: skip
    if unaccented:
        checks.append((True, f"typed without the accent (own group, not judged): {sum(unaccented)}/{len(unaccented)}"))
    return _verdict(checks)


def behaviours_verdict(questions: Sequence[tuple[Ft5Question, Score]]) -> Verdict:
    marks = PASS_MARKS["behaviours"]
    right = sum(s.correct for _, s in questions)
    groups: dict[str, list[bool]] = defaultdict(list)
    for q, s in questions:
        groups[q.behaviour].append(s.correct)
    checks = [(right >= marks["overall"] * len(questions), f"right {right}/{len(questions)} (need 80%)")]
    zero = sorted(name for name, results in groups.items() if not any(results))
    checks.append((not zero, "no behaviour at 0" + (f" (at 0: {', '.join(zero)})" if zero else "")))
    for hard in HARD_RULINGS:
        results = [ok for name, values in groups.items() if name.startswith(hard) for ok in values]
        wrong = results.count(False)
        checks.append((wrong <= marks["hard_most_wrong"], f"{hard}: {wrong} wrong (at most 1)"))
    return _verdict(checks)


def answers_verdict(scores: Sequence[AnswerScore]) -> Verdict:
    marks = PASS_MARKS["answers"]
    n = len(scores)
    scale = n / 40 if n else 1
    first = sum(s.numbers_first_try for s in scores)
    must = sum(not s.missing for s in scores)
    gender = sum(not s.wrong_gender for s in scores)
    language = sum(s.language_ok for s in scores)
    checks = [
        (first >= marks["numbers_first_try"] * scale, f"number check on the first try {first}/{n} (need 38/40)"),
        (must >= marks["must"] * scale, f"every fact stated {must}/{n} (need 36/40)"),
        (gender >= marks["gender"] * scale, f"gender right {gender}/{n} (need all)"),
        (language >= marks["language"] * scale, f"language right {language}/{n} (need all)"),
        (True, "then Christina reads the answers (need 36/40 fine)"),
    ]
    return _verdict(checks)


def regression_verdict(right: int, with_checks: bool) -> Verdict:
    """The old test set: at least fine-tune 4's score on the same setting, minus 3 (128 without checks, 129 with)."""
    most = PASS_MARKS["regression"]["below_fine_tune_4"]
    fine_tune_4 = FINE_TUNE_4["with checks" if with_checks else "without checks"]
    return _verdict([(right >= fine_tune_4 - most, f"old test set {right} (fine-tune 4: {fine_tune_4}, at most "
                                                   f"{most} fewer)")])  # fmt: skip


def _verdict(checks: list[tuple[bool, str]]) -> Verdict:
    return Verdict(all(ok for ok, _ in checks), tuple(("PASS " if ok else "FAIL ") + line for ok, line in checks))
