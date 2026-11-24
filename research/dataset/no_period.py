"""Batch 5 pre-flight set 10: questions that name no period are answered from all the receipts (approved 2026-11-24).

    python -m research.dataset.no_period --plan     # -> raw/batch5/no_period/plan.json (the jobs to write)
    python -m research.dataset.no_period --prepare  # seed each user, run every gold as the app would (the BUILDER)
    python -m research.dataset.no_period --review   # the WRITER's lines -> raw/batch5/no_period_review.md, sample
    python -m research.dataset.no_period --replay   # her reviewed lines -> data/batch5/no_period_{split}.jsonl

A first message that names no time at all ("adesh saraft bi Spinneys?", "kam marra re7et 3a Hibou?", "how much did I
spend on groceries?") asks about all the user's receipts: its gold has no date filter. A vague time word ("hal
fatra", "lately", "ma2kharan") is not this: it still gets the period question back (C4), so no line here has one.
Four kinds, 20 each: a shop's total, a category's total, the visits to a shop, an item's total. Every name is the
user's own (its items, vendors, categories), so no line is asked about something the user never bought.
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

from research.dataset import batch5, build, test_copies
from research.dataset import templates as t
from research.dataset.answers_build import REJECTED
from research.dataset.checks import _ARABIC
from research.dataset.rerender import read_prompt
from research.dataset.users import gender_of, remove_user, seed_user

RAW_DIR = build.RAW_DIR / "batch5" / "no_period"
PLAN_FILE = RAW_DIR / "plan.json"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
VERSIONS_FILE = RAW_DIR / "versions.json"  # the WRITER's lines
REVIEWED = RAW_DIR / "reviewed.json"  # her reviewed lines (replay reads only these)
REVIEW_FILE = build.RAW_DIR / "batch5" / "no_period_review.md"
SAMPLE_FILE = build.RAW_DIR / "batch5" / "no_period_sample30.md"
DATA_DIR = build.DATA_DIR / "batch5"
SEED = "fyp-dataset/batch5-no-period"
KINDS = ("shop total", "category total", "shop visits", "item total")
COUNTS = {"train": 18, "validation": 2}  # per kind
LANGUAGES = ("arabizi", "mixed", "english")
NOT_CATEGORIES = ("Tax, discounts & rounding", "Uncategorized")
# A time word of any kind: a line here must have none (no period at all means all the receipts).
TIME_WORDS = re.compile(
    r"(?<!\w)(shaher|shahr|ashhor|eshhor|jem3a|jemaa|osbou3|sene|seneh|sana|yom|lyom|iyyem|iyem|ayyem|mbere7|mberi7|"
    r"bokra|abel|ba3d|halla2|hala2|halae|fatra|ma2kharan|lately|recently|week|weeks|month|months|year|years|today|"
    r"yesterday|tonight|since|ago|so far|until|sayf|sayfiye|summer|winter|kanoun|teshreen|shbat|adar|nisan|ayyar|"
    r"7zeran|tammouz|ab|aylul|january|february|march|april|may|june|july|august|september|october|november|december|"
    r"weekend|weekday|morning|sabe7|masa|\d{4})(?!\w)", re.IGNORECASE)  # fmt: skip
# Her words for all the time, allowed although they hold a time word: none yet (each new one goes to her first).
ALL_TIME = ()


class NoPeriodError(ValueError):
    """A plan or line that breaks the set's rules."""


def _target(kind: str, name: str) -> str:
    """The gold: the kind's measure over all the receipts, no date filter."""
    if kind == "shop total":
        return t.money("receipts", "total", f"vendor = {t.quoted(name)}")
    if kind == "category total":
        return t.money("category_spending", "amount", f"category = {t.quoted(name)}")
    if kind == "shop visits":
        return batch5._times("receipts", "visits", f"vendor = {t.quoted(name)}")
    if kind == "item total":
        return t.money("purchases", "line_total", t.item_is(name))
    raise NoPeriodError(f"no kind {kind!r}")


def _options(kind: str, data) -> list[str]:
    if kind in ("shop total", "shop visits"):
        return [s for s in data.shops if not batch5._is_bill(data, s)]
    if kind == "category total":
        return [c for c in data.categories if c not in NOT_CATEGORIES]
    return [i for i in data.items if not batch5._is_bill(data, i)]


def plan() -> list[dict]:
    """The jobs, in a fixed order: per split and kind, users in turn, a user's name at most once per kind."""
    jobs = []
    for split, users in (("train", batch5.TRAIN), ("validation", batch5.VALIDATION)):
        rng = random.Random(f"{SEED}/{split}")
        turn = 0
        for kind in KINDS:
            used = set()
            for _ in range(COUNTS[split]):
                number = users[turn % len(users)]
                turn += 1
                data = batch5.user_data(number)
                name = rng.choice(sorted(n for n in _options(kind, data) if (number, n) not in used))
                used.add((number, name))
                jobs.append({"job_id": f"b5-np-{split[0]}-{len(jobs)}", "kind": kind, "name": name, "user": number,
                             "gender": gender_of(number).value, "split": split, "today": data.today.isoformat(),
                             "reply": _target(kind, name)})  # fmt: skip
    return jobs


def prepare(jobs_file: Path = JOBS_FILE) -> list[dict]:
    """The BUILDER's step: each user seeded, its names read and every gold run as the app would."""
    jobs = plan()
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
                    result = services.assistant.run_query(user_id, rules.prepare(guard.check(job["reply"]), names,
                                                                                 user.today))  # fmt: skip
                    job["rows"] = sum(1 for row in result.rows if any(v not in (None, 0) for v in row))
            finally:
                remove_user(services, user_id)
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in jobs), encoding="utf-8")
    return jobs


def load_jobs(jobs_file: Path = JOBS_FILE) -> list[dict]:
    return [json.loads(line) for line in jobs_file.read_text(encoding="utf-8").splitlines()]


# --- the written lines and their checks ---


def line_problems(language: str, line: str) -> list[str]:
    found = []
    if language not in LANGUAGES:
        found.append(f"unknown language {language!r}")
    if not line.strip() or len(line) > 300:
        found.append("blank or too long")
    if _ARABIC.search(line):
        found.append("Arabic script")
    found += [f"rejected spelling {w!r}" for w in REJECTED
              if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", line, re.IGNORECASE)]  # fmt: skip
    text = line
    for allowed in ALL_TIME:
        text = re.sub(re.escape(allowed), " ", text, flags=re.IGNORECASE)
    if found_time := TIME_WORDS.search(text):
        found.append(f"a time word {found_time.group(0)!r}: a line here names no period")
    if "abssat" in line.lower():
        found.append("abssat (her spelling is absat)")
    return found


def check_versions(jobs: list[dict], versions: dict) -> None:
    by_id = {j["job_id"]: j for j in jobs}
    if set(versions) != set(by_id):
        raise NoPeriodError(f"lines for {sorted(set(versions) ^ set(by_id))[:5]} do not match the plan")
    for job_id, v in versions.items():
        job = by_id[job_id]
        if bad := line_problems(v["language"], v["line"]):
            raise NoPeriodError(f"{job_id}: {v['line']!r}: {bad}")
        if not v.get("says"):
            raise NoPeriodError(f"{job_id}: the word the line uses for {job['name']!r} is not given")
        if v["says"].lower() not in v["line"].lower():
            raise NoPeriodError(f"{job_id}: {v['line']!r} does not say {v['says']!r} ({job['name']})")


def review(jobs: list[dict], versions: dict) -> str:
    by_id = {j["job_id"]: j for j in jobs}
    flagged, rest = [], defaultdict(list)
    for job_id, v in versions.items():
        job = by_id[job_id]
        entry = f"- `{job_id}` ({v['language']}, {job['gender']}) **{v['line']}** — {job['kind']}: {job['name']}, all receipts"
        (flagged.append(f"{entry}  ⚠ {v['why']}") if not v.get("confident", True) else rest[job["kind"]].append(entry))
    out = ["# No period named: lines to review (name only the wrong ones)", "",
           "None of these names a time, so Fatourati answers from all your receipts (no date filter). A vague time",
           "word (\"hal fatra\", \"lately\") still gets the question back, so none is here.", "",
           f"## Flagged ({len(flagged)})", "", *flagged, ""]  # fmt: skip
    for kind in KINDS:
        out += [f"## {kind} ({len(rest[kind])})", "", *rest[kind], ""]
    return "\n".join(out)


def sample30(jobs: list[dict], versions: dict) -> str:
    by_id = {j["job_id"]: j for j in jobs}
    pool = sorted((k, v["line"], by_id[k]) for k, v in versions.items()
                  if v["language"] != "english" and v.get("confident", True))  # fmt: skip
    picked = random.Random(f"{SEED}/sample30").sample(pool, min(30, len(pool)))
    out = ["# No period named: 30 lines to check", "",
           "For each line: **Would someone actually type this?** (wrong = unnatural, not only misspelled). Name only "
           "the wrong ones.", ""]  # fmt: skip
    return "\n".join(out + [f"- `{k}` {line} — {job['kind']}: {job['name']}" for k, line, job in picked]) + "\n"


# --- replay: her reviewed lines -> examples ---


def examples(jobs: list[dict], reviewed: dict) -> list[dict]:
    check_versions(jobs, reviewed)
    out = []
    for job in jobs:
        if job.get("rows", 1) == 0:
            continue  # an empty answer is left out, as in every part
        v = reviewed[job["job_id"]]
        prompt = build_prompt(v["line"], UserNames(**job["names"]), date.fromisoformat(job["today"]), (),
                              gender=gender_of(job["user"]))  # fmt: skip
        labels = {"template": {"shop total": "T6", "category total": "T4c", "shop visits": "T8",
                               "item total": "T9"}[job["kind"]], "kind": "sql", "language": v["language"],
                  "user": job["user"], "split": job["split"], "spec": job["job_id"], "result_rows": job.get("rows"),
                  "period": "none", "part": "no_period", "no_period": job["kind"]}  # fmt: skip
        out.append({"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": job["reply"]}],
                    "labels": labels})
    return out


def replay(reviewed_file: Path = REVIEWED, jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR,
           held_out: tuple[str, ...] | None = None) -> dict:  # fmt: skip
    jobs = load_jobs(jobs_file)
    if [(j["job_id"], j["reply"]) for j in jobs] != [(j["job_id"], j["reply"]) for j in plan()]:
        raise NoPeriodError("the saved jobs are not the plan: prepare again")
    reviewed = json.loads(reviewed_file.read_text(encoding="utf-8"))
    held_out = test_copies.test_texts() if held_out is None else held_out  # the agreed copy rule (2026-11-24)
    out, near = {"train": [], "validation": []}, 0
    for example in examples(jobs, reviewed):
        if test_copies.copies(read_prompt(example["messages"][0]["content"]).question, held_out):
            near += 1
            continue
        out[example["labels"]["split"]].append(example)
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, found in out.items():
        (out_dir / f"no_period_{split}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in found), encoding="utf-8")  # fmt: skip
    return {split: dict(Counter(r["labels"]["no_period"] for r in found)) for split, found in out.items()} | {
        "empty, left out": [j["job_id"] for j in jobs if j.get("rows", 1) == 0], "copies of test questions, dropped": near}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--plan", "--prepare", "--review", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.plan:
        jobs = plan()
        PLAN_FILE.parent.mkdir(parents=True, exist_ok=True)
        PLAN_FILE.write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
        print(len(jobs), "jobs:", dict(Counter((j["split"], j["kind"]) for j in jobs)))
    elif args.prepare:
        saved = prepare()
        print(len(saved), "jobs; empty:", [j["job_id"] for j in saved if j["rows"] == 0])
    elif args.review:
        jobs, versions = json.loads(PLAN_FILE.read_text(encoding="utf-8")), json.loads(VERSIONS_FILE.read_text(encoding="utf-8"))
        check_versions(jobs, versions)
        REVIEW_FILE.write_text(review(jobs, versions), encoding="utf-8")
        SAMPLE_FILE.write_text(sample30(jobs, versions), encoding="utf-8")
        print("written", REVIEW_FILE, "and", SAMPLE_FILE)
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
