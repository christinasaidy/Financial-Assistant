"""Her chats of 7 December 2026 as a scored test of the query step (her request, 2026-12-08), on her own account.

Each of her 102 messages is asked again through the app's SQL step (AssistantService.run_question, which saves
nothing), with "today" 7 December and the earlier turns of the same chat as history (the app's last 6, each with the
right reply, and a query's result under it, as ft10 was trained). It is scored as the exam scores a
chat turn (ft5_scoring.score_question): the right reply form, and for a query the same result as a right query, on
her receipts as they are now. The set (the right answer of each line, from reports/ft10_her_chats_2026-12-07.md, her
reviewed verdicts) is kept outside the repo, with her other chats: fyp_blind/her_chats_2026-12-07.json.

    ... -m research.evaluation.her_chat_run                    # free: the right answers, must score 102/102
    ... -m research.evaluation.her_chat_run --model ft10 --base-url URL --yes [--prompt short]   # on the pod
"""

import argparse
import json
import sys
import tempfile
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path

from research.evaluation import ft5_scoring as scoring
from research.evaluation.ft5_run import (
    RESULTS_DIR,
    ExpectedFt5Model,
    RefusedRun,
    _pod_model,
    check_model_host,
    own_reply,
    prompt_key,
    results_in_history,
)
from research.evaluation.ft5_sets import _question

SET_FILE = Path(__file__).resolve().parents[3] / "fyp_blind" / "her_chats_2026-12-07.json"
HISTORY = 6  # the app's DEFAULT_HISTORY_EXCHANGES


def load(path: Path = SET_FILE) -> tuple[dict, list]:
    """The set's account and day, and each turn as an exam question with its chat's last 6 turns as history."""
    from app.domain.assistant.prompt import Exchange  # noqa: PLC0415

    data = json.loads(path.read_text(encoding="utf-8"))
    questions, earlier = [], {}
    for turn in data["turns"]:
        ident = f"H{turn['n']:03d}"
        before = earlier.setdefault(turn["chat"], [])
        question = _question(_plain_turn(turn), ident, "her", turn["language"], tuple(before[-HISTORY:]))
        questions.append(question)
        first = question.accept[0]
        reply = turn.get("history_reply") or first.sql or "UNSUPPORTED"
        before.append(Exchange(turn["question"], reply))
    return data, questions


def _plain_turn(turn: dict) -> dict:
    """A turn in the examiner's shapes (fyp_blind/fable, 2026-12-11) as the set reader takes it: {"clarify": ..} and
    {"unsupported": ..} become reply forms, a reply's must_any / must_not and the turn's not_repeat become checks."""
    accept, checks = [], dict(turn.get("checks", {}))
    for item in turn["accept"]:
        if "clarify" in item:
            accept.append({"reply": "CLARIFY"})
        elif "unsupported" in item:
            accept.append({"reply": "UNSUPPORTED"})
        elif "reply" in item:
            accept.append({"reply": item["reply"]})
            if item.get("must_any"):
                checks["reply_any"] = tuple(item["must_any"])
            if item.get("must_not"):
                checks["reply_not"] = tuple(checks.get("reply_not", ())) + tuple(item["must_not"])
        else:
            accept.append(item)
    if turn.get("not_repeat"):
        checks["not_repeat"] = True
    return {**turn, "accept": accept, "checks": checks}


class Account:
    """Her account on the dev database, read through the app (read-only role); never seeded, changed or removed."""

    def __init__(self, settings, model, user_id: int, today: date, storage: Path) -> None:
        from research.evaluation.wiring import build_evaluation  # noqa: PLC0415

        self.evaluation = build_evaluation(settings, model, today, storage)
        self.user_id, self.today = user_id, today
        self.names = self.evaluation.assistant.prompt_names(user_id)
        self.settings = settings

    def run(self, sql: str):
        from app.infrastructure.sql.query_rules import SqlGlotQueryRules  # noqa: PLC0415
        from app.infrastructure.sql.sql_guard import SqlGlotGuard  # noqa: PLC0415

        prepared = SqlGlotQueryRules().prepare(SqlGlotGuard().check(sql), self.names, self.today)
        return self.evaluation.assistant.run_query(self.user_id, prepared)

    def with_results(self, history):
        """The history with each query's result under it, as ft10 and ft11 were trained (history_results) and the
        app sends it with ASSISTANT_HISTORY_RESULTS on, whatever this machine's setting says."""
        return results_in_history(history, lambda sql: self.run(sql).rows)


def run(settings, model, path: Path = SET_FILE) -> list[dict]:
    from app.domain.assistant.prompt import Gender, build_prompt  # noqa: PLC0415

    data, questions = load(path)
    gender = Gender(data["speaker"])
    out = []
    with tempfile.TemporaryDirectory() as storage:
        account = Account(settings, model, data["account"], date.fromisoformat(data["today"]), Path(storage))
        for question in questions:
            history = account.with_results(question.history)
            if isinstance(model, ExpectedFt5Model):
                model.add(prompt_key(build_prompt(question.question, account.names, account.today, history,
                                                  gender=gender)), question)  # fmt: skip
            expected = tuple(account.run(a.sql) if a.sql else None for a in question.accept)
            outcome = account.evaluation.assistant.run_question(account.user_id, question.question, history, gender)
            score = scoring.score_question(question, outcome, expected)
            out.append({"id": question.id, "question": question.question, "behaviour": question.behaviour,
                        "right": score.correct, "why": score.reason, "reply": own_reply(outcome)})  # fmt: skip
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="expected")
    parser.add_argument("--base-url")
    parser.add_argument("--thinking", choices=["on", "off"], default="off")
    parser.add_argument("--prompt", choices=["current", "short"], default="current")
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--set", type=Path, default=SET_FILE)
    args = parser.parse_args(argv)
    from contextlib import nullcontext  # noqa: PLC0415

    from research.evaluation.short_prompt import short_instructions  # noqa: PLC0415
    from research.evaluation.wiring import load_settings  # noqa: PLC0415

    real = args.model != "expected"
    if real:
        check_model_host(args.base_url)
        if not args.yes:
            raise RefusedRun("A real model run needs --yes (on the pod, with her OK)")
    settings = load_settings()
    model = _pod_model(args, settings) if real else ExpectedFt5Model()
    started = datetime.now(UTC)
    with short_instructions() if args.prompt == "short" else nullcontext():
        found = run(settings, model, args.set)
    right = sum(r["right"] for r in found)
    by = Counter(r["behaviour"].split(":")[0] for r in found if not r["right"])
    print(f"{args.model} ({args.prompt} prompt): {right}/{len(found)} lines right")
    for r in found:
        if not r["right"]:
            print(f"  ✗ {r['id']} {r['question']!r}: {r['why']} | {str(r['reply'])[:140]}")
    print("wrong by kind:", dict(by.most_common()))
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"her-chats-{started.strftime('%Y%m%d-%H%M%S')}-{args.model}-{args.prompt}.json"
    path.write_text(json.dumps({"model": args.model, "prompt": args.prompt, "right": right, "of": len(found),
                                "lines": found}, ensure_ascii=False, indent=1), encoding="utf-8")  # fmt: skip
    print("Full results:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
