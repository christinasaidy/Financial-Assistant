"""Batch 5: the thin new kinds asked again by other users (plan item A1, 2026-11-23; PROGRESS.md "re-asked").

    python -m research.dataset.reask --plan      # the lines and the users they move to
    python -m research.dataset.reask --prepare   # seed each user, run every target as the app would -> jobs.jsonl
    python -m research.dataset.reask --replay    # -> data/batch5/reask_{split}.jsonl

The new kinds (part 4's N1-N12, the shortcuts' L3 / L5, the pharmacies' PH3) have only a few dozen approved lines
each. The lines that name no shop and no item are asked again, word for word, by other users of the same split,
as the named months were (months.py): each line on up to 3 other users, the first 2 with an answer are kept.

- Only her approved lines: the kinds, kinds_more, shortcuts and pharmacies data (no earlier turn, no rejected
  spelling, no shop name in the question);
- the SQL has no shop, item or brand filter and no literal date; the one user-specific part, the bills and
  subscriptions left out ("category <> 'Utilities' AND vendor NOT IN (...)"), is rebuilt for the new user
  (kinds._not_bills), and rebuilding it for the line's own user must give the line's SQL back;
- a category filter moves only to users who have that category; "all the pharmacies" (PH3) only to users whose
  pharmacies are the same two; "the end of this month" (from the 21st) only to users whose today is the 21st or
  later;
- the new user has the same gender as the line's user (some versions use the speaker's gender, "jeybe");
- every target runs through the app on the seeded user (removed after); an empty answer is left out.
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

from research.dataset import build
from research.dataset.answers_build import REJECTED
from research.dataset.kinds import _not_bills
from research.dataset.pharmacies import BOTH
from research.dataset.rerender import read_prompt
from research.dataset.users import gender_of, remove_user, seed_user
from research.dataset.words import WordsError, _rows, users

RAW_DIR = build.RAW_DIR / "batch5" / "reask"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
DATA_DIR = build.DATA_DIR / "batch5"
SEED = "fyp-dataset/batch5-reask"
SOURCES = ("kinds", "kinds_more", "shortcuts", "pharmacies")
TRIED = 3  # other users tried per line
KEPT = 2  # of them, the first ones with an answer
MOST_PER_USER = 30  # spread the lines over the users
_BILLS = re.compile(r"category <> 'Utilities'(?: AND vendor NOT IN \('(?:[^']|'')*'(?:, '(?:[^']|'')*')*\))?")
_BOTH_PHARMACIES = "vendor IN ('Pharmacie Mazloum', 'Pharmacie Nassar')"
_NAMED = re.compile(r"\b(?:vendor|item_name|brand)\s*(?:=|<>|!=|(?:NOT\s+)?IN\b|I?LIKE\b)", re.IGNORECASE)  # a filter
_DATE = re.compile(r"'\d{4}-\d\d-\d\d'")
_CATEGORY = re.compile(r"category = '((?:[^']|'')*)'")
_LATE = "INTERVAL '20 days'"  # the end of this month: the 21st to its last day
_DROPPED_LABELS = ("user", "split", "spec", "result_rows", "part", "source", "history")


def _said(word: str, text: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, re.IGNORECASE) is not None


def _pharmacies(shops) -> list[str]:
    return sorted(s for s in shops if s.startswith("Pharmacie"))


def candidates(data_dir: Path = build.DATA_DIR) -> list[dict]:
    """Her approved lines that name no shop and no item, with what a new user needs to ask them."""
    data = {n: d for n, _, d in users()}
    found = []
    for source in SOURCES:
        for split in ("train", "validation"):
            path = data_dir / "batch5" / f"{source}_{split}.jsonl"
            for row in map(json.loads, path.read_text(encoding="utf-8").splitlines()):
                labels, sql = row["labels"], row["messages"][1]["content"]
                if labels["kind"] != "sql" or labels.get("history"):
                    continue
                parts = read_prompt(row["messages"][0]["content"])
                q = parts.question
                if parts.history or _DATE.search(sql) or any(_said(w, q) for w in REJECTED):
                    continue
                if any(_said(v, q) for v in parts.names.vendors):
                    continue
                if _BILLS.sub(lambda m: _not_bills(data[labels["user"]]), sql) != sql:
                    raise WordsError(f"{labels['spec']}: its bills clause is not its user's own")
                rest = _BILLS.sub("", sql).replace(_BOTH_PHARMACIES, "")
                if _NAMED.search(rest):
                    continue
                category = _CATEGORY.search(sql)
                found.append({"source": source, "spec": labels["spec"], "split": split, "user": labels["user"],
                              "question": q, "sql": sql, "labels": labels,
                              "category": category.group(1).replace("''", "'") if category else None,
                              "pharmacies": _BOTH_PHARMACIES in sql, "late": _LATE in sql})  # fmt: skip
    return found


def _fits(c: dict, number: int, split: str, d, asked: set) -> bool:
    return (split == c["split"] and number != c["user"] and gender_of(number) == gender_of(c["user"])
            and (number, c["question"]) not in asked
            and (c["category"] is None or c["category"] in d.categories)
            and (not c["pharmacies"] or _pharmacies(d.shops) == list(BOTH))
            and (not c["late"] or d.today.day >= 21))  # fmt: skip


def _target(c: dict, d) -> str:
    return _BILLS.sub(lambda m: _not_bills(d), c["sql"])


def plan(data_dir: Path = build.DATA_DIR) -> list[dict]:
    """Each line on up to TRIED other users that fit it, the least used first (ties by a seeded draw)."""
    rng = random.Random(SEED)
    people = users()
    pool = candidates(data_dir)
    asked = {(c["user"], c["question"]) for c in pool}
    used, jobs = Counter(), []
    for index, c in enumerate(pool):
        fits = [(n, d) for n, s, d in people if _fits(c, n, s, d, asked) and used[n] < MOST_PER_USER]
        rng.shuffle(fits)
        fits.sort(key=lambda f: used[f[0]])
        for number, d in fits[:TRIED]:
            used[number] += 1
            asked.add((number, c["question"]))
            jobs.append({"job_id": f"r-{len(jobs)}", "line": index, "user": number, "split": c["split"],
                         "today": d.today.isoformat(), "from_spec": c["spec"], "from_part": c["source"],
                         "from_user": c["user"], "question": c["question"], "target": _target(c, d),
                         "labels": {k: v for k, v in c["labels"].items() if k not in _DROPPED_LABELS}})  # fmt: skip
    return jobs


def prepare(jobs_file: Path = JOBS_FILE) -> list[dict]:
    jobs = plan()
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
                    job["rows"] = _rows(services.assistant.run_query(user_id, rules.prepare(
                        guard.check(job["target"]), names, user.today)))  # fmt: skip
            finally:
                remove_user(services, user_id)
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in jobs), encoding="utf-8")
    return jobs


def kept(jobs: list[dict]) -> tuple[list[dict], list[str]]:
    """Per line, the first KEPT jobs with an answer; the rest (empty, or past KEPT) left out."""
    by_line, keep, left = defaultdict(int), [], []
    for job in jobs:
        if job["rows"] and by_line[job["line"]] < KEPT:
            by_line[job["line"]] += 1
            keep.append(job)
        elif not job["rows"]:
            left.append(job["job_id"])
    return keep, left


def replay(jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR) -> dict:
    jobs = [json.loads(line) for line in jobs_file.read_text(encoding="utf-8").splitlines()]
    same = ("job_id", "user", "question", "target")
    if [{k: j[k] for k in same} for j in jobs] != [{k: j[k] for k in same} for j in plan()]:
        raise WordsError("the saved jobs are not the plan: prepare again")
    keep, empty = kept(jobs)
    out = {"train": [], "validation": []}
    for job in keep:
        language = job["labels"]["language"]
        prompt = build_prompt(job["question"], UserNames(**job["names"]), date.fromisoformat(job["today"]), (),
                              gender=gender_of(job["user"]))  # fmt: skip
        labels = {**job["labels"], "kind": "sql", "language": language, "user": job["user"], "split": job["split"],
                  "spec": job["job_id"], "part": "reask", "from_spec": job["from_spec"],
                  "from_part": job["from_part"], "from_user": job["from_user"], "result_rows": job["rows"]}
        out[job["split"]].append({"messages": [{"role": "user", "content": prompt},
                                               {"role": "assistant", "content": job["target"]}], "labels": labels})
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"reask_{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                      encoding="utf-8")  # fmt: skip
    return {split: dict(sorted(Counter(r["labels"]["template"] for r in rows).items())) for split, rows in out.items()} | {
        "empty, left out": len(empty)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--plan", "--prepare", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.plan:
        pool, jobs = candidates(), plan()
        print(len(pool), "lines:", dict(sorted(Counter(c["labels"]["template"] for c in pool).items())))
        print(len(jobs), "jobs:", dict(Counter(j["split"] for j in jobs)), "most on one user:",
              Counter(j["user"] for j in jobs).most_common(1))  # fmt: skip
        tried = Counter(j["line"] for j in jobs)
        print("lines with fewer than", TRIED, "users:", sum(1 for i in range(len(pool)) if tried[i] < TRIED))
    elif args.prepare:
        saved = prepare()
        print(len(saved), "jobs; empty:", sum(1 for j in saved if not j["rows"]))
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
