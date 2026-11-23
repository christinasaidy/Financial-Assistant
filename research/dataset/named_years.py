"""Batch 5 plan item A6: questions that name a year, and "teshreen" alone (her answers of 2026-11-23 to
raw/batch5/named_years/decisions.md: all approved).

    python -m research.dataset.named_years --plan      # the lines (and her review file of the new year words)
    python -m research.dataset.named_years --prepare   # seed each user, run every target as the app would
    python -m research.dataset.named_years --replay    # her reviewed lines -> data/batch5/named_years_{split}.jsonl

Her answers: "bi 2025" is the whole calendar year; a month with a year is that month of that year even when it is not
the most recent one; her year forms: bi 2025, b 2025, sene 2025, sint 2025, senet 2025, el 2025, "2025" at the end,
'25 / 25; with a month: bi teshreen el awal 2025, October 2025, 10/2025; "bi", never "fi"; "mn 2025" = since 1
January 2025; a future year is UNSUPPORTED (no lines here); "teshreen" alone is ambiguous like "kanoun" alone.

From her approved lines, a small change made by code, every target through the app (empty answers left out):
- Y1 a month with a year (~30): months.py's approved single-month questions (no shop or item), the year said after
  the month word (1 in 6 as 10/2025); the SQL is that month of that year; 2 lines in 3 name a year that is NOT the
  most recent such month (the year must be read), 1 in 3 the most recent one;
- Y2 a year alone (~25): approved "last year" / "this year" lines (batches 2-4, no shop or item), the period words
  replaced by her year forms in turn (English "in 2025"); the SQL is that calendar year;
- Y3 since a year (~5): approved "since the start of the year" lines with "mn <last year>": receipt_date >= its 1 January;
- C4t (~8): her approved "kanoun alone" ask-backs with "teshreen" for "kanoun", asked by another user of the same
  split and gender, the reply her TESHREEN form (genders.TESHREEN).
On their users of the same split and gender (another user, as months.py and reask.py). The new year words go to her
review (raw/batch5/named_years_review.md); replay reads only her reviewed lines.
"""

import argparse
import json
import random
import re
import tempfile
from collections import Counter
from dataclasses import asdict
from datetime import date
from pathlib import Path

from app.domain.assistant.prompt import UserNames, build_prompt

from research.dataset import build, months, new_kinds, periods
from research.dataset.answers_build import REJECTED
from research.dataset.genders import TESHREEN
from research.dataset.rerender import UnreadablePrompt, read_prompt
from research.dataset.users import gender_of, remove_user, seed_user
from research.dataset.words import WordsError, _rows, users

RAW_DIR = build.RAW_DIR / "batch5" / "named_years"
PLAN_FILE = RAW_DIR / "plan.json"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
REVIEW_FILE = build.RAW_DIR / "batch5" / "named_years_review.md"
DATA_DIR = build.DATA_DIR / "batch5"
SEED = "fyp-dataset/batch5-named-years"
WANT = {"Y1": 30, "Y2": 25, "Y3": 5, "C4t": 8}
VALIDATION_SHARE = 0.1
YEAR_FORMS = ("bi {y}", "b {y}", "sene {y}", "sint {y}", "senet {y}", "el {y}", "{y}", "bi {y}", "'{yy}", "bi {yy}")
_NAMED = re.compile(r"\b(vendor|item_name|brand)\b")
_ALONE = re.compile(r"(?<!\w)(kanoun|teshreen|tishreen)(?! el (awal|tene|tani))(?!\w)", re.IGNORECASE)
_YEAR_SQL = re.compile(r"receipt_date >= date_trunc\('year', CURRENT_DATE\)(?: - INTERVAL '1 year' AND receipt_date < "
                       r"date_trunc\('year', CURRENT_DATE\)| AND receipt_date < date_trunc\('year', CURRENT_DATE\) \+ "
                       r"INTERVAL '1 year')?")  # last year, this year, since the start of the year


def _said(word: str, text: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, re.IGNORECASE) is not None


def _rejected(question: str) -> bool:
    return any(_said(w, question) for w in (*REJECTED, *months._ALSO_REJECTED))


def _stored(sources=("batch2", "batch3", "batch4")) -> list[dict]:
    """Her approved standalone SQL questions of batches 2-4 (and batch 1's that months.py accepts), with their users."""
    found = []
    for source in sources:
        for split in ("train", "validation"):
            for line in (build.DATA_DIR / source / f"{split}.jsonl").read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                labels = row["labels"]
                try:
                    parts = read_prompt(row["messages"][0]["content"])
                except UnreadablePrompt:
                    continue
                if parts.history or _rejected(parts.question):
                    continue
                found.append({"question": parts.question, "reply": row["messages"][1]["content"], "split": split,
                              "user": labels["user"], "template": labels["template"], "language": labels["language"],
                              "period": labels.get("period"), "spec": labels.get("spec"), "kind": labels["kind"]})
    return found


def _year_range(year: int) -> str:
    return f"receipt_date >= '{year}-01-01' AND receipt_date < '{year + 1}-01-01'"


def _with_year(question: str, words: tuple[str, ...], form: str, english: bool, year: int) -> str | None:
    """The question with its period words replaced by a year form ("aday sarafet el sene el madye?" -> "... bi 2025?").
    English: "in 2025", "from 2025" after "from", "2025's" for "this year's". Her bare "2025" only at the end."""
    for word in sorted(words, key=len, reverse=True):
        found = re.search(rf"(?<!\w)((?:bi|bel|bl|b|in|for|during|from) )?{re.escape(word)}(?!\w)('s)?", question,
                          re.IGNORECASE)  # fmt: skip
        if not found:
            continue
        before = (found.group(1) or "").strip().lower()
        if english and not form.startswith("since "):  # "since 2025" (Y3) stays as it is
            form = f"{year}'s" if found.group(2) else (f"from {year}" if before == "from" else f"in {year}")
        elif form == str(year) and question[found.end():].strip(" ?.!"):
            form = f"bi {year}"  # her bare year comes at the end of the question
        return question[:found.start()] + form + question[found.end():]
    return None


def _forms(index: int, year: int, english: bool) -> str:
    if english:
        return f"in {year}"
    return YEAR_FORMS[index % len(YEAR_FORMS)].format(y=year, yy=str(year)[2:])


def _month_lines() -> list[dict]:
    """months.py's approved single-month questions, with the month words each says."""
    out = []
    for c in months.candidates():
        if _ALONE.search(c["question"]):
            continue
        words = periods.named_month(date(2026, 12, 31), c["month"]).words
        said = [w for w in sorted(words, key=len, reverse=True) if _said(w, c["question"])]
        if said:
            out.append({**c, "word": said[0]})
    return out


def _fits(n, s, d, split, gender, used, most=3) -> bool:
    return s == split and gender_of(n) == gender and used[n] < most


def plan() -> list[dict]:
    rng = random.Random(SEED)
    people = users()
    stored = _stored()
    by_spec = {(c["spec"], c["question"]): c["user"] for c in stored + _stored(("",))}  # months.py's lines: batches 1-2
    used, jobs = Counter(), []

    def add(kind, c, number, d, question, target, reply=None, **extra):
        used[number] += 1
        jobs.append({"job_id": f"y-{len(jobs)}", "kind": kind, "user": number, "split": c["split"],
                     "today": d.today.isoformat(), "from_spec": c.get("spec"), "template": c["template"],
                     "language": c["language"], "from_question": c["question"], "question": question,
                     "target": target, "reply": reply, **extra})  # fmt: skip

    # Y1: a month with a year
    lines = _month_lines()
    rng.shuffle(lines)
    for index, c in enumerate(lines):
        if sum(j["kind"] == "Y1" for j in jobs) >= WANT["Y1"]:
            break
        owner = by_spec.get((c["spec"], c["question"]))
        gender = gender_of(owner) if owner in {n for n, _, _ in people} else None
        differ = index % 3 != 2
        fits = []
        for n, s, d in people:
            if gender is not None and gender_of(n) != gender or s != c["split"] or used[n] >= 3:
                continue
            if c["category"] and c["category"] not in d.categories:
                continue
            recent = periods.named_month(d.today, c["month"]).start.year
            year = recent - 1 if differ else recent
            if any(r.day.year == year and r.day.month == c["month"] for r in d.user.receipts):
                fits.append((n, d, year, recent))
        if not fits:
            continue
        n, d, year, recent = rng.choice(sorted(fits, key=lambda f: f[0]))
        english = c["language"] == "english"
        slash = not english and index % 6 == 5
        question = re.sub(rf"(?<!\w){re.escape(c['word'])}(?!\w)",
                          lambda m: f"{c['month']}/{year}" if slash else f"{m.group(0)} {year}", c["question"], count=1,
                          flags=re.IGNORECASE)  # the month as she wrote it, then the year
        add("Y1", c, n, d, question, months._target(c["sql"], c["month"], year), year=year, most_recent=year == recent)

    # Y2 / Y3: a year alone, since a year
    for kind, wanted_periods in (("Y2", ("last_year", "this_year")), ("Y3", ("since_start_of_year",))):
        pool = [c for c in stored if c["kind"] == "sql" and c["period"] in wanted_periods and not _NAMED.search(c["reply"])
                and _YEAR_SQL.search(c["reply"]) and c["template"] in ("T1", "T2", "T3", "T4", "T5", "T16", "B14")]
        rng.shuffle(pool)
        for index, c in enumerate(pool):
            if sum(j["kind"] == kind for j in jobs) >= WANT[kind]:
                break
            english = c["language"] == "english"
            if kind == "Y3":
                words = periods.since_start_of_year(date(2026, 6, 1)).words + ("mn awal el sene", "men awal el sene")
            else:
                words = (periods.last_year(date(2026, 6, 1)).words if c["period"] == "last_year"
                         else periods.this_year(date(2026, 6, 1)).words)  # fmt: skip
            fits = [(n, d) for n, s, d in people if _fits(n, s, d, c["split"], gender_of(c["user"]), used)
                    and (not re.search(r"category = '", c["reply"]) or re.search(r"category = '((?:[^']|'')*)'", c["reply"])
                         .group(1) in d.categories)]  # fmt: skip
            if not fits:
                continue
            n, d = rng.choice(sorted(fits, key=lambda f: f[0]))
            year = d.today.year - (1 if c["period"] == "last_year" or kind == "Y3" else 0)
            form = (f"mn {year}" if not english else f"since {year}") if kind == "Y3" else _forms(index, year, english)
            question = _with_year(c["question"], words, form, english, year)
            if question is None or question == c["question"]:
                continue
            sql = _year_range(year) if kind == "Y2" else f"receipt_date >= '{year}-01-01'"
            add(kind, c, n, d, question, _YEAR_SQL.sub(sql, c["reply"], count=1), year=year)

    # C4t: her "kanoun alone" ask-backs with teshreen
    pool = [c for c in stored if c["kind"] == "clarify" and "kanoun el awal aw kanoun el tene" in c["reply"]
            and re.search(r"(?<!\w)bi kanoun(?! el)(?!\w)", c["question"])]  # fmt: skip
    seen = set()
    pool = [c for c in pool if not (c["question"] in seen or seen.add(c["question"]))]
    rng.shuffle(pool)
    want = {"train": WANT["C4t"] - 1, "validation": 1}
    for c in pool:
        if not want[c["split"]]:
            continue
        fits = [(n, d) for n, s, d in people if n != c["user"] and _fits(n, s, d, c["split"], gender_of(c["user"]), used)]
        if not fits:
            continue
        n, d = rng.choice(sorted(fits, key=lambda f: f[0]))
        want[c["split"]] -= 1
        question = re.sub(r"(?<!\w)kanoun(?!\w)", "teshreen", c["question"])
        add("C4t", {**c, "template": "C4t"}, n, d, question, None, reply=TESHREEN.man)
    return jobs


def prepare(jobs_file: Path = JOBS_FILE) -> list[dict]:
    jobs = plan()
    settings = build.load_settings()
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
                    job["rows"] = (_rows(services.assistant.run_query(user_id, rules.prepare(
                        guard.check(job["target"]), names, user.today))) if job["target"] else None)  # fmt: skip
            finally:
                remove_user(services, user_id)
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in jobs), encoding="utf-8")
    return jobs


def review_page(jobs: list[dict]) -> str:
    """Her review file: every new line next to the approved line it comes from (name only the wrong ones)."""
    out = ["# Named years and teshreen: the new lines (name only the wrong ones)", ""]
    for kind in WANT:
        rows = [j for j in jobs if j["kind"] == kind]
        out += [f"## {kind} ({len(rows)})", ""]
        out += [f"- `{j['job_id']}` ({j['language']}) {j['question']}  ← {j['from_question']}"
                + (f"  [{j.get('year')}{'' if j.get('most_recent', True) else ', not the most recent'}]"
                   if j.get("year") else "") for j in rows]
        out.append("")
    return "\n".join(out)


def replay(reviewed_file: Path = REVIEWED, jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR,
           leak_tests: tuple[str, ...] | None = None) -> dict:  # fmt: skip
    """Her reviewed lines ({job_id: question}, her corrections in place) -> the data; empty answers left out."""
    jobs = [json.loads(line) for line in jobs_file.read_text(encoding="utf-8").splitlines()]
    same = ("job_id", "user", "question", "target", "reply")
    if [{k: j[k] for k in same} for j in jobs] != [{k: j[k] for k in same} for j in plan()]:
        raise WordsError("the saved jobs are not the plan: prepare again")
    reviewed = json.loads(reviewed_file.read_text(encoding="utf-8"))
    leak_tests = new_kinds.ft5_questions() if leak_tests is None else leak_tests
    out, left = {"train": [], "validation": []}, Counter()
    for job in jobs:
        question = reviewed.get(job["job_id"])
        if question is None:
            left["not approved"] += 1
            continue
        if job["target"] and not job["rows"]:
            left["empty answer"] += 1
            continue
        if new_kinds.test_leaks(question, leak_tests) or _rejected(question):
            left["leaks a test question or a rejected spelling"] += 1
            continue
        prompt = build_prompt(question, UserNames(**job["names"]), date.fromisoformat(job["today"]), (),
                              gender=gender_of(job["user"]))  # fmt: skip
        kind = "clarify" if job["kind"] == "C4t" else "sql"
        labels = {"template": job["kind"], "kind": kind,
                  "language": job["language"], "user": job["user"], "split": job["split"], "spec": job["job_id"],
                  "part": "named_years", "from_spec": job["from_spec"], "from_template": job["template"],
                  "result_rows": job["rows"], **({"year": job["year"]} if job.get("year") else {})}  # fmt: skip
        out[job["split"]].append({"messages": [{"role": "user", "content": prompt},
                                               {"role": "assistant", "content": job["target"] or job["reply"]}],
                                  "labels": labels})
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"named_years_{split}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {split: dict(Counter(r["labels"]["template"] for r in rows)) for split, rows in out.items()} | {
        "left out": dict(left)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--plan", "--prepare", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.plan:
        jobs = plan()
        PLAN_FILE.parent.mkdir(parents=True, exist_ok=True)
        PLAN_FILE.write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
        REVIEW_FILE.write_text(review_page(jobs), encoding="utf-8")
        print(len(jobs), "jobs", dict(Counter((j["kind"], j["split"]) for j in jobs)))
    elif args.prepare:
        saved = prepare()
        print(len(saved), "jobs; empty:", [j["job_id"] for j in saved if j["target"] and not j["rows"]])
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
