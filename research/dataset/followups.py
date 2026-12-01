"""Batch 5 pre-flight set 13: the length shortcut (approved 2026-11-24; her phrasings, new_phrases.md 9-19).

    python -m research.dataset.followups --plan      # -> raw/batch5/followups/plan.json
    python -m research.dataset.followups --prepare   # seed each user, run every new SQL as the app would (the BUILDER)
    python -m research.dataset.followups --review    # -> raw/batch5/followups_review.md
    python -m research.dataset.followups --replay    # -> data/batch5/followups_{split}.jsonl

"5 words or fewer = it follows on from the chat" is right 87% of the time. To break the shortcut:
- 100 long follow-ups (6+ words) that need the chat: the earlier question again for another period (30), only the
  ones from a shop (25), more or less than last month (20), the other measure, money or visits (25);
- 60 short questions (5 words or fewer) that do not: each names its own subject or says "bel majmou3 / kel" (her
  rule), and its SQL is the same whatever came before.
Every chat starts with one of her approved stored lines and its own gold; every new SQL is built from that turn's
pieces, as the chat gaps are. The Arabizi lines are her reviewed forms, filled in; English and mixed are the WRITER's.
"""

import argparse
import json
import random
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

RAW_DIR = build.RAW_DIR / "batch5" / "followups"
PLAN_FILE = RAW_DIR / "plan.json"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEW_FILE = build.RAW_DIR / "batch5" / "followups_review.md"
DATA_DIR = build.DATA_DIR / "batch5"
SEED = "fyp-dataset/batch5-followups"
COUNTS = {"period": 40, "filter": 23, "compare": 17, "measure": 20,  # long, need the chat (filter: all there are)
          "last receipt": 15, "receipt count": 15, "top shop": 15, "top category": 15}  # her 19 deleted (2026-11-24)
LONG = ("period", "filter", "compare", "measure")
LANGS = ("arabizi", "arabizi", "mixed", "english", "arabizi", "english", "arabizi", "mixed", "arabizi", "english")
EVERYDAY = ("this_month", "last_month", "this_week", "last_week")
A_PERIOD = {"this_month": "hal shaher", "last_month": "el shaher el madi", "this_week": "hal jem3a",
            "last_week": "el jem3a li mar2it"}  # fmt: skip
A_LAL = {"this_month": "la hal shaher", "last_month": "lal shaher el madi", "this_week": "la hal jem3a",
         "last_week": "lal jem3a li mar2it"}  # fmt: skip
E_PERIOD = {"this_month": "this month", "last_month": "last month", "this_week": "this week", "last_week": "last week"}


class FollowupsError(ValueError):
    """A plan or line that breaks the set's rules."""


def line_for(kind: str, language: str, n: int, slot: dict) -> str:
    """The line: her reviewed form (new_phrases.md) for Arabizi, the WRITER's for English and mixed, picked in turn."""
    p, shop = slot.get("period"), slot.get("shop")
    forms = {
        "period": {"arabizi": [f"nafs el shi bas {A_LAL.get(p, '')}", f"ok w adesh sarafet honik {A_PERIOD.get(p, '')} kamen?"],
                   "mixed": [f"same thing bas {A_LAL.get(p, '')} please"],
                   "english": [f"Same thing, but for {E_PERIOD.get(p, '')} please.", f"And what about {E_PERIOD.get(p, '')}, same question?"]},
        "filter": {"arabizi": [f"ok w hayda bas li jebton mn {shop}?"], "mixed": [f"same thing bas li jebton mn {shop} please"],
                   "english": [f"Same thing but only for the ones from {shop}, please."]},
        "compare": {"arabizi": [f"w hayda aktar aw a2al mn {A_PERIOD.get(slot.get('against'), '')}?"],
                    "mixed": [f"ok w hayda more or less than {E_PERIOD.get(slot.get('against'), '')}?"],
                    "english": [f"And is that more or less than {E_PERIOD.get(slot.get('against'), '')}?"]},
        "measure-times": {"arabizi": ["w kam marra rehet honik kamen, msh bas adey sarafet?"],
                          "mixed": ["w kam marra rehet honik kamen, not just how much?"],
                          "english": ["And how many times did I go there, not just how much?"]},
        "measure-money": {"arabizi": [f"w adde sarafet honik bel majmou3 {A_PERIOD.get(p, '')} kamen, msh bas kam marra?"],
                          "mixed": [f"w adde sarafet honik {A_PERIOD.get(p, '')}, not just how many times?"],
                          "english": ["And how much did I spend there in total, not just how many times?"]},
        "last receipt": {"arabizi": ["ekher fatoura emta?"], "mixed": ["ekher receipt emta?"],
                         "english": ["When was my last receipt?"]},
        "receipt count": {"arabizi": ["kam fatoura 3ende bel majmou3?"], "mixed": ["kam receipt 3ende bel majmou3?"],
                          "english": ["How many receipts in total?"]},
        "top shop": {"arabizi": ["aktar ma7al bedfa3 3endo?", "aktar mahal def3a eendo?", "aktar mahal defe3 eendo?"],
                     "mixed": ["top shop overall?"], "english": ["Top shop overall?"]},  # her 17 (2026-11-24)
        "top category": {"arabizi": ["aktar category def3a aalaya?"], "mixed": ["top category overall?"],
                         "english": ["Top category overall?"]},  # her 18 (2026-11-24)
    }  # fmt: skip
    key = kind if kind != "measure" else f"measure-{slot['to']}"
    options = forms[key][language]
    return options[n % len(options)]


def _money_or_times(first: batch5.Stored) -> str:
    return batch5._measure(first)


def _job(kind: str, data, mine, used, rng) -> tuple[batch5.Stored, dict] | None:
    """The first turn and the new turn's SQL (with its slot), or None when this user cannot give one."""
    for first in mine:
        if first.spec in used or not first.view or first.labels.get("period") not in EVERYDAY:
            continue
        p0 = first.labels["period"]
        item, shop = batch5._item_name(first.what), batch5._shop_name(first.what)
        if kind == "period":
            for name in [n for n in EVERYDAY if n != p0]:
                p = chat_gaps._period(name, data.today)
                has = (data.bought(p, item) if item else [r for r in data.receipts_in(p) if not shop or r.shop == shop])
                if has:
                    return first, {"period": name, "sql": batch5._target(first.view, _money_or_times(first), first.what, p.sql)}
        elif kind == "filter" and item and _money_or_times(first) == "money":
            p = chat_gaps._period(p0, data.today)
            shops = sorted({r.shop for r in data.receipts_in(p) for line in r.lines if line.item == item})
            if shops:  # more than one is better, one is still a fair "only the ones from"
                s = rng.choice(shops)
                return first, {"shop": s, "period": p0, "sql": t.money("purchases", "line_total", t.item_is(item),
                                                                     f"vendor = {t.quoted(s)}", p.sql)}  # fmt: skip
        elif kind == "filter" and not first.what and _money_or_times(first) == "money":  # a total, from one shop
            p = chat_gaps._period(p0, data.today)
            shops = sorted({r.shop for r in data.receipts_in(p) if not batch5._is_bill(data, r.shop)})
            if len(shops) > 1:
                s = rng.choice(shops)
                return first, {"shop": s, "period": p0, "sql": t.money("receipts", "total", f"vendor = {t.quoted(s)}", p.sql)}
        elif kind == "compare" and p0 in ("this_month", "this_week") and _money_or_times(first) == "money":
            return first, {"period": p0, "against": "last_month" if p0 == "this_month" else "last_week",
                           "sql": _compare_sql(first, "month" if p0 == "this_month" else "week")}  # fmt: skip
        elif kind == "measure" and shop:
            to = "times" if _money_or_times(first) == "money" else "money"
            return first, {"period": p0, "to": to, "sql": batch5._target(first.view, to, first.what, first.period)}
    return None


WEEK_SPAN = ("receipt_date >= date_trunc('week', CURRENT_DATE) - INTERVAL '1 week' "
             "AND receipt_date < date_trunc('week', CURRENT_DATE) + INTERVAL '1 week'")  # last week and this week


def _compare_sql(first: batch5.Stored, unit: str) -> str:
    """The earlier question's amount for this and the previous month (an N7, the T17 shape for a total) or week."""
    view, amount = first.view, "total" if first.view == "receipts" else "line_total"
    span = chat_gaps.N7_SPAN if unit == "month" else WEEK_SPAN
    return (f"SELECT date_trunc('{unit}', receipt_date) AS {unit}, currency, SUM({amount}) AS total_spent, "
            f"SUM({amount}_usd) AS total_spent_usd FROM {view}{t._where(first.what, span)} "
            f"GROUP BY {unit}, currency ORDER BY {unit}, currency")  # fmt: skip


def _short_sql(kind: str, slot: dict, data) -> str:
    if kind == "last receipt":
        return "SELECT MAX(receipt_date) AS last_time FROM receipts"
    if kind == "receipt count":
        return "SELECT COUNT(*) AS receipt_count FROM receipts"
    if kind == "top shop":
        return "SELECT vendor, SUM(total_usd) AS total_spent_usd FROM receipts GROUP BY vendor ORDER BY total_spent_usd DESC LIMIT 1"
    if kind == "top category":
        return ("SELECT category, SUM(amount_usd) AS total_spent_usd FROM category_spending WHERE category <> "
                "'Tax, discounts & rounding' GROUP BY category ORDER BY total_spent_usd DESC LIMIT 1")
    p = chat_gaps._period(slot["period"], data.today)
    return (f"SELECT vendor, SUM(total_usd) AS total_spent_usd FROM receipts WHERE {p.sql} GROUP BY vendor ORDER BY "
            "total_spent_usd DESC LIMIT 1")


def plan(stored=None) -> list[dict]:
    stored = stored or batch5.load_stored()
    jobs, n = [], 0
    for kind, count in COUNTS.items():
        rng = random.Random(f"{SEED}/{kind}")
        used, turn = set(), 0
        for index in range(count):
            split = "validation" if index % 10 == 9 else "train"
            users = batch5.TRAIN if split == "train" else batch5.VALIDATION
            for _ in range(len(users) * 6):
                number = users[turn % len(users)]
                turn += 1
                data = batch5.user_data(number)
                mine = sorted(stored[number], key=lambda s: s.spec)
                rng.shuffle(mine)
                if kind in LONG:
                    found = _job(kind, data, mine, used, rng)
                    if found:
                        break
                else:
                    first = next((s for s in mine if s.spec not in used and s.kind == "sql"), None)
                    p = rng.choice([x for x in EVERYDAY if data.receipts_in(chat_gaps._period(x, data.today))])
                    if first is not None:
                        slot = {"period": p} if kind == "top shop period" else {}
                        found = (first, {**slot, "sql": _short_sql(kind, slot, data)})
                        break
            else:
                raise FollowupsError(f"no {split} user allows a {kind} chat (number {index})")
            first, slot = found
            used.add(first.spec)
            language = LANGS[n % len(LANGS)]
            sql = slot.pop("sql")
            line = line_for(kind, language, index, slot)
            jobs.append({"job_id": f"b5-fu-{split[0]}-{len(jobs)}", "kind": kind, "user": number,
                         "gender": gender_of(number).value, "split": split, "today": data.today.isoformat(),
                         "language": language, "first": chat_gaps._first_from_stored(first), "line": line,
                         "slot": slot, "reply": sql, "role": "dependent" if kind in LONG else "independent"})  # fmt: skip
            n += 1
    check(jobs)
    return jobs


def check(jobs: list[dict]) -> None:
    for job in jobs:
        words = len(job["line"].split())
        if job["role"] == "dependent" and words <= 5:
            raise FollowupsError(f"{job['job_id']}: {job['line']!r} is a follow-up of 5 words or fewer")
        if job["role"] == "independent" and words > 5:
            raise FollowupsError(f"{job['job_id']}: {job['line']!r} is a short question of more than 5 words")
        if job["role"] == "independent" and any(n in job["reply"] for n in ("vendor = ", "item_name = ", "category = ")):
            raise FollowupsError(f"{job['job_id']}: a new question takes nothing from the chat")
        if _ARABIC.search(job["line"]) or "abssat" in job["line"].lower() or "  " in job["line"] or "{" in job["line"]:
            raise FollowupsError(f"{job['job_id']}: {job['line']!r}")
        if any(w in job["line"].split() for w in REJECTED):
            raise FollowupsError(f"{job['job_id']}: a rejected spelling")
        if not job["first"]["reply"].startswith("SELECT"):
            raise FollowupsError(f"{job['job_id']}: the chat starts with a real answer")


def prepare(jobs_file: Path = JOBS_FILE) -> list[dict]:
    """The BUILDER's step: names and the new SQL's rows, each user seeded and removed."""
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


def examples(jobs: list[dict]) -> list[dict]:
    check(jobs)
    out = []
    for job in jobs:
        if job.get("rows", 1) == 0:
            continue
        first_q = chat_gaps._stored_question(job["first"], 0, job["language"])[1]
        prompt = build_prompt(job["line"], UserNames(**job["names"]), date.fromisoformat(job["today"]),
                              (Exchange(first_q, job["first"]["reply"]),), gender=gender_of(job["user"]))  # fmt: skip
        labels = {"template": "F13", "kind": "sql", "language": job["language"], "user": job["user"],
                  "split": job["split"], "spec": job["job_id"], "result_rows": job.get("rows"), "history": 1,
                  "history_role": job["role"], "first_spec": job["first"]["spec"], "part": "followups",
                  "followup": job["kind"]}  # fmt: skip
        out.append({"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": job["reply"]}],
                    "labels": labels})
    return out


def review(jobs: list[dict]) -> str:
    out = ["# Long follow-ups and short new questions in a chat (name only the wrong ones)", "",
           "Each is a chat: your approved question first, then the new line. Long ones need the chat; short ones do",
           "not (each names what it asks about). The Arabizi lines are your reviewed forms (new_phrases.md 9-19).", ""]
    for job in jobs:
        q = chat_gaps._stored_question(job["first"], 0, job["language"])[1]
        flag = "  ⚠ a mixed line of mine, new to you" if job["language"] == "mixed" else ""
        out.append(f"- `{job['job_id']}` ({job['language']}, {job['role']}) _{q}_ (yours)  →  **{job['line']}** — {job['kind']}{flag}")
    return "\n".join(out) + "\n"


def replay(jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR, held_out=None) -> dict:
    jobs = [json.loads(line) for line in jobs_file.read_text(encoding="utf-8").splitlines()]
    if [(j["job_id"], j["reply"], j["line"]) for j in jobs] != [(j["job_id"], j["reply"], j["line"]) for j in plan()]:
        raise FollowupsError("the saved jobs are not the plan: prepare again")
    held_out = test_copies.test_texts() if held_out is None else held_out  # the agreed copy rule (2026-11-24)
    out, near = {"train": [], "validation": []}, 0
    for example in examples(jobs):
        if test_copies.copies(read_prompt(example["messages"][0]["content"]).question, held_out):
            near += 1
            continue
        out[example["labels"]["split"]].append(example)
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, found in out.items():
        (out_dir / f"followups_{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in found),
                                                          encoding="utf-8")  # fmt: skip
    return {split: dict(Counter(r["labels"]["followup"] for r in found)) for split, found in out.items()} | {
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
        print(len(jobs), "jobs:", dict(Counter((j["split"], j["role"]) for j in jobs)), dict(Counter(j["language"] for j in jobs)))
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
