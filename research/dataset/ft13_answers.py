"""Answer lines for the ft13 query chats: every chat of drafts_queries.txt (bought most, ordinals, subscriptions) and
drafts_answers.txt (why so much, budget rows, ghayro, typos) ends in a query, and each gets its answer drafted on the
app's own answer prompt, as ft12_answers does (ft11_answers' steps): the chat's query runs on its seeded user, with
the hand-entered subscriptions of ft13_batch added, and a recording model keeps the answer prompt. Genders by
position. None is approved until she has reviewed it.

    python -m research.dataset.ft13_answers --inputs   # -> raw/ft13/answer_inputs.json
    python -m research.dataset.ft13_answers --check    # each draft in raw/ft13/answers.json through the app
    python -m research.dataset.ft13_answers --build    # -> data/ft13/answers_{train,validation}.jsonl
"""

import argparse
import json
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_chats as c
from research.dataset import ft11_answers as a
from research.dataset import ft13_batch

RAW = ft13_batch.RAW_DIR
INPUTS, WRITTEN = RAW / "answer_inputs.json", RAW / "answers.json"
OUT = build.DATA_DIR / "ft13"
JOBS_FILES = (RAW / "jobs_queries.jsonl", RAW / "jobs_answers.jsonl", RAW / "jobs_budgets.jsonl")


def items(jobs_files: tuple = JOBS_FILES, recorded: Path = INPUTS) -> tuple[str, ...]:
    """Every chat that passed the app's checks and whose last turn is a query. The answer's gender goes by position
    (ft11_answers), so the chats already recorded keep their order and a chat that passes later joins at the end:
    an answer drafted in one gender never moves to another. The others in file order."""
    found = [job["id"] for path in jobs_files for job in c.read_jobs(path)
             if job["passed"] and job["turns"][-1]["gold_reply"].lstrip().upper().startswith(("SELECT", "WITH"))]  # fmt: skip
    before = [x["id"] for x in json.loads(recorded.read_text(encoding="utf-8"))] if recorded.exists() else []
    kept = [ident for ident in before if ident in found]
    return (*kept, *(ident for ident in found if ident not in kept))


TITLES = {"boughtmost": "Bought most / spent most on", "ordinals": "The 2nd, 3rd ... one", "subs": "Subscriptions",
          "why": "Why so much (reasons: lines, receipts, the biggest ones)", "budgetrows": "Every budget",
          "ghayro": "\"W ghayro?\" (the next ones)", "typos": "Typed with a typo (the answer uses the right name)",
          "budgets": "Spent on a category this month: the budget when it has one, else the spending"}  # fmt: skip


def review_section(doubts: Path = RAW / "answers_doubts.md") -> str:
    """Her review of the answers: by part, each with its question and the user's gender; the writer's doubts first."""
    found = json.loads(INPUTS.read_text(encoding="utf-8"))
    written = json.loads(WRITTEN.read_text(encoding="utf-8"))
    lines = ["", f"## The answers to these chats ({len(written)})", "",
             "Each: the question, then the answer the model learns to write from the query's result (the numbers are",
             "checked by the app). Name only the wrong ones.", ""]  # fmt: skip
    if doubts.exists():
        lines += ["### The writer's doubts", "", *doubts.read_text(encoding="utf-8").splitlines()[1:], ""]
    for part, title in TITLES.items():
        mine = [x for x in found if x["id"].split("-")[1] == part and written.get(x["id"])]
        lines += [f"### {title} ({len(mine)})", ""]
        lines += [f"- `{x['id']}` ({x['gender']}) **{x['question']}** → {written[x['id']]}" for x in mine]
        lines.append("")
    return "\n".join(lines)


def run_args() -> dict:
    return {"items": items(), "jobs_files": JOBS_FILES, "talk_jobs": None, "retired": frozenset(),
            "after_seed": ft13_batch.add_hand_subscriptions, "what_else": True}  # fmt: skip


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inputs", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--build", action="store_true")
    args = parser.parse_args(argv)
    if args.inputs:
        print(a.inputs(INPUTS, **run_args()))
    elif args.check:
        print(a.check(INPUTS, WRITTEN, **run_args()))
    else:
        print(a.build_lines(INPUTS, WRITTEN, OUT, "ft13/answers"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
