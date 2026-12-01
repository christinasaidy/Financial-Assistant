"""Batch 5 pre-flight set 15: questions from users with short lists (users.SHORT_USERS, 60-67), prepare and replay.

    python -m research.dataset.short_lists_build --prepare   # seed each user, run every SQL gold as the app would
    python -m research.dataset.short_lists_build --replay    # -> data/batch5/short_lists_{split}.jsonl

The WRITER's jobs (raw/batch5/short_lists/jobs.jsonl: questions about names on the user's lists, can't-find
CLARIFYs for names that are not, and the "(none yet)" users 61 / 65) are built on the app's own lists for the user
(prompt_names after seeding). Every SQL gold runs through the app on the seeded user (removed after). An empty answer
is left out, as in every part, with one exception (the lead, 2026-11-24): user 61 has no receipts, and its total
questions keep their SQL although the result is empty (the app shows its "no receipts" message; the question step
still writes the SQL). A line copying a test question is dropped (test_copies: ft5_leak's rule).
"""

import argparse
import json
import tempfile
from collections import Counter
from dataclasses import asdict
from datetime import date
from pathlib import Path

from app.domain.assistant.prompt import UserNames, build_prompt

from research.dataset import build, test_copies
from research.dataset.batch4 import load_batch4_catalogue
from research.dataset.users import NO_RECEIPTS, SHORT_USERS, gender_of, make_short_user, remove_user, seed_user

RAW_DIR = build.RAW_DIR / "batch5" / "short_lists"
WRITER_JOBS = RAW_DIR / "jobs.jsonl"  # the WRITER's
PREPARED = RAW_DIR / "prepared.jsonl"
DATA_DIR = build.DATA_DIR / "batch5"


class ShortListError(ValueError):
    pass


def load(path: Path = WRITER_JOBS) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def prepare(jobs_file: Path = WRITER_JOBS, out: Path = PREPARED) -> list[dict]:
    jobs = load(jobs_file)
    if bad := sorted({j["user"] for j in jobs} - set(SHORT_USERS)):
        raise ShortListError(f"users not in SHORT_USERS: {bad}")
    for job in jobs:
        if SHORT_USERS[job["user"]][0] != job["split"]:
            raise ShortListError(f"{job['job_id']}: user {job['user']} is {SHORT_USERS[job['user']][0]}")
    settings = build.load_settings()
    if not settings.readonly_database_url:
        raise ValueError("Prepare requires the configured read-only database role")
    guard, rules = build.SqlGlotGuard(), build.SqlGlotQueryRules()
    catalogue = load_batch4_catalogue()
    for number in sorted({j["user"] for j in jobs}):
        user = make_short_user(catalogue, number)
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, build.ExpectedAnswersModel([]), user.today, Path(storage))
            user_id = seed_user(services, user)
            try:
                names = services.assistant.prompt_names(user_id)
                for job in (j for j in jobs if j["user"] == number):
                    job["names"], job["today"] = asdict(names), user.today.isoformat()
                    if job["gold"].startswith("SELECT"):
                        result = services.assistant.run_query(user_id, rules.prepare(guard.check(job["gold"]), names,
                                                                                     user.today))  # fmt: skip
                        job["rows"] = sum(1 for row in result.rows if any(v not in (None, 0) for v in row))
                    else:
                        job["rows"] = None
            finally:
                remove_user(services, user_id)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in jobs), encoding="utf-8")
    return jobs


def kept(job: dict) -> bool:
    """An SQL line with an answer; or user 61's (no receipts) SQL lines, whose empty result is the point."""
    return not job["gold"].startswith("SELECT") or bool(job["rows"]) or job["user"] in NO_RECEIPTS


def replay(prepared_file: Path = PREPARED, jobs_file: Path = WRITER_JOBS, out_dir: Path = DATA_DIR,
           held_out: tuple[str, ...] | None = None) -> dict:  # fmt: skip
    prepared = load(prepared_file)
    same = ("job_id", "user", "split", "language", "question", "gold")
    if [{k: j[k] for k in same} for j in prepared] != [{k: j[k] for k in same} for j in load(jobs_file)]:
        raise ShortListError("the prepared jobs are not the WRITER's jobs: prepare again")
    held_out = test_copies.test_texts() if held_out is None else held_out
    out, empty, near = {"train": [], "validation": []}, [], 0
    for job in prepared:
        if not kept(job):
            empty.append(job["job_id"])
            continue
        if test_copies.copies(job["question"], held_out):
            near += 1
            continue
        prompt = build_prompt(job["question"], UserNames(**job["names"]), date.fromisoformat(job["today"]), (),
                              gender=gender_of(job["user"]))  # fmt: skip
        kind = "sql" if job["gold"].startswith("SELECT") else "clarify"
        labels = {"template": f"SL-{job['kind']}", "kind": kind, "language": job["language"], "user": job["user"],
                  "split": job["split"], "spec": job["job_id"], "part": "short_lists", "asks": job["asks"],
                  "period": job["period"], "result_rows": job["rows"]}  # fmt: skip
        out[job["split"]].append({"messages": [{"role": "user", "content": prompt},
                                               {"role": "assistant", "content": job["gold"]}], "labels": labels})
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"short_lists_{split}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {split: dict(sorted(Counter(r["labels"]["template"] for r in rows).items())) for split, rows in out.items()} | {
        "empty, left out": empty, "near test questions, dropped": near,
        "kept although empty (user 61)": sorted(r["labels"]["spec"] for rows in out.values() for r in rows
                                                if r["labels"]["kind"] == "sql" and not r["labels"]["result_rows"])}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.prepare:
        jobs = prepare()
        print(len(jobs), "jobs; SQL with no answer:", [j["job_id"] for j in jobs if j["rows"] == 0])
    else:
        print(json.dumps(replay(), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
