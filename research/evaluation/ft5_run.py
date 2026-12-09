"""Run fine-tune 5's test sets (design approved by the user on 2026-11-23: data/ft5_design.md).

    PYTHONPATH="backend;." backend/.venv/Scripts/python.exe -m research.evaluation.ft5_run --check-gold
    ... -m research.evaluation.ft5_run                       # free: the expected answers, must score 100%
    ... -m research.evaluation.ft5_run --model NAME --base-url URL --yes   # the fine-tune, on the GPU pod only

Each test user is seeded through the app, every question is asked through the app's own SQL step
(AssistantService.run_question), and the user is always removed. Chats are asked with the earlier turns' gold
replies as history (scored) and once more with the model's own replies (reported, not judged).

No paid model is ever called: a real model must be served on this machine or on a RunPod pod (MODEL_HOSTS), and
every real run needs --yes. Fine-tune 5 is run only on the pod, with her OK.
"""

import argparse
import json
import re
import sys
import tempfile
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse

from app.application.assistant.dtos import QueryResult, QuestionOutcome
from app.domain.assistant.answer import ReplyForm
from app.domain.assistant.conversation import Step
from app.domain.assistant.prompt import Exchange, Gender
from app.infrastructure.sql.query_rules import SqlGlotQueryRules
from app.infrastructure.sql.sql_guard import SqlGlotGuard

from research.evaluation import ft5_scoring as scoring
from research.evaluation.expected_model import _REPLIES
from research.evaluation.ft5_sets import (
    GENDERS,
    AnswerItem,
    Chat,
    Ft5Question,
    TestUser,
    load_answers,
    load_behaviours,
    load_chats,
    load_names,
    load_users,
    make_test_user,
)
from research.evaluation.scoring import Score
from research.evaluation.wiring import build_evaluation, load_settings

RESULTS_DIR = Path(__file__).resolve().parent / "results"
SETS = ("chats", "names", "behaviours", "answers")
# Where a real model may be served: this machine or a RunPod pod. Anything else (a paid API) is refused.
MODEL_HOSTS = ("localhost", "127.0.0.1", "0.0.0.0", ".runpod.net", ".runpod.io")


class RefusedRun(SystemExit):
    pass


def check_model_host(base_url: str | None) -> str:
    """The base URL, if a real model may be called there; RefusedRun otherwise (never a paid API)."""
    if not base_url:
        raise RefusedRun("Give --base-url: the fine-tune's server on this machine or on the RunPod pod")
    host = (urlparse(base_url).hostname or "").lower()
    if not any(host == allowed or (allowed.startswith(".") and host.endswith(allowed)) for allowed in MODEL_HOSTS):
        raise RefusedRun(f"Refused: {host or base_url} is not this machine or a RunPod pod. The test sets never "
                         "call a paid model.")  # fmt: skip
    return base_url


# --- the stand-in models (free) ---


def prompt_key(prompt: str) -> tuple[str, ...]:
    """What identifies a question in a prompt: the user's vendors, today, and the chat in it (each earlier question
    and its reply, then this question). A repair prompt has the same key as its first prompt."""
    vendors = next((line for line in prompt.splitlines() if line.startswith("The user's vendors: ")), "")
    today = next((line for line in prompt.splitlines() if line.startswith("Today: ")), "")
    head = prompt.split("\nReply:\n", 1)[0] if "\nReply:\n" in prompt else prompt
    asked = re.findall(r"^(?:Question|Reply): (.*)$", head, re.MULTILINE)
    return (vendors, today, *asked)


class ExpectedFt5Model:
    """Replies to each question with its first accepted answer. Scoring 100% with it means the sets, the data and
    the scoring agree; anything less is a mistake in them, not in a model."""

    sql_model = answer_model = "expected"

    def __init__(self) -> None:
        self._answers: dict[tuple[str, ...], str] = {}

    def add(self, key: tuple[str, ...], question: Ft5Question) -> None:
        first = question.accept[0]
        if first.sql is not None:
            answer = first.sql
        elif question.reply_text is not None:
            answer = question.reply_text
        else:
            answer = _REPLIES[first.reply]
        if self._answers.get(key, answer) != answer:
            raise ValueError(f"{question.id}: another question has the same prompt")
        self._answers[key] = answer

    def write_sql(self, prompt: str) -> str:
        return self._answers[prompt_key(prompt)]

    def write_answer(self, prompt: str) -> str:
        raise AssertionError("ft5 calls the answer step through an AnswerStep")


class AnswerStep(Protocol):
    """The answer step for one result: every answer written, first try first (the app repairs once)."""

    def answer(self, assistant, item: AnswerItem, result: QueryResult, receipt_ids: tuple[int, ...] | None
               ) -> list[str | None]: ...  # fmt: skip


class ExpectedAnswerStep:
    """Answers with each item's reference answer (free)."""

    def answer(self, assistant, item: AnswerItem, result: QueryResult, receipt_ids: tuple[int, ...] | None
               ) -> list[str | None]:  # fmt: skip
        return [item.reference]


class AppAnswerStep:
    """The model's answer step through the app (AssistantService.write_answer, with the item's gender)."""

    def answer(self, assistant, item: AnswerItem, result: QueryResult, receipt_ids: tuple[int, ...] | None
               ) -> list[str | None]:  # fmt: skip
        text, attempts = assistant.write_answer(item.question, result, receipt_ids, item.gender)
        written = [a.output for a in attempts if a.step is Step.ANSWER]
        return written or [text]


# --- running ---


@dataclass(frozen=True)
class Report:
    question: Ft5Question
    outcome: QuestionOutcome
    score: Score
    expected: tuple[QueryResult | None, ...]
    history: tuple[Exchange, ...] = ()  # the chat the question was asked with


@dataclass(frozen=True)
class AnswerReport:
    item: AnswerItem
    given: tuple[str | None, ...]
    score: scoring.AnswerScore
    rows: int


@dataclass
class UserRun:
    """One seeded test user, with what its questions need. Always closed with `remove`."""

    user: TestUser
    evaluation: object
    user_id: int
    names: object
    history_results: bool = False  # each earlier query's result under it, as the app sends with ASSISTANT_HISTORY_RESULTS

    def with_results(self, history: Sequence[Exchange]) -> tuple[Exchange, ...]:
        if not self.history_results:
            return tuple(history)
        return results_in_history(history, lambda sql: self.gold(sql).rows)

    def expected(self, question: Ft5Question) -> tuple[QueryResult | None, ...]:
        guard, rules = SqlGlotGuard(), SqlGlotQueryRules()
        return tuple(
            self.evaluation.assistant.run_query(self.user_id, rules.prepare(guard.check(a.sql), self.names,
                                                                            self.user.today))
            if a.sql else None
            for a in question.accept
        )  # fmt: skip

    def gold(self, sql: str) -> QueryResult:
        guard, rules = SqlGlotGuard(), SqlGlotQueryRules()
        return self.evaluation.assistant.run_query(self.user_id, rules.prepare(guard.check(sql), self.names,
                                                                               self.user.today))  # fmt: skip


def results_in_history(history: Sequence[Exchange], rows_of) -> tuple[Exchange, ...]:
    """The history with each query's result under it, as the app writes it (prompt.recent_exchanges: every answer
    whose query ran has its result). `rows_of` runs a reply's query on the test user's receipts."""
    from dataclasses import replace

    from app.domain.assistant.prompt import history_result

    return tuple(replace(e, result=history_result(rows_of(e.reply))) if _is_query(e.reply) else e for e in history)


def _is_query(reply: str) -> bool:
    return reply.lstrip().upper().startswith(("SELECT", "WITH"))


def seeded(settings, model, user: TestUser, storage: Path, catalogue, history_results: bool = False) -> UserRun:
    from research.dataset.users import seed_user

    evaluation = build_evaluation(settings, model, user.today, storage)
    user_id = seed_user(evaluation, make_test_user(user, catalogue))
    try:
        names = evaluation.assistant.prompt_names(user_id)
    except Exception:
        _remove(evaluation, user_id)
        raise
    return UserRun(user, evaluation, user_id, names, history_results)


def _remove(evaluation, user_id: int) -> None:
    from research.dataset.users import remove_user

    remove_user(evaluation, user_id)


def own_reply(outcome: QuestionOutcome) -> str | None:
    """The model's own reply as a later turn's history sees it (None: nothing usable, the turn is left out)."""
    if outcome.result is not None:
        written = next((a.output for a in reversed(outcome.attempts) if a.problem is None and a.output), None)
        return (written or outcome.result.sql).strip()
    if outcome.reply is None:
        return None
    if outcome.reply.form is ReplyForm.UNSUPPORTED:
        return "UNSUPPORTED"
    return f"{outcome.reply.form.value.upper()}: {outcome.reply.text}"


def run_sets(settings, model, sets: Sequence[str], answer_step: AnswerStep | None = None, free_running: bool = True,
             held_out: Path | None = None, history_results: bool = False) -> dict:  # fmt: skip
    from research.dataset.catalogue import BATCH3_EXTENSION, BATCH4_EXTENSION, load_catalogue

    catalogue = load_catalogue(extension=(BATCH3_EXTENSION, BATCH4_EXTENSION))
    if held_out is not None:  # the held-out test: its own users, questions and chats, in one file outside the repo
        return _run(settings, model, load_users(held_out), load_chats(held_out), [], load_behaviours(held_out), [],
                    catalogue, answer_step, free_running, history_results)
    users = load_users()
    chats = load_chats() if "chats" in sets else []
    names = load_names(users=users) if "names" in sets else []
    behaviours = load_behaviours() if "behaviours" in sets else []
    items = load_answers() if "answers" in sets else []
    return _run(settings, model, users, chats, names, behaviours, items, catalogue, answer_step, free_running,
                history_results)


def _run(settings, model, users, chats, names, behaviours, items, catalogue, answer_step, free_running,
         history_results: bool = False) -> dict:  # fmt: skip
    by_user: dict[str, list] = defaultdict(list)
    for chat in chats:
        by_user[chat.user].append(chat)
    for question in names + behaviours:
        by_user[question.user].append(question)
    for item in items:
        by_user[item.user].append(item)

    found: dict[str, list] = {"chats": [], "free": [], "names": [], "behaviours": [], "answers": []}
    for key, work in by_user.items():
        user = users[key]
        with tempfile.TemporaryDirectory() as storage:
            run = seeded(settings, model, user, Path(storage), catalogue, history_results)
            try:
                for piece in work:
                    if isinstance(piece, Chat):
                        found["chats"] += _chat(run, piece, model, gold=True)
                        if free_running:
                            found["free"] += _chat(run, piece, model, gold=False)
                    elif isinstance(piece, AnswerItem):
                        found["answers"].append(_answer(run, piece, answer_step or ExpectedAnswerStep()))
                    else:
                        found["names" if piece.pair else "behaviours"].append(_ask(run, piece, model, piece.history))
            finally:
                _remove(run.evaluation, run.user_id)
    return found


def _ask(run: UserRun, question: Ft5Question, model, history: Sequence[Exchange], register: bool = True) -> Report:
    """`register`: tell the stand-in model the gold of this prompt (never in the free-running pass, so a stand-in
    that went wrong earlier in a chat is not handed the next turn's gold)."""
    history = run.with_results(history)
    if isinstance(model, ExpectedFt5Model) and register:
        model.add(prompt_key(_prompt_of(run, question, history)), question)
    expected = run.expected(question)
    outcome = run.evaluation.assistant.run_question(run.user_id, question.question, tuple(history),
                                                    _gender_of(run))
    return Report(question, outcome, scoring.score_question(question, outcome, expected), expected, tuple(history))


def _chat(run: UserRun, chat: Chat, model, gold: bool) -> list[Report]:
    reports, history = [], []
    for turn in chat.turns:
        report = _ask(run, turn, model, turn.history if gold else tuple(history), register=gold)
        reports.append(report)
        reply = own_reply(report.outcome)
        if reply is not None:
            history.append(Exchange(turn.question, reply))
    return reports


def _gender_of(run: UserRun) -> Gender:
    """The test user's own gender, as the app sends the one given at sign-up. Until 2026-11-28 every question went
    out as "not given", so the woman's and man's prompt lines (79% of training) were never tested."""
    return GENDERS[run.user.speaker]


def _prompt_of(run: UserRun, question: Ft5Question, history: Sequence[Exchange]) -> str:
    from app.domain.assistant.prompt import build_prompt

    return build_prompt(question.question, run.names, run.user.today, tuple(history), gender=_gender_of(run))


def _answer(run: UserRun, item: AnswerItem, step: AnswerStep) -> AnswerReport:
    result = run.gold(item.sql)
    sources = SqlGlotQueryRules().sources_query(result.sql)
    receipt_ids = None
    if sources is not None:  # the receipts the result is based on, as the app finds them
        rows = run.evaluation.assistant.run_query(run.user_id, sources).rows
        receipt_ids = tuple(int(row[0]) for row in rows if row[0] is not None)
    given = tuple(step.answer(run.evaluation.assistant, item, result, receipt_ids))
    count = None if receipt_ids is None else len(receipt_ids)
    allowed = scoring.allowed_numbers(item.question, result, count, run.user.today)
    return AnswerReport(item, given, scoring.score_answer(item, given, allowed), len(result.rows))


# --- the gold check ---


def gold_problems(found: dict) -> list[str]:
    """Golds that test nothing: an empty result without expect_empty (it would match any empty answer)."""
    problems = []
    for key in ("chats", "names", "behaviours"):
        for report in found[key]:
            q = report.question
            for accepted, result in zip(q.accept, report.expected):
                if result is not None and _nothing(result) and not q.expect_empty:
                    problems.append(f"{q.id} [{q.user}] the gold returns nothing: {q.question}")
                if result is not None and not _nothing(result) and q.expect_empty:
                    problems.append(f"{q.id} [{q.user}] marked expect_empty but returns rows: {q.question}")
    for report in found["answers"]:
        if report.rows == 0:
            problems.append(f"{report.item.id} [{report.item.user}] the answer item's gold returns nothing")
    return problems


def _nothing(result: QueryResult) -> bool:
    from decimal import Decimal

    return all(v is None or (isinstance(v, (int, float, Decimal)) and not isinstance(v, bool) and v == 0)
               for row in result.rows for v in row)  # fmt: skip


# --- the summary ---


def short_copy_line(found: dict, training: Sequence[str]) -> str | None:
    """How the model did on the test turns that are short lines also in training, word for word: they are counted in
    the scores above but prove little, so the report shows them apart. None when there are none."""
    from research.evaluation.ft5_leak import normal, short_copies

    reports = [r for key in ("chats", "names", "behaviours") for r in found[key]]
    copied = {normal(q) for q in short_copies((r.question.question for r in reports), training)}
    hit = [r for r in reports if normal(r.question.question) in copied]
    if not hit:
        return None
    return (f"Short lines that are word for word in training (they prove little): "
            f"{sum(r.score.correct for r in hit)}/{len(hit)} right ({', '.join(r.question.id for r in hit)})")


def summary(found: dict, label: str, training: Sequence[str] = ()) -> tuple[str, bool]:
    lines, passed = [f"Model: {label}"], True
    sections = (
        ("Chats (gold history)", "chats", scoring.chats_verdict),
        ("Held-out shop names", "names", scoring.names_verdict),
        ("New behaviours", "behaviours", scoring.behaviours_verdict),
    )
    for title, key, verdict_of in sections:
        reports = found[key]
        if not reports:
            continue
        verdict = verdict_of([(r.question, r.score) for r in reports])
        passed &= verdict.passed
        lines += ["", f"{title}: {sum(r.score.correct for r in reports)}/{len(reports)}"
                      f" (first try {sum(r.score.first_try for r in reports)})", *verdict.lines,
                  _by(reports, lambda r: r.question.language, "by language")]  # fmt: skip
        lines += [f"  wrong {r.question.id} [{r.question.language}, {r.question.behaviour}] {r.score.reason}: "
                  f"{r.question.question}" for r in reports if not r.score.correct]  # fmt: skip
    if found["free"]:
        lines += ["", f"Chats, free-running (reported, not judged): {sum(r.score.correct for r in found['free'])}"
                      f"/{len(found['free'])}"]  # fmt: skip
    if found["answers"]:
        verdict = scoring.answers_verdict([r.score for r in found["answers"]])
        passed &= verdict.passed
        lines += ["", f"Answers: {sum(r.score.correct for r in found['answers'])}/{len(found['answers'])}",
                  *verdict.lines]  # fmt: skip
        for r in found["answers"]:
            if not r.score.correct:
                lines.append(f"  wrong {r.item.id}: missing {list(r.score.missing)} gender {list(r.score.wrong_gender)}"
                             f" language_ok {r.score.language_ok} numbers {r.score.numbers_first_try}")  # fmt: skip
    if training and (short := short_copy_line(found, training)):
        lines += ["", short]
    return "\n".join(lines), passed


def _by(reports, key, title: str) -> str:
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for r in reports:
        counts[key(r)][0] += r.score.correct
        counts[key(r)][1] += 1
    return f"  {title}: " + ", ".join(f"{k} {ok}/{n}" for k, (ok, n) in sorted(counts.items()))


def results_json(found: dict, run: dict) -> dict:
    def question(r: Report) -> dict:
        return {"id": r.question.id, "user": r.question.user, "question": r.question.question,
                "language": r.question.language, "behaviour": r.question.behaviour, "correct": r.score.correct,
                "first_try": r.score.first_try, "reason": r.score.reason,
                "reply": r.outcome.reply.form.value if r.outcome.reply else None,
                "sql": r.outcome.result.sql if r.outcome.result else None,
                "attempts": [{"output": a.output, "problem": a.problem} for a in r.outcome.attempts]}  # fmt: skip

    out = {"run": run}
    for key in ("chats", "free", "names", "behaviours"):
        out[key] = [question(r) for r in found[key]]
    out["answers"] = [{"id": r.item.id, "question": r.item.question, "answers": list(r.given),
                       "correct": r.score.correct, "missing": list(r.score.missing),
                       "wrong_gender": list(r.score.wrong_gender), "language_ok": r.score.language_ok,
                       "numbers_first_try": r.score.numbers_first_try} for r in found["answers"]]  # fmt: skip
    return out


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run fine-tune 5's test sets (free unless a pod model is given).")
    parser.add_argument("--model", default="expected", help='"expected" (default, free) or the served model name')
    parser.add_argument("--base-url", help="the model's OpenAI-compatible server: this machine or the RunPod pod")
    parser.add_argument("--sets", nargs="+", choices=SETS, default=list(SETS))
    parser.add_argument("--check-gold", action="store_true", help="only check that every gold tests something")
    parser.add_argument("--thinking", choices=["on", "off"], default="off",
                        help="the model's thinking; off (default), as the fine-tune was trained (pre-flight, 2026-11-24)")
    parser.add_argument("--prompt", choices=["current", "ft5", "short"], default="current",
                        help="current (default): the app's prompt, as fine-tune 6 is trained on it; ft5: fine-tune 5's "
                             "prompt, without the brands line and with the earlier brand rule (ft5_prompt.py); short: "
                             "the short prompt ft11 is trained on (short_prompt.py)")
    parser.add_argument("--history-results", action="store_true",
                        help="each earlier query's result under it in a chat's history, as ft10 and ft11 were trained "
                             "and the app sends with ASSISTANT_HISTORY_RESULTS on")
    parser.add_argument("--yes", action="store_true", help="confirm a real model run (on the pod, with her OK)")
    parser.add_argument("--held-out", type=Path, help="run the held-out test in this file (kept outside the repo) "
                                                      "instead of the sets")
    args = parser.parse_args(argv)

    real = args.model != "expected"
    if real:
        check_model_host(args.base_url)
        if not args.yes:
            raise RefusedRun("A real model run needs --yes (fine-tune 5 runs on the pod only, with her OK)")
    settings = load_settings()
    model = _pod_model(args, settings) if real else ExpectedFt5Model()
    step = AppAnswerStep() if real else ExpectedAnswerStep()
    started = datetime.now(UTC)
    from contextlib import nullcontext

    from research.evaluation.short_prompt import short_instructions

    with short_instructions() if args.prompt == "short" else nullcontext():
        found = run_sets(settings, model, args.sets, step, free_running=not args.check_gold, held_out=args.held_out,
                         history_results=args.history_results)
    if args.check_gold:
        problems = gold_problems(found)
        print("\n".join(problems) or "Every gold returns rows and every expect_empty gold returns none.")
        return 1 if problems else 0
    from research.evaluation.ft5_leak import DATASET_DATA, training_questions

    mix = DATASET_DATA / "mix"  # the training mix, when this machine has it: short test lines copied in it
    text, passed = summary(found, args.model, training_questions(mix) if mix.exists() else ())
    print(text)
    RESULTS_DIR.mkdir(exist_ok=True)
    name = "held-out" if args.held_out else "ft5"
    path = RESULTS_DIR / f"{name}-{started.strftime('%Y%m%d-%H%M%S')}-{args.model}.json"
    run = {"started": started.isoformat(timespec="seconds"), "model": args.model, "sets": args.sets,
           "thinking": args.thinking if real else None, "base_url": args.base_url if real else None,
           "prompt": args.prompt if real else None, "history_results": args.history_results}
    results = results_json(found, run)
    path.write_text(json.dumps(results, indent=1, default=str), encoding="utf-8")
    print(f"\nFull results: {path}")
    if thought := thinking_outputs(results):
        print(f"\nREFUSED: {len(thought)} outputs hold thinking text, so the run did not serve the model as trained.")
        return 1
    return 0 if passed else 1


def thinking_outputs(value) -> list[str]:
    """Every saved text holding a think tag: the fine-tune was trained with thinking off, so any is a serving error."""
    if isinstance(value, str):
        return [value] if "<think>" in value or "</think>" in value else []
    if isinstance(value, dict):
        return [t for v in value.values() for t in thinking_outputs(v)]
    if isinstance(value, list | tuple):
        return [t for v in value for t in thinking_outputs(v)]
    return []


# A reply stuck repeating itself stops here, not at the 60 s timeout (pre-flight, 2026-11-24). 768, not 512, since
# 2026-11-28: 14 gold queries in the fine-tune 6 mix are longer than 1,800 characters and could be cut off at 512.
POD_MAX_TOKENS = 768


def _pod_model(args, settings):
    """The fine-tune served on this machine or the pod (check_model_host has passed). A pod server needs no paid key."""
    from app.infrastructure.language_model.openai_compatible_assistant_model import OpenAiCompatibleAssistantModel

    model = OpenAiCompatibleAssistantModel(args.base_url, settings.assistant_api_key or "none", args.model, args.model,
                                           timeout=settings.assistant_timeout_seconds,
                                           thinking={"on": True, "off": False}.get(args.thinking),
                                           max_tokens=POD_MAX_TOKENS)  # fmt: skip
    if getattr(args, "prompt", "current") == "ft5":  # fine-tune 5 is sent the prompt it was trained on (ft5_prompt.py)
        from research.evaluation.ft5_prompt import Ft5PromptModel  # noqa: PLC0415

        return Ft5PromptModel(model)
    return model


if __name__ == "__main__":
    sys.exit(main())
