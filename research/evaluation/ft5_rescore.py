"""Score a saved fine-tune 5 run again, with the frozen keys and with her key fixes (data/ft5_key_fixes.json, approved
2026-11-26), side by side. Free: no model is called. Each saved query is run again as it was saved, on the same
seeded test users, so the frozen column must reproduce the saved scores exactly (any difference is printed and the
script fails).

    PYTHONPATH="backend;." backend/.venv/Scripts/python.exe -m research.evaluation.ft5_rescore
    ... -m research.evaluation.ft5_rescore --run results/ft5-....json --old155 results/2026....json
"""

import argparse
import json
import sys
import tempfile
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

from app.application.assistant.dtos import QuestionOutcome
from app.domain.assistant.answer import ModelReply, ReplyForm

from research.evaluation import ft5_scoring as scoring
from research.evaluation.ft5_run import (
    RESULTS_DIR,
    ExpectedFt5Model,
    _nothing,
    _remove,
    seeded,
)
from research.evaluation.ft5_sets import (
    load_behaviours,
    load_chats,
    load_key_fixes,
    load_names,
    load_users,
    with_key_fixes,
)
from research.evaluation.wiring import load_settings

SAVED_RUN = RESULTS_DIR / "ft5-20261125-102901-ft5.json"  # fine-tune 5's scored run (25 Nov)
SAVED_OLD155 = RESULTS_DIR / "20261125-103629-ft5.json"  # fine-tune 5 on the old 155 set
SQL_SETS = ("chats", "free", "names", "behaviours")
VERDICTS = {"chats": scoring.chats_verdict, "names": scoring.names_verdict, "behaviours": scoring.behaviours_verdict}


def saved_outcome(entry: dict, result) -> QuestionOutcome:
    """The saved reply as an outcome: its query's result (run again), or its reply form and text."""
    if entry["sql"] is not None:
        return QuestionOutcome(result, None, ())
    if entry["reply"] is None:
        return QuestionOutcome(None, None, ())
    form = ReplyForm(entry["reply"])
    last = next((a["output"] for a in reversed(entry["attempts"]) if a["output"]), "") or ""
    text = last.split(":", 1)[1].strip() if ":" in last else ""
    return QuestionOutcome(None, ModelReply(form, text), ())


def rescore(saved: dict, fixes: dict) -> dict[str, list[tuple]]:
    """set -> [(question, frozen right, fixed right)] for every saved SQL-step question."""
    users = load_users()
    chats = load_chats()
    questions = {("chats", t.id): t for c in chats for t in c.turns}
    questions |= {("free", t.id): t for c in chats for t in c.turns}
    questions |= {("names", q.id): q for q in load_names(users=users)}
    questions |= {("behaviours", q.id): q for q in load_behaviours()}
    by_user: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    for kind in SQL_SETS:
        for entry in saved[kind]:
            by_user[entry["user"]].append((kind, entry))

    from research.dataset.catalogue import (
        BATCH3_EXTENSION,
        BATCH4_EXTENSION,
        load_catalogue,
    )

    catalogue = load_catalogue(extension=(BATCH3_EXTENSION, BATCH4_EXTENSION))
    settings = load_settings()
    found: dict[str, list[tuple]] = defaultdict(list)
    for key, work in by_user.items():
        with tempfile.TemporaryDirectory() as storage:
            run = seeded(settings, ExpectedFt5Model(), users[key], Path(storage), catalogue)
            try:
                for kind, entry in work:
                    frozen = questions[(kind, entry["id"])]
                    fixed = with_key_fixes(frozen, "chats" if kind == "free" else kind, fixes)
                    result = run.evaluation.assistant.run_query(run.user_id, entry["sql"]) if entry["sql"] else None
                    outcome = saved_outcome(entry, result)
                    was = scoring.score_question(frozen, outcome, run.expected(frozen))
                    now = was
                    if fixed is not frozen:
                        expected = run.expected(fixed)
                        for accepted, gold in zip(fixed.accept[len(frozen.accept):], expected[len(frozen.accept):]):
                            if gold is not None and _nothing(gold) and not frozen.expect_empty:
                                raise ValueError(f"{frozen.id}: a key fix returns nothing: {accepted.sql}")
                        now = scoring.score_question(fixed, outcome, expected)
                    found[kind].append((frozen, entry, was.correct, now.correct))
            finally:
                _remove(run.evaluation, run.user_id)
    return found


def rescore_old155(saved: dict, fixes: dict) -> list[tuple[str, str, bool, bool]]:
    """The old 155 set: only reply-form fixes exist for it, so no query is run."""
    out = []
    for entry in saved["questions"]:
        extra = fixes.get(("old155", entry["id"]), ())
        if any(a.sql for a in extra):
            raise ValueError(f"{entry['id']}: old-set fixes may only accept reply forms")
        now = entry["correct"] or (entry["reply"] is not None and any(a.reply is not None and a.reply.value ==
                                                                      entry["reply"] for a in extra))  # fmt: skip
        out.append((entry["id"], entry["question"], entry["correct"], now))
    return out


def report(found: dict, old: list, fixes: dict) -> tuple[str, list[str]]:
    lines, problems = ["| set | frozen keys | with her key fixes |", "|---|---|---|"], []
    for kind in SQL_SETS:
        rows = found[kind]
        for question, entry, was, _ in rows:
            if was != entry["correct"]:
                problems.append(f"{kind} {question.id}: saved {entry['correct']}, scored again {was}")
        cells = []
        for column in (2, 3):
            right = sum(r[column] for r in rows)
            cell = f"{right}/{len(rows)}"
            if kind in VERDICTS:
                verdict = VERDICTS[kind]([(r[0], _score(r[column])) for r in rows])
                cell += (" PASS" if verdict.passed else " FAIL") + "<br>" + "<br>".join(v.strip() for v in
                                                                                      verdict.lines)  # fmt: skip
            cells.append(cell)
        title = {"free": "chats, free-running (not judged)"}.get(kind, kind)
        lines.append(f"| {title} | {cells[0]} | {cells[1]} |")
    if old:
        lines.append(f"| old 155 | {sum(r[2] for r in old)}/{len(old)} | {sum(r[3] for r in old)}/{len(old)} |")
    lines += ["", "Questions the fixes turn right:", ""]
    for kind in SQL_SETS:
        lines += [f"- {kind} {q.id}: {q.question}" for q, _, was, now in found[kind] if now and not was]
    lines += [f"- old 155 {ident}: {text}" for ident, text, was, now in old if now and not was]
    lines += ["", "Fixed keys the saved answers still fail:", ""]
    fixed_ids = {(s, i) for s, i in fixes}
    for kind in SQL_SETS:
        set_name = "chats" if kind == "free" else kind
        lines += [f"- {kind} {q.id}: {q.question}" for q, _, _, now in found[kind]
                  if (set_name, q.id) in fixed_ids and not now]  # fmt: skip
    return "\n".join(lines), problems


def _score(correct: bool):
    from research.evaluation.scoring import Score

    return Score(correct, correct, "")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score a saved ft5 run with the frozen keys and with the key fixes.")
    parser.add_argument("--run", type=Path, default=SAVED_RUN)
    parser.add_argument("--old155", type=Path, default=SAVED_OLD155)
    args = parser.parse_args(argv)
    fixes = load_key_fixes()
    found = rescore(json.loads(args.run.read_text(encoding="utf-8")), fixes)
    old = rescore_old155(json.loads(args.old155.read_text(encoding="utf-8")), fixes) if args.old155 else []
    text, problems = report(found, old, fixes)
    print(text)
    if problems:
        print("\nThe frozen keys did not reproduce the saved scores:\n" + "\n".join(problems))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
