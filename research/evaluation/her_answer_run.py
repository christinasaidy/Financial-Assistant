"""Her answer-sentence checks: a chat file asked through the app's whole Beta flow, scoring what the answer says.

Her 12-10 app test found answers that drop rows (7 budgets, 6 listed), echo her typos ("Pepsu", "sparking water"),
say words she never said ("lal groceries"), mix languages, or list the first item again after "w ghayro". The query
step can be right while the sentence is wrong, so her_chat_run cannot see these. This runner asks each turn that has
an "answer" block through AssistantService._answer (SQL step, guard, read-only query, answer step and number check)
on her account, with the chat's expected earlier turns as history (results under queries, last 6), and checks:

- "must": facts that must all be said, each as "a|b" (any one spelling counts);
- "must_not": fragments that must not appear;
- "one_language": the answer is not a mix of English and Arabizi.

Turns without an "answer" block are history only. Nothing is saved (no conversation, no turn).

    backend/.venv/Scripts/python.exe -X utf8 -m research.evaluation.her_answer_run --set FILE --model ft13 \
        --base-url http://localhost:8100/v1 --yes [--prompt short]
"""

import argparse
import json
import sys
import tempfile
from datetime import date
from pathlib import Path

from research.evaluation.ft5_scoring import _fold, language_of
from research.evaluation.her_chat_run import HISTORY, Account, load


def check(block: dict, text: str) -> list[str]:
    """What is wrong with one answer ([] when right)."""
    folded = _fold(text)
    wrong = [f"does not say {fact}" for fact in block.get("must", ())
             if not any(_fold(option) in folded for option in fact.split("|"))]
    wrong += [f"says {bad!r}" for bad in block.get("must_not", ()) if _fold(bad) in folded]
    if block.get("one_language") and language_of(text) == "mixed":
        wrong.append("mixes English and Arabizi")
    return wrong


def with_shown(history) -> tuple:
    """Each earlier query's first rows as what its answer showed (2026-12-13). The app saves every answer it shows, and
    "w ghayro?" leaves out the names already shown (follow_ups.rest_of); without them the app took nothing as shown and
    gave the model the whole list from the top again (ft13's H009 / H011 runs). The history's result line holds the
    rows a right answer names (prompt.history_result: the first rows, and how many more)."""
    from dataclasses import replace  # noqa: PLC0415

    return tuple(replace(e, shown=e.result) if e.result and e.result != "nothing found" and not e.shown else e
                 for e in history)  # fmt: skip


def run(settings, model, path: Path, every: bool = False) -> list[dict]:
    from app.domain.assistant.prompt import Gender  # noqa: PLC0415

    data, questions = load(path)
    turns = {f"H{t['n']:03d}": t for t in data["turns"]}
    gender = Gender(data["speaker"])
    out = []
    with tempfile.TemporaryDirectory() as storage:
        account = Account(settings, model, data["account"], date.fromisoformat(data["today"]), Path(storage))
        service = account.evaluation.assistant
        for question in questions:
            block = turns[question.id].get("answer")
            if not block and not every:
                continue
            block = block or {}
            history = with_shown(account.with_results(question.history))[-HISTORY:]
            try:
                text, details = service._answer(account.user_id, question.question, history, 0, gender)
                wrong = check(block, text)
            except Exception as exc:  # the model unreachable, a failed query: reported, never counted right
                text, wrong = "", [f"failed: {type(exc).__name__}: {exc}"[:200]]
                details = None
            out.append({"id": question.id, "question": question.question, "answer": text, "right": not wrong,
                        "why": "; ".join(wrong), "sql": getattr(details, "sql", None)})
            print(f"{question.id} {'ok' if not wrong else 'WRONG'}", flush=True)
    return out


def main(argv: list[str] | None = None) -> int:
    from types import SimpleNamespace  # noqa: PLC0415

    from research.evaluation.ft5_run import _pod_model, check_model_host  # noqa: PLC0415
    from research.evaluation.short_prompt import short_instructions  # noqa: PLC0415
    from research.evaluation.wiring import load_settings  # noqa: PLC0415

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--set", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--prompt", choices=["current", "short"], default="short")
    parser.add_argument("--yes", action="store_true", help="a real model run (on the pod, with her OK)")
    parser.add_argument("--all", action="store_true", help="answer every turn, to read what the app says (no block = no check)")
    args = parser.parse_args(argv)
    if not args.yes:
        print("A real model run needs --yes (on the pod, with her OK)", file=sys.stderr)
        return 2
    check_model_host(args.base_url)
    settings = load_settings()
    model = _pod_model(SimpleNamespace(base_url=args.base_url, model=args.model, thinking="off", prompt=args.prompt),
                       settings)
    if args.prompt == "short":
        with short_instructions():
            found = run(settings, model, args.set, args.all)
    else:
        found = run(settings, model, args.set, args.all)
    right = sum(r["right"] for r in found)
    print(f"{args.model} ({args.prompt} prompt): {right}/{len(found)} answers right")
    for r in found:
        if not r["right"]:
            print(f"  ✗ {r['id']} {r['question']!r}: {r['why']} | {r['answer'][:160]!r}")
    out = Path(__file__).resolve().parent / "results" / f"her-answers-{args.set.stem}-{args.model}-{args.prompt}{'-all' if args.all else ''}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print("Full results:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
