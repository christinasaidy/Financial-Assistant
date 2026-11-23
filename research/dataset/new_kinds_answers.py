"""Batch 5: the ANSWER step's examples for the new kinds' results (her answers to raw/batch5/new_kinds/
answer_decisions.md, 2026-11-23: Q1-Q11 approved as recommended, with her words).

    python -m research.dataset.new_kinds_answers --plan      # one answer job per new-kind SQL job -> plan.json
    python -m research.dataset.new_kinds_answers --prepare   # seed each user, run the target as the app would,
                                                             # build the app's answer prompt -> jobs.jsonl + write/
    python -m research.dataset.new_kinds_answers --review    # the WRITER's answers -> new_kinds_answers_review.md
    python -m research.dataset.new_kinds_answers --replay    # her reviewed answers -> data/batch5/new_kinds_answers_*

One answer job per new-kind SQL job, on one of its reviewed questions (2 jobs in 3 an Arabizi or mixed version, 1 in
3 the English one; a version left out of training for leaking a test question is never used), in the speaker's
gender. Prepare runs the target through the app exactly as answers_build.prepare_jobs does (the rows, the USD column
totals, the receipt count the app finds, the numbers the app's check allows) and builds the app's own answer prompt.
The WRITER writes the answers from write/brief.md; code checks each one (answers_build.problems: numbers only from the
result, one line of at most 400 characters, gender words, rejected spellings, no fraction of a visit; plus the checks
of her answers below); her review, flagged first; replay keeps only her reviewed answers. An all-empty result is never
asked (the app answers it with a fixed message); a yes / no "no" (0, NULL) is.

Her answers: Q1 a trend is one USD number a month; Q2 a share says the percent and the amounts; Q3 every category's
share: the top 3 with their percents; Q4 yes / no starts "Eh," / "La2," (Yes / No); Q5 weekdays = ardit el jemaa; Q6
Arabizi day names in Arabizi answers; Q7 a price history lists every purchase when 4 or fewer, otherwise the first,
the latest and the cheapest; Q8 long lists: the count and up to 5 names ("men benon" / "mn baynon"), never a number
before shaghlet ("15 shaghle", her later ruling); Q9 a last receipt of more than 8 items: the 5 biggest lines and the count; Q10 awal mara /
la awal mara, jdide, arkhas fatoura (the cheapest receipt); Q11 written by agents after her question review.
"""

import argparse
import json
import random
import re
import tempfile
from collections import Counter
from dataclasses import asdict
from datetime import date
from decimal import Decimal
from pathlib import Path

from app.domain.assistant import answer as app_answers
from app.domain.assistant.prompt import build_answer_prompt

from research.dataset import answers_build, build, new_kinds
from research.dataset.kinds import users
from research.dataset.users import gender_of, remove_user, seed_user
from research.dataset.words import WordsError

RAW_DIR = build.RAW_DIR / "batch5" / "new_kinds_answers"
PLAN_FILE = RAW_DIR / "plan.json"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
WRITE_DIR = RAW_DIR / "write"
REVIEWED = RAW_DIR / "reviewed.json"
REVIEW_FILE = build.RAW_DIR / "batch5" / "new_kinds_answers_review.md"
DATA_DIR = build.DATA_DIR / "batch5"
SEED = "fyp-dataset/batch5-new-kinds-answers"
PER_FILE = 30
ENGLISH_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_SHAGHLE = re.compile(r"(?<![\w.,])\d+\s+shaghlet(?!\w)", re.IGNORECASE)  # "15 shaghle" is hers; never shaghlet


def kind_of(spec: dict) -> str:
    """The answer kind: the template and its sub-shape ("M4 every", "M7 shop no")."""
    labels = spec["labels"]
    shape = labels.get("shape") or labels.get("compared") or ""
    return " ".join(x for x in (spec["template"], shape, labels.get("answer") or "") if x)


def plan(leak_tests: tuple[str, ...] | None = None) -> list[dict]:
    """One answer job per new-kind SQL job, on one reviewed question in turn (Arabizi / mixed, Arabizi / mixed,
    English), never one that leaks a test question."""
    leak_tests = new_kinds.ft5_questions() if leak_tests is None else leak_tests
    reviewed = json.loads(new_kinds.REVIEWED.read_text(encoding="utf-8"))
    out = []
    for index, job in enumerate(new_kinds.plan()):
        versions = [v for v in new_kinds.kept_versions(reviewed[job["job_id"]])
                    if not new_kinds.test_leaks(v["question"], leak_tests)]  # fmt: skip
        english = [v for v in versions if v["language"] == "english"]
        other = [v for v in versions if v["language"] != "english"]
        want = english if index % 3 == 2 else other
        pool = want or versions
        if not pool:
            raise WordsError(f"{job['job_id']}: no reviewed question to answer")
        version = pool[(index // 3) % len(pool)]
        out.append({"answer_id": f"na-{job['job_id']}", "job_id": job["job_id"], "user": job["user"],
                    "split": job["split"], "today": job["today"], "kind": kind_of(job["spec"]),
                    "language": version["language"], "gender": str(gender_of(job["user"])),
                    "question": version["question"], "target": job["spec"]["target"]})  # fmt: skip
    return out


def prepare(jobs_file: Path = JOBS_FILE) -> list[dict]:
    """Each job run on its seeded user exactly as answers_build.prepare_jobs runs a stored question."""
    jobs = plan()
    settings = build.load_settings()
    if not settings.readonly_database_url:
        raise ValueError("Prepare requires the configured read-only database role")
    guard, rules = build.SqlGlotGuard(), build.SqlGlotQueryRules()
    data = {n: d for n, _, d in users()}
    kept = []
    for number in sorted({j["user"] for j in jobs}):
        user = data[number].user
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, build.ExpectedAnswersModel([]), user.today, Path(storage))
            user_id = seed_user(services, user)
            try:
                names = services.assistant.prompt_names(user_id)
                for job in (j for j in jobs if j["user"] == number):
                    today = date.fromisoformat(job["today"])
                    result = services.assistant.run_query(user_id, rules.prepare(guard.check(job["target"]), names, today))
                    if app_answers.is_empty_result(result.rows) or result.truncated:
                        continue  # the app answers these with its fixed message
                    receipt_ids = services.assistant._sources(user_id, result.sql)
                    totals = app_answers.column_totals(result.columns, result.rows)
                    allowed = [*app_answers.result_numbers(result.rows), *totals.values(), *app_answers.date_numbers(today),
                               Decimal(len(result.rows)), *([Decimal(len(receipt_ids))] if receipt_ids is not None else []),
                               *app_answers.numbers_in(job["question"]), *app_answers.numbers_in(result.sql)]  # fmt: skip
                    prompt = build_answer_prompt(job["question"], result.columns, result.rows,
                                                 {n: v for n, v in totals.items() if n.endswith("_usd")},
                                                 None if receipt_ids is None else len(receipt_ids), result.truncated,
                                                 today, gender=gender_of(number))  # fmt: skip
                    kept.append({**job, "columns": list(result.columns),
                                 "rows": [[answers_build._cell(v) for v in r] for r in result.rows],
                                 "allowed": sorted({str(n) for n in allowed}), "prompt": prompt})  # fmt: skip
            finally:
                remove_user(services, user_id)
    order = {j["answer_id"]: i for i, j in enumerate(jobs)}
    kept.sort(key=lambda j: order[j["answer_id"]])
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in kept), encoding="utf-8")
    return kept


# --- her answers' checks ---


def _first_named(text: str, names) -> str | None:
    at = {n: text.lower().find(str(n).lower()) for n in names if str(n).lower() in text.lower()}
    return min(at, key=at.get) if at else None


def _top(job: dict, name_col: int, score_col: int) -> str | None:
    """The row the answer must name first (the largest score); None on a tie."""
    scores = sorted(((Decimal(str(r[score_col])), str(r[name_col])) for r in job["rows"]), reverse=True)
    if len(scores) > 1 and scores[0][0] == scores[1][0]:
        return None
    return scores[0][1] if scores else None


def kind_problems(job: dict, text: str) -> list[str]:
    """Her answers' rules for each kind (answer_decisions.md, 2026-11-23)."""
    found, kind, rows, arabizi = [], job["kind"], job["rows"], job["language"] != "english"
    lower = text.lower().lstrip()
    if kind.startswith("M7"):
        yes, no = ("eh", "yes"), ("la2", "no")
        starts = re.match(r"\W*(\w+)", lower)
        word = starts.group(1) if starts else ""
        if kind.endswith(" no") and word not in no:
            found.append('a "no" starts with "La2," / "No,"')
        if not kind.endswith(" no") and word not in yes:
            found.append('a "yes" starts with "Eh," / "Yes,"')
    ranked = {"M4 every": (0, 1), "M8 day": (0, 1), "M9": (0, 1), "M10 pricier": (0, 6)}
    if kind in ranked:
        best = _top(job, *ranked[kind])
        first = _first_named(text, [r[ranked[kind][0]] for r in rows]) if not (arabizi and kind == "M8 day") else None
        if best and first is not None and first != best:
            found.append(f"the first name given must be {best}")
    if kind == "M4 every":
        top3 = sorted(rows, key=lambda r: -Decimal(str(r[1])))[:3]
        missing = [r[0] for r in top3 if r[0].lower() not in text.lower()]
        if missing:
            found.append(f"the top 3 shares are named: missing {missing}")
    if kind in ("M5", "M6"):
        missing = sorted({r[0] for r in rows if r[0].lower() not in text.lower()})
        if missing:
            found.append(f"every shop / category of the result is named: missing {missing}")
    if kind == "M8 day" and arabizi and any(re.search(rf"\b{d}\b", text) for d in ENGLISH_DAYS):
        found.append("Arabizi answers name the days in Arabizi (her Q6)")
    if _SHAGHLE.search(text):
        found.append('"<number> shaghle", never "shaghlet" (her ruling, 2026-11-23)')
    if kind == "M10 history":
        dates = [r[0] for r in rows]
        need = dates if len(dates) <= 4 else [dates[0], dates[-1]]
        missing = [d for d in need if not _said_date(d, text)]
        if missing:
            found.append(f"the price history gives {'every purchase' if len(dates) <= 4 else 'the first and the latest'}: missing {missing}")
    return found


def _said_date(iso: str, text: str) -> bool:
    day = date.fromisoformat(iso[:10])
    return re.search(rf"\b{day.day}\s+{day.strftime('%B')}\b", text) is not None


def answer_problems(job: dict, text: str) -> list[str]:
    return answers_build.problems(job, text) + kind_problems(job, text)


# --- the WRITER's files, her review, replay ---


def write_jobs(jobs: list[dict], out_dir: Path = WRITE_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    keep = ("answer_id", "kind", "language", "gender", "question", "columns", "rows", "allowed")
    paths = []
    for start in range(0, len(jobs), PER_FILE):
        path = out_dir / f"answer-jobs-{start // PER_FILE + 1}.json"
        path.write_text(json.dumps([{k: j[k] for k in keep} | {"prompt": j["prompt"]} for j in jobs[start:start + PER_FILE]],
                                   ensure_ascii=False, indent=1), encoding="utf-8")  # fmt: skip
        paths.append(path)
    return paths


def _written(write_dir: Path = WRITE_DIR) -> dict[str, dict]:
    """The WRITER's answers: {answer_id: {"answer": ..., "confident": ..., "why": ...}} (or a bare string)."""
    found = {}
    for path in sorted(write_dir.glob("answers-*.json")):
        for answer_id, value in json.loads(path.read_text(encoding="utf-8")).items():
            found[answer_id] = value if isinstance(value, dict) else {"answer": value, "confident": True}
    return found


def review(written: dict[str, dict], jobs: list[dict]) -> str:
    by_id = {j["answer_id"]: j for j in jobs}
    if set(written) - set(by_id):
        raise WordsError(f"answers for jobs that are not prepared: {sorted(set(written) - set(by_id))[:5]}")
    flagged, rest = [], []
    for answer_id, job in by_id.items():
        if answer_id not in written:
            flagged.append(f"- `{answer_id}` ⚠ no answer written — {job['question']}")
            continue
        value = written[answer_id]
        why = answer_problems(job, value["answer"]) + ([] if value.get("confident", True) else
                                                       [value.get("why") or "writer unsure"])  # fmt: skip
        result = " / ".join(" | ".join(str(c) for c in r) for r in job["rows"][:6]) + (" ..." if len(job["rows"]) > 6 else "")
        line = f"- `{answer_id}` ({job['language']}, {job['gender']}) Q: {job['question']} — A: {value['answer']}  [{result}]"
        (flagged if why else rest).append(line + (f"  ⚠ {'; '.join(why)}" if why else ""))
    return "\n".join(["# New kinds' answers: to review (name only the wrong lines)", "", f"## Flagged ({len(flagged)})", "",
                      *flagged, "", f"## The rest ({len(rest)})", "", *rest, ""])  # fmt: skip


def replay(reviewed_file: Path = REVIEWED, jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR) -> dict:
    jobs = [json.loads(line) for line in jobs_file.read_text(encoding="utf-8").splitlines()]
    planned = {j["answer_id"]: j for j in plan()}
    for job in jobs:
        if {k: job[k] for k in planned[job["answer_id"]]} != planned[job["answer_id"]]:
            raise WordsError("the saved answer jobs are not the plan: prepare again")
    reviewed = json.loads(reviewed_file.read_text(encoding="utf-8"))
    out, left = {"train": [], "validation": []}, Counter()
    for job in jobs:
        value = reviewed.get(job["answer_id"])
        if value is None:
            left["not reviewed"] += 1
            continue
        text = value if isinstance(value, str) else value["answer"]
        if found := answer_problems(job, text):
            raise WordsError(f"{job['answer_id']}: {text!r}: {'; '.join(found)}")
        out[job["split"]].append({
            "messages": [{"role": "user", "content": job["prompt"]}, {"role": "assistant", "content": text}],
            "labels": {"template": "ANSWER", "kind": "answer", "result": job["kind"], "language": job["language"],
                       "user": job["user"], "split": job["split"], "spec": job["job_id"], "source_template":
                       job["kind"].split()[0], "gender": job["gender"], "job_id": job["answer_id"],
                       "part": "new_kinds_answers"}})  # fmt: skip
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"new_kinds_answers_{split}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {split: len(rows) for split, rows in out.items()} | {"left out": dict(left)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--plan", "--prepare", "--review", "--replay"):
        mode.add_argument(flag, action="store_true")
    parser.add_argument("--out", type=Path, default=REVIEW_FILE, help="--review: where to write")
    args = parser.parse_args(argv)
    if args.plan:
        jobs = plan()
        PLAN_FILE.parent.mkdir(parents=True, exist_ok=True)
        PLAN_FILE.write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
        print(len(jobs), "jobs", dict(Counter(j["language"] for j in jobs)), dict(Counter(j["gender"] for j in jobs)))
    elif args.prepare:
        jobs = prepare()
        print(len(jobs), "jobs;", [p.name for p in write_jobs(jobs)])
    elif args.review:
        jobs = [json.loads(line) for line in JOBS_FILE.read_text(encoding="utf-8").splitlines()]
        args.out.write_text(review(_written(), jobs), encoding="utf-8")
        print("written", args.out)
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
