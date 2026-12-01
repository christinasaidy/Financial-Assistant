"""Batch 5 pre-flight set 15: new users with short lists (approved 2026-11-24; the BUILDER's users 60-67, SHORT_USERS).

    python -m research.dataset.short_lists --jobs     # the WRITER's lines -> raw/batch5/short_lists/jobs.jsonl
    python -m research.dataset.short_lists --review   # -> raw/batch5/short_lists_review.md

A new user has few items and shops (5-10 items, 4-8 shops; user 61 none at all, 65 shops but no items). A question
about something on their lists gets its SQL. One about something not on them gets the can't-find question back,
the stored forms ("ma edert le2e fatoura 3an {x}", "ma la2ayt fatoura bi {x}"; English "I can't find ... on your
receipts. Which item do you mean?"). A total still gets SQL, also for 61 (its answer is the app's own "no receipts"
message, so the BUILDER keeps 61's empty totals: kind "none-yet").
The lists come from the users themselves (users.make_short_user), the same as the app shows after seeding. The
BUILDER's short_lists_build.py prepares and replays (data/batch5/short_lists_{split}.jsonl).
"""

import argparse
import json
import re
from collections import Counter
from datetime import date

from research.dataset import batch5, build, chat_gaps, users
from research.dataset import templates as t
from research.dataset.answers_build import REJECTED
from research.dataset.batch4 import load_batch4_catalogue
from research.dataset.checks import _ARABIC

RAW_DIR = build.RAW_DIR / "batch5" / "short_lists"
LINES_FILE = RAW_DIR / "lines.json"  # the WRITER's lines
JOBS_FILE = RAW_DIR / "jobs.jsonl"  # the BUILDER reads this
REVIEW_FILE = build.RAW_DIR / "batch5" / "short_lists_review.md"
SQL_KINDS = ("shop total", "item total", "shop visits", "category total", "total")
CANT_KINDS = ("cant item", "cant shop")
LANGUAGES = ("arabizi", "mixed", "english")
CANT = {("cant item", False): "CLARIFY: ma edert le2e fatoura 3an {x}", ("cant shop", False): "CLARIFY: ma la2ayt fatoura bi {x}",
        ("cant item", True): "CLARIFY: I can't find {x} on your receipts. Which item do you mean?",
        ("cant shop", True): "CLARIFY: I can't find any receipts from {x}. Which shop do you mean?"}  # fmt: skip


class ShortListsError(ValueError):
    """A line that breaks the set's rules."""


def lists(number: int, catalogue=None) -> dict[str, list[str]]:
    """The user's items, shops and categories, as their receipts give them (the app's lists after seeding)."""
    user = users.make_short_user(catalogue or load_batch4_catalogue(), number)
    categories = {r.category for r in user.receipts} | {line.category for r in user.receipts for line in r.lines
                                                         if line.category}  # fmt: skip
    return {"items": sorted(user.items), "shops": sorted(user.shops), "categories": sorted(categories),
            "today": user.today.isoformat()}  # fmt: skip


def _period_sql(name: str, today) -> str:
    return "" if name == "none" else chat_gaps._period(name, today).sql


def gold(line: dict, today) -> str:
    kind, name = line["kind"], line["name"]
    if kind in CANT_KINDS:
        return CANT[(kind, line["language"] == "english")].format(x=line["says"] if line["language"] != "english" else name)
    p = _period_sql(line["period"], today)
    if kind == "shop total":
        return t.money("receipts", "total", f"vendor = {t.quoted(name)}", p)
    if kind == "item total":
        return t.money("purchases", "line_total", t.item_is(name), p)
    if kind == "shop visits":
        return batch5._times("receipts", "visits", f"vendor = {t.quoted(name)}", p)
    if kind == "category total":
        return t.money("category_spending", "amount", f"category = {t.quoted(name)}", p)
    if kind == "total":
        return t.money("receipts", "total", p)
    raise ShortListsError(f"no kind {kind!r}")


def problems(line: dict, own: dict) -> list[str]:
    found = []
    if line["user"] not in users.SHORT_USERS:
        found.append(f"user {line['user']} is not a short user")
    if line["language"] not in LANGUAGES:
        found.append(f"unknown language {line['language']!r}")
    q = line["question"]
    if not q.strip() or len(q) > 300 or _ARABIC.search(q):
        found.append("blank, too long or Arabic script")
    found += [f"rejected spelling {w!r}" for w in REJECTED if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", q, re.I)]
    if "abssat" in q.lower():
        found.append("abssat")
    if line["says"] and line["says"].lower() not in q.lower():
        found.append(f"does not say {line['says']!r}")
    where = {"shop total": "shops", "shop visits": "shops", "cant shop": "shops", "item total": "items",
             "cant item": "items", "category total": "categories"}.get(line["kind"])  # fmt: skip
    if line["kind"] in SQL_KINDS and where and line["name"] not in own[where]:
        found.append(f"{line['name']!r} is not on the user's {where}: it would be the can't-find question")
    if line["kind"] in CANT_KINDS and line["name"] in own[where]:
        found.append(f"{line['name']!r} is on the user's {where}: it is a question with SQL")
    if line["kind"] in SQL_KINDS and line["period"] not in ("none", "this_month", "last_month", "this_week", "last_week"):
        found.append(f"unknown period {line['period']!r}")
    return found


def jobs(lines: list[dict]) -> list[dict]:
    catalogue = load_batch4_catalogue()
    own = {n: lists(n, catalogue) for n in users.SHORT_USERS}
    out = []
    for index, line in enumerate(lines):
        if bad := problems(line, own[line["user"]]):
            raise ShortListsError(f"line {index} {line['question']!r}: {'; '.join(bad)}")
        split = users.SHORT_USERS[line["user"]][0]
        today = date.fromisoformat(own[line["user"]]["today"])
        none_yet = not own[line["user"]]["items"]  # 61 (nothing) and 65 (no items printed)
        kind = "cant-find" if line["kind"] in CANT_KINDS else "sql"
        if none_yet and (line["kind"] == "cant item" or not own[line["user"]]["shops"]):
            kind = "none-yet"
        out.append({"job_id": f"b5-sl-{split[0]}-{index}", "user": line["user"], "split": split,
                    "language": line["language"], "question": line["question"], "gold": gold(line, today),
                    "kind": kind, "asks": line["kind"], "name": line["name"], "period": line["period"]})  # fmt: skip
    return out


def review(found: list[dict]) -> str:
    out = ["# New users with short lists: lines to review (name only the wrong ones)", "",
           "Each user has only a few items and shops. A question about one of them gets its SQL; one about something",
           "not on their lists gets the can't-find question back (your stored forms).", ""]
    for job in found:
        what = job["gold"] if job["gold"].startswith("CLARIFY") else f"SQL ({job['asks']}, {job['period']})"
        out.append(f"- `{job['job_id']}` (user {job['user']}, {job['language']}) **{job['question']}** → {what}")
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--jobs", "--review"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    found = jobs(json.loads(LINES_FILE.read_text(encoding="utf-8")))
    if args.jobs:
        JOBS_FILE.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in found), encoding="utf-8")
        print(len(found), "jobs:", dict(Counter((j["split"], j["kind"]) for j in found)))
    else:
        REVIEW_FILE.write_text(review(found), encoding="utf-8")
        print("written", REVIEW_FILE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
