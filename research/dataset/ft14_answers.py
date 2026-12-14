"""Answer lines for ft14 G7 (2026-12-13): the answer step, from her 12-10 app test of ft12 and the A04 answer test
(reports/ft14_checklist.md G7). Each chat of drafts_g7.txt ends in a query, and so do the #28 chats of drafts_g8.txt
(a subscription paid with no receipt); each gets its answer written on the app's own answer prompt, as ft13_answers
does (ft11_answers' steps): the chat's query runs on its seeded user, with ft13_batch's hand-entered subscriptions,
and a recording model keeps the prompt. Each answer speaks to its user's own gender. The #28 answers are hers
(approved 12-13, raw/ft14/answers_subonly.json); G7's were approved 12-13 with one edit. G7b (12-13, the must-pass
answer points with no ft14 data: her typos echoed, "ghayro" after a top 3 or an ordinal) waits for her review.

    python -m research.dataset.ft14_answers --inputs   # -> raw/ft14/answer_inputs.json
    python -m research.dataset.ft14_answers --check    # each answer in raw/ft14/answers.json through the app
    python -m research.dataset.ft14_answers --build    # -> data/ft14/answers_{train,validation}.jsonl
"""

import argparse
import json
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_chats as c
from research.dataset import ft11_answers as a
from research.dataset import ft13_batch
from research.dataset import ft14_batch

RAW = ft14_batch.RAW_DIR
INPUTS, WRITTEN = RAW / "answer_inputs.json", RAW / "answers.json"
SUBONLY = RAW / "answers_subonly.json"
OUT = build.DATA_DIR / "ft14"
JOBS_FILES = (RAW / "jobs_g7.jsonl", RAW / "jobs_g8.jsonl", RAW / "jobs_g7b.jsonl", RAW / "jobs_g9.jsonl", RAW / "jobs_g11.jsonl", RAW / "jobs_g12.jsonl")  # g9: ft15 presentation


def items(jobs_files: tuple = JOBS_FILES) -> tuple[str, ...]:
    """Every G7 and G7b chat, and the G8 chats whose last turn reads a subscription with no receipt (#28), that passed."""
    return tuple(job["id"] for path in jobs_files for job in c.read_jobs(path)
                 if job["passed"] and (job["id"].startswith(("t14-g7-", "t14-g7b-", "t15-g9-", "t15-g11-", "t15-g12-ghayroone-")) or job["part"] == "subonly")
                 and job["turns"][-1]["gold_reply"].lstrip().upper().startswith(("SELECT", "WITH")))  # fmt: skip


def genders(jobs_files: tuple = JOBS_FILES) -> dict[str, str]:
    from research.dataset.users import gender_of  # noqa: PLC0415

    return {job["id"]: gender_of(int(job["user"])).value for path in jobs_files for job in c.read_jobs(path)}


def run_args() -> dict:
    return {"items": items(), "jobs_files": JOBS_FILES, "talk_jobs": None, "retired": frozenset(),
            "after_seed": ft13_batch.add_hand_subscriptions, "what_else": True, "genders": genders()}  # fmt: skip


def her_answers(path: Path = SUBONLY) -> dict[str, str]:
    """Her approved #28 answers by chat id (the questions as she edited them)."""
    return {x["chat"]: x["answer"] for x in json.loads(path.read_text(encoding="utf-8"))["answers"]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--inputs", "--check", "--build"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.inputs:
        print(a.inputs(INPUTS, **run_args()))
    elif args.check:
        print(a.check(INPUTS, WRITTEN, **run_args()))
    else:
        print(a.build_lines(INPUTS, WRITTEN, OUT, "ft14/answers"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
