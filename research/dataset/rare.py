"""Batch 5 pre-flight set 16: rare behaviours topped up to about 40 lines each (approved 2026-11-24), the reask way.

    python -m research.dataset.rare --plan      # -> raw/batch5/rare/plan.json (lines and the users they move to)
    python -m research.dataset.rare --prepare   # seed each user, run every target as the app would (the BUILDER)
    python -m research.dataset.rare --replay    # -> data/batch5/rare_{split}.jsonl

Her approved first-message lines of a thin behaviour are asked again, word for word, by other users of the same
split and gender (reask.py's rules and its pieces): no shop or item named, no literal date, the bills clause
rebuilt for the new user (and rebuilding it for the line's own user must give its SQL back); the pharmacy question
back only to users with the same two pharmacies (its reply is then the same). Behaviours: the weekend against the
weekdays, by day of the week, a monthly trend, the smallest receipt, LBP only ("bel lira"), and the pharmacy rule.
Each gets TOPUP more lines with an answer (an empty one is left out). "That shop / the other one / there" are
chats: they are planned in the chat-gaps way, not here.
"""

import argparse
import json
import random
import re
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import date
from pathlib import Path

from app.domain.assistant.prompt import UserNames, build_prompt

from research.dataset import batch5, build, chat_gaps, reask, test_copies
from research.dataset.answers_build import REJECTED
from research.dataset.kinds import _not_bills
from research.dataset.pharmacies import BOTH
from research.dataset.rerender import read_prompt
from research.dataset.users import gender_of, remove_user, seed_user
from research.dataset.words import _rows, users

RAW_DIR = build.RAW_DIR / "batch5" / "rare"
PLAN_FILE = RAW_DIR / "plan.json"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
DATA_DIR = build.DATA_DIR / "batch5"
SEED = "fyp-dataset/batch5-rare"
SOURCES = ("{split}.jsonl", "batch2/{split}.jsonl", "batch2/extras_{split}.jsonl", "batch3/{split}.jsonl",
           "batch4/{split}.jsonl", *(f"batch5/{p}_{{split}}.jsonl" for p in (
               "kinds", "kinds_more", "shortcuts", "pharmacies", "lira", "new_kinds", "how_often", "months")))  # fmt: skip
TOPUP = {"weekend": 18, "day of week": 23, "monthly trend": 16, "smallest receipt": 21, "LBP only": 4,
         "pharmacy rule": 21}  # fmt: skip
PLANNED = 2.0  # jobs planned per line wanted: an empty answer is left out
PER_LINE = 6  # a line on at most this many other users, so a behaviour is not one question many times
PHARMACY_BACK = (f"CLARIFY: azdak {BOTH[0]} aw {BOTH[1]}?", f"CLARIFY: {BOTH[0]} or {BOTH[1]}?")


class RareError(ValueError):
    """A line or job that breaks the set's rules."""


def behaviour(sql: str) -> str | None:
    if sql in PHARMACY_BACK:
        return "pharmacy rule"
    if "ISODOW FROM receipt_date) IN (6, 7)" in sql:
        return "weekend"
    if "FMDay" in sql:
        return "day of week"
    if re.search(r"ORDER BY total(_usd)? ASC", sql):
        return "smallest receipt"
    if "currency = 'LBP'" in sql:
        return "LBP only"
    if "date_trunc('month', receipt_date) AS month" in sql and re.search(r"INTERVAL '([3-9]|1[0-2]) month", sql):
        return "monthly trend"
    return None


def candidates(data_dir: Path = build.DATA_DIR) -> list[dict]:
    """Her approved first-message lines of the thin behaviours that name no shop and no item."""
    data = {n: d for n, _, d in users()}
    found, seen = [], set()
    for source in SOURCES:
        for split in ("train", "validation"):
            path = data_dir / source.format(split=split)
            if not path.exists():
                continue
            for row in map(json.loads, path.read_text(encoding="utf-8").splitlines()):
                labels, sql = row["labels"], row["messages"][1]["content"]
                kind = behaviour(sql)
                parts = read_prompt(row["messages"][0]["content"])
                q = parts.question
                if kind is None or parts.history or labels.get("history") or reask._DATE.search(sql):
                    continue
                if any(reask._said(w, q) for w in REJECTED) or any(reask._said(v, q) for v in parts.names.vendors
                                                                   if not v.startswith("Pharmacie")):  # fmt: skip
                    continue
                if labels["user"] not in data or (labels["user"], q) in seen:
                    continue
                if reask._BILLS.sub(lambda m: _not_bills(data[labels["user"]]), sql) != sql:
                    continue  # its bills clause is not its user's own: not moved
                if kind != "pharmacy rule" and reask._NAMED.search(reask._BILLS.sub("", sql).replace(reask._BOTH_PHARMACIES, "")):
                    continue
                seen.add((labels["user"], q))
                category = reask._CATEGORY.search(sql)
                found.append({"behaviour": kind, "source": source.split("{")[0] or "batch1", "spec": labels["spec"],
                              "split": split, "user": labels["user"], "question": q, "sql": sql,
                              "language": labels["language"], "template": labels["template"],
                              "category": category.group(1).replace("''", "'") if category else None,
                              "pharmacies": kind == "pharmacy rule" or reask._BOTH_PHARMACIES in sql,
                              "late": reask._LATE in sql})  # fmt: skip
    return found


def plan(data_dir: Path = build.DATA_DIR) -> list[dict]:
    """Per behaviour, its lines in turn, each on another user that fits (the least used first), until about PLANNED
    times its top-up is planned."""
    rng = random.Random(SEED)
    people = users()
    pool = candidates(data_dir)
    asked = {(c["user"], c["question"]) for c in pool}
    used, jobs = Counter(), []
    for kind, wanted in TOPUP.items():
        lines = [c for c in pool if c["behaviour"] == kind]
        if not lines:
            raise RareError(f"no line of {kind!r} can move")
        target, turn, stuck = round(wanted * PLANNED), 0, 0
        planned, per_line = 0, Counter()
        while planned < target and stuck < len(lines):
            c = lines[turn % len(lines)]
            turn += 1
            fits = [(n, d) for n, s, d in people if reask._fits(c, n, s, d, asked)] if per_line[c["spec"], c["question"]] < PER_LINE else []
            if not fits:
                stuck += 1
                continue
            stuck = 0
            per_line[c["spec"], c["question"]] += 1
            rng.shuffle(fits)
            fits.sort(key=lambda f: used[f[0]])
            number, d = fits[0]
            used[number] += 1
            asked.add((number, c["question"]))
            planned += 1
            jobs.append({"job_id": f"b5-rare-{c['split'][0]}-{len(jobs)}", "behaviour": kind, "user": number,
                         "split": c["split"], "today": d.today.isoformat(), "language": c["language"],
                         "template": c["template"], "from_spec": c["spec"], "from_user": c["user"],
                         "question": c["question"], "target": reask._target(c, d)})  # fmt: skip
    return jobs


def check(jobs: list[dict]) -> None:
    for job in jobs:
        if gender_of(job["user"]) != gender_of(job["from_user"]) or job["user"] == job["from_user"]:
            raise RareError(f"{job['job_id']}: moved to a user of another gender, or not moved")
        if behaviour(job["target"]) != job["behaviour"]:
            raise RareError(f"{job['job_id']}: its target is not a {job['behaviour']} one")
        if "abssat" in job["question"].lower():
            raise RareError(f"{job['job_id']}: abssat")


def prepare(jobs_file: Path = JOBS_FILE) -> list[dict]:
    """The BUILDER's step: names and rows, each user seeded and removed."""
    jobs = plan()
    check(jobs)
    settings = build.load_settings()
    if not settings.readonly_database_url:
        raise ValueError("Prepare requires the configured read-only database role")
    guard, rules = build.SqlGlotGuard(), build.SqlGlotQueryRules()
    data = {n: d for n, _, d in users()}
    for number in sorted({j["user"] for j in jobs}):
        user = data[number].user
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, build.ExpectedAnswersModel([]), user.today, Path(storage))
            user_id = seed_user(services, user)
            try:
                names = services.assistant.prompt_names(user_id)
                for job in (j for j in jobs if j["user"] == number):
                    job["names"] = asdict(names)
                    if job["target"].startswith("CLARIFY:"):
                        job["rows"] = None  # a question back has no rows
                        continue
                    job["rows"] = _rows(services.assistant.run_query(user_id, rules.prepare(
                        guard.check(job["target"]), names, user.today)))  # fmt: skip
            finally:
                remove_user(services, user_id)
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in jobs), encoding="utf-8")
    return jobs


def replay(jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR, held_out=None) -> dict:
    jobs = [json.loads(line) for line in jobs_file.read_text(encoding="utf-8").splitlines()]
    same = ("job_id", "user", "question", "target")
    if [{k: j[k] for k in same} for j in jobs] != [{k: j[k] for k in same} for j in plan()]:
        raise RareError("the saved jobs are not the plan: prepare again")
    held_out = test_copies.test_texts() if held_out is None else held_out  # the agreed copy rule (2026-11-24)
    out, kept, copies = {"train": [], "validation": []}, Counter(), 0
    for job in jobs:
        if job["rows"] == 0 or kept[job["behaviour"]] >= TOPUP[job["behaviour"]]:
            continue
        if test_copies.copies(job["question"], held_out):
            copies += 1
            continue
        kept[job["behaviour"]] += 1
        prompt = build_prompt(job["question"], UserNames(**job["names"]), date.fromisoformat(job["today"]), (),
                              gender=gender_of(job["user"]))  # fmt: skip
        labels = {"template": job["template"], "kind": "clarify" if job["target"].startswith("CLARIFY") else "sql",
                  "language": job["language"], "user": job["user"], "split": job["split"], "spec": job["job_id"],
                  "result_rows": job["rows"], "part": "rare", "rare": job["behaviour"], "from_spec": job["from_spec"],
                  "from_user": job["from_user"]}  # fmt: skip
        out[job["split"]].append({"messages": [{"role": "user", "content": prompt},
                                               {"role": "assistant", "content": job["target"]}], "labels": labels})
    chats, chat_copies = chat_examples([json.loads(line) for line in CHATS_FILE.read_text(encoding="utf-8").splitlines()],
                                       held_out) if CHATS_FILE.exists() else ([], 0)  # fmt: skip
    for example in chats:
        out[example["labels"]["split"]].append(example)
        kept[example["labels"]["chat_kind"]] += 1
    copies += chat_copies
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"rare_{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                     encoding="utf-8")  # fmt: skip
    wanted = {**TOPUP, **CHAT_TOPUP}
    return {"kept": dict(kept), "short of the top-up": {k: v - kept[k] for k, v in wanted.items() if kept[k] < v},
            "copies of test questions, dropped": copies}


# --- the chats: "there" (G2A), "the other one" (G2B), "that restaurant" (G4) ---

CHAT_TOPUP = {"G2A": 19, "G2B": 20, "G4": 12}  # examples; each chat gives her 4 versions
CHATS_FILE = RAW_DIR / "chats.jsonl"


def _approved_chats() -> dict[tuple[str, str], str]:
    """Her reviewed chat-gap chats of the three kinds, by (kind, what the new turn means): a chat to copy lines from."""
    found = {}
    for job in chat_gaps.load_jobs():
        if job["kind"] in CHAT_TOPUP:
            found.setdefault((job["kind"], job["turns"][-1]["say"]), job["job_id"])
    return found


def plan_chats() -> list[dict]:
    """New chats of the three kinds on her other approved first turns, kept only when the new turn means exactly
    what one of her reviewed chats' does: its four versions are then used, word for word (no shop is named in them)."""
    stored = batch5.load_stored()
    n7 = [chat_gaps._first_from_n7(rows) for _, rows in sorted(chat_gaps._n7_rows().items())]
    approved = _approved_chats()
    used = {j["turns"][0]["spec"] for j in chat_gaps.load_jobs()}
    jobs = []
    for kind, wanted in CHAT_TOPUP.items():
        rng = random.Random(f"{SEED}/{kind}")
        made = 0
        for split, numbers in (("train", batch5.TRAIN), ("validation", batch5.VALIDATION)):
            for number in numbers:
                for _ in range(6):
                    if made * 4 >= wanted * PLANNED:
                        break
                    job = chat_gaps._job(kind, number, split, stored, n7, used, rng)
                    if not job or (kind, job["turns"][-1]["say"]) not in approved:
                        continue
                    used.add(job["turns"][0]["spec"])
                    job["job_id"] = f"b5-rare-c-{len(jobs)}"
                    job["versions_from"] = approved[(kind, job["turns"][-1]["say"])]
                    jobs.append(job)
                    made += 1
    return jobs


def prepare_chats(jobs_file: Path = CHATS_FILE) -> list[dict]:
    """The BUILDER's step, as chat_gaps.prepare: names and each new SQL's rows."""
    jobs = plan_chats()
    settings = build.load_settings()
    if not settings.readonly_database_url:
        raise ValueError("Prepare requires the configured read-only database role")
    guard, rules = build.SqlGlotGuard(), build.SqlGlotQueryRules()
    for number in sorted({j["user"] for j in jobs}):
        user = batch5.user_data(number).user
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, build.ExpectedAnswersModel([]), user.today, Path(storage))
            user_id = seed_user(services, user)
            try:
                names = services.assistant.prompt_names(user_id)
                for job in (j for j in jobs if j["user"] == number):
                    job["names"] = asdict(names)
                    for turn in job["turns"]:
                        if turn.get("kind") == "sql":
                            turn["rows"] = _rows(services.assistant.run_query(user_id, rules.prepare(
                                guard.check(turn["reply"]), names, user.today)))  # fmt: skip
            finally:
                remove_user(services, user_id)
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in jobs), encoding="utf-8")
    return jobs


def chat_examples(jobs: list[dict], held_out) -> tuple[list[dict], int]:
    """Her four versions on each new chat (chat_gaps.examples), up to each kind's top-up; copies dropped."""
    reviewed = json.loads(chat_gaps.REVIEWED.read_text(encoding="utf-8"))
    versions = {j["job_id"]: reviewed[j["versions_from"]] for j in jobs}
    out, kept, copies = [], Counter(), 0
    for example in chat_gaps.examples(jobs, versions):
        kind = example["labels"]["chat_kind"]
        if kept[kind] >= CHAT_TOPUP[kind]:
            continue
        if test_copies.copies(read_prompt(example["messages"][0]["content"]).question, held_out):
            copies += 1
            continue
        kept[kind] += 1
        example["labels"] = {**example["labels"], "part": "rare", "rare": kind}
        out.append(example)
    return out, copies


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--plan", "--prepare", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.plan:
        jobs = plan()
        check(jobs)
        PLAN_FILE.parent.mkdir(parents=True, exist_ok=True)
        PLAN_FILE.write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
        print(len(jobs), "jobs:", dict(Counter((j["behaviour"], j["split"]) for j in jobs)))
        chats = plan_chats()
        print(len(chats), "chats:", dict(Counter((j["kind"], j["split"]) for j in chats)))
    elif args.prepare:
        print(len(prepare()), "jobs and", len(prepare_chats()), "chats prepared")
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
