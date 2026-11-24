"""Batch 5 pre-flight set 18 (the lead's decisions, 2026-11-24): how-to questions, receipt lists, thresholds.

    python -m research.dataset.app_questions --plan      # -> raw/batch5/app_questions/plan.json
    python -m research.dataset.app_questions --prepare   # seed each user, run every gold as the app would (the BUILDER)
    python -m research.dataset.app_questions --review    # -> raw/batch5/app_questions_review.md
    python -m research.dataset.app_questions --replay    # -> data/batch5/app_questions_{split}.jsonl

- 18a, how to use the app ("kif bzid fatoura?", "how do I delete a receipt?"): UNSUPPORTED, the receipts cannot
  answer it; 20 lines, some first messages, some after an answer (one of her approved questions with its gold).
- 18b, "show me my receipts {period}": the period's receipts, date, shop and total, by date (the talk set's
  "receipts list", talk_build.py's shape); 30 lines, the periods spread.
- 18c, a threshold ("did I spend more than $100 this week?"): the period's total, so the answer can say it; 25
  lines, the amount always in the question.
Budgets are not here: they stay UNSUPPORTED. The Arabizi lines are new (new_phrases.md, set 18).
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

from app.domain.assistant.prompt import Exchange, UserNames, build_prompt

from research.dataset import batch5, build, chat_gaps, test_copies
from research.dataset import templates as t
from research.dataset.answers_build import REJECTED
from research.dataset.checks import _ARABIC
from research.dataset.rerender import read_prompt
from research.dataset.users import gender_of, remove_user, seed_user

RAW_DIR = build.RAW_DIR / "batch5" / "app_questions"
PLAN_FILE = RAW_DIR / "plan.json"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEW_FILE = build.RAW_DIR / "batch5" / "app_questions_review.md"
DATA_DIR = build.DATA_DIR / "batch5"
SEED = "fyp-dataset/batch5-app-questions"
EVERYDAY = ("this_month", "last_month", "this_week", "last_week")
A_PERIOD = {"this_month": "hal shaher", "last_month": "el shaher li mara2", "this_week": "hal jem3a",
            "last_week": "el jem3a li mar2it"}  # fmt: skip
E_PERIOD = {"this_month": "this month", "last_month": "last month", "this_week": "this week", "last_week": "last week"}
# (language, line, after an answer?)
HOW_TO = (("arabizi", "kif bzid fatoura?", False), ("arabizi", "kif bem7e fatoura?", False),
          ("arabizi", "leh ma 3am tbayen el fatoura?", False), ("arabizi", "kif bsawwer fatoura?", True),
          ("arabizi", "kif b3adel fatoura ghalat?", True), ("arabizi", "kif bghayyer el category taba3 fatoura?", False),
          ("arabizi", "wen bshuf el fwatir li zedton?", True), ("arabizi", "kif bem7e fatoura zedta ghalat?", True),
          ("arabizi", "kif bsakker el account?", False), ("arabizi", "kif bzid fatoura bala soura?", True),
          ("mixed", "kif ba3mel add la receipt?", False), ("mixed", "how do I delete fatoura?", True),
          ("mixed", "leh el receipt ma 3am tbayen?", False), ("mixed", "kif ba3mel scan la fatoura?", True),
          ("english", "How do I add a receipt?", False), ("english", "How do I delete a receipt?", False),
          ("english", "Why isn't my receipt showing up?", True), ("english", "How do I change a receipt's category?", False),
          ("english", "How do I scan a receipt?", True), ("english", "Can I edit a receipt I added by mistake?", False))
LIST_FORMS = {"arabizi": ("Be2dar shouf fawatir {a}?", "farjine fwatire {a}", "shu fwatire {a}?"),
              "mixed": ("show me my fwatir {a}",), "english": ("Show me my receipts {e}.", "List my receipts from {e}.")}
THRESHOLD_FORMS = {"arabizi": ("sarafet aktar men {amount}$ {a}?", "sarafet a2al men {amount}$ {a}?",
                               "{a}, sarafet aktar men {amount}$?"),
                   "mixed": ("did I spend aktar men {amount}$ {a}?",),
                   "english": ("Did I spend more than ${amount} {e}?", "Have I spent over ${amount} {e}?",
                               "Was my spending {e} under ${amount}?")}  # fmt: skip
COUNTS = {"how to": 20, "receipts list": 30, "threshold": 25}
LANGS = ("arabizi", "arabizi", "mixed", "english", "arabizi", "english", "arabizi", "arabizi", "mixed", "english")
AMOUNTS = (50, 100, 150, 200, 300, 500)


class AppQuestionsError(ValueError):
    """A plan or line that breaks the set's rules."""


def _list_sql(p) -> str:
    return f"SELECT receipt_date, vendor, currency, total FROM receipts{t._where(p.sql)} ORDER BY receipt_date"


def plan(stored=None) -> list[dict]:
    stored = stored or batch5.load_stored()
    jobs, users = [], [*batch5.TRAIN, *batch5.VALIDATION]
    turn, used = 0, set()
    for kind, count in COUNTS.items():
        rng = random.Random(f"{SEED}/{kind}")
        for index in range(count):
            number = users[turn % len(users)]
            turn += 1
            data = batch5.user_data(number)
            split = "train" if number in batch5.TRAIN else "validation"
            first = None
            if kind == "how to":
                language, line, after = HOW_TO[index]
                reply, slot = "UNSUPPORTED", {}
                if after:
                    first = next(s for s in sorted(stored[number], key=lambda s: s.spec) if s.kind == "sql" and s.spec not in used)
                    used.add(first.spec)
            else:
                language = LANGS[index % len(LANGS)]
                names = [n for n in EVERYDAY if data.receipts_in(chat_gaps._period(n, data.today))]
                name = names[index % len(names)]
                p = chat_gaps._period(name, data.today)
                forms = (LIST_FORMS if kind == "receipts list" else THRESHOLD_FORMS)[language]
                amount = AMOUNTS[index % len(AMOUNTS)]
                line = forms[index % len(forms)].format(a=A_PERIOD[name], e=E_PERIOD[name], amount=amount)
                reply = _list_sql(p) if kind == "receipts list" else t.money("receipts", "total", p.sql)
                slot = {"period": name, **({"amount": amount} if kind == "threshold" else {})}
            jobs.append({"job_id": f"b5-app-{split[0]}-{len(jobs)}", "kind": kind, "user": number,
                         "gender": gender_of(number).value, "split": split, "today": data.today.isoformat(),
                         "language": language, "line": line, "reply": reply, "slot": slot,
                         "first": chat_gaps._first_from_stored(first) if first else None})  # fmt: skip
    check(jobs)
    return jobs


def check(jobs: list[dict]) -> None:
    for job in jobs:
        line = job["line"]
        if _ARABIC.search(line) or "abssat" in line.lower() or "{" in line or any(
                re.search(rf"(?<!\w){re.escape(w)}(?!\w)", line, re.I) for w in REJECTED):  # fmt: skip
            raise AppQuestionsError(f"{job['job_id']}: {line!r}")
        if job["kind"] == "how to" and job["reply"] != "UNSUPPORTED":
            raise AppQuestionsError(f"{job['job_id']}: a how-to question is UNSUPPORTED")
        if job["kind"] == "receipts list" and not job["reply"].startswith("SELECT receipt_date, vendor, currency, total FROM receipts"):
            raise AppQuestionsError(f"{job['job_id']}: a receipts list is each receipt's date, shop and total")
        if job["kind"] == "threshold":
            if str(job["slot"]["amount"]) not in line:
                raise AppQuestionsError(f"{job['job_id']}: the amount must be in the question")
            if not job["reply"].startswith("SELECT currency, SUM(total)") or str(job["slot"]["amount"]) in job["reply"]:
                raise AppQuestionsError(f"{job['job_id']}: a threshold's gold is the period's total, the amount not in it")
        if "budget" in line.lower():
            raise AppQuestionsError(f"{job['job_id']}: budgets stay UNSUPPORTED, not in this set")


def prepare(jobs_file: Path = JOBS_FILE) -> list[dict]:
    """The BUILDER's step: names and rows (a how-to job has no query)."""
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
                    if job["reply"].startswith("SELECT"):
                        result = services.assistant.run_query(user_id, rules.prepare(guard.check(job["reply"]), names,
                                                                                     user.today))  # fmt: skip
                        job["rows"] = sum(1 for row in result.rows if any(v not in (None, 0) for v in row))
            finally:
                remove_user(services, user_id)
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in jobs), encoding="utf-8")
    return jobs


def examples(jobs: list[dict], held_out) -> tuple[list[dict], int]:
    check(jobs)
    out, copies = [], 0
    for job in jobs:
        if job.get("rows", 1) == 0:
            continue
        if test_copies.copies(job["line"], held_out):
            copies += 1
            continue
        history = ()
        if job["first"]:
            history = (Exchange(chat_gaps._stored_question(job["first"], 0, job["language"])[1], job["first"]["reply"]),)
        prompt = build_prompt(job["line"], UserNames(**job["names"]), date.fromisoformat(job["today"]), history,
                              gender=gender_of(job["user"]))  # fmt: skip
        labels = {"template": {"how to": "U18", "receipts list": "B18", "threshold": "T18"}[job["kind"]],
                  "kind": "unsupported" if job["reply"] == "UNSUPPORTED" else "sql", "language": job["language"],
                  "user": job["user"], "split": job["split"], "spec": job["job_id"], "result_rows": job.get("rows"),
                  "history": len(history), "part": "app_questions", "app_question": job["kind"]}  # fmt: skip
        out.append({"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": job["reply"]}],
                    "labels": labels})
    return out, copies


def review(jobs: list[dict]) -> str:
    out = ["# How-to questions, receipt lists and thresholds (name only the wrong ones)", "",
           "How to use the app: Fatourati cannot answer it from the receipts (UNSUPPORTED). A list of receipts: each",
           "receipt's date, shop and total. A threshold: the period's total, so the answer says if it is more or less.",
           "Every Arabizi line here is new to you (⚠).", ""]  # fmt: skip
    for job in jobs:
        before = f"_{chat_gaps._stored_question(job['first'], 0, job['language'])[1]}_ (yours)  →  " if job["first"] else ""
        mark = "  ⚠ new" if job["language"] != "english" else ""
        out.append(f"- `{job['job_id']}` ({job['language']}) {before}**{job['line']}** — {job['kind']}{mark}")
    return "\n".join(out) + "\n"


def replay(jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR, held_out=None) -> dict:
    jobs = [json.loads(line) for line in jobs_file.read_text(encoding="utf-8").splitlines()]
    if [(j["job_id"], j["line"], j["reply"]) for j in jobs] != [(j["job_id"], j["line"], j["reply"]) for j in plan()]:
        raise AppQuestionsError("the saved jobs are not the plan: prepare again")
    found, copies = examples(jobs, test_copies.test_texts() if held_out is None else held_out)
    out = {"train": [], "validation": []}
    for example in found:
        out[example["labels"]["split"]].append(example)
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"app_questions_{split}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")  # fmt: skip
    return {split: dict(Counter(r["labels"]["app_question"] for r in rows)) for split, rows in out.items()} | {
        "copies of test questions, dropped": copies}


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
        print(len(jobs), "jobs:", dict(Counter((j["kind"], j["split"]) for j in jobs)), dict(Counter(j["language"] for j in jobs)))
    elif args.prepare:
        print(len(prepare()), "jobs prepared")
    elif args.review:
        REVIEW_FILE.write_text(review(json.loads(PLAN_FILE.read_text(encoding="utf-8"))), encoding="utf-8")
        print("written", REVIEW_FILE)
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
