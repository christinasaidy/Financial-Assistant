"""Batch 5: "how often do I buy X" for an item, with no period (her rulings, 2026-11-23; PROGRESS.md "how often").

    python -m research.dataset.how_often --plan      # the lines and their users
    python -m research.dataset.how_often --prepare   # seed each user, run every target as the app would -> jobs.jsonl
    python -m research.dataset.how_often --replay    # -> data/batch5/how_often_{split}.jsonl

Her ruling: "how often do I buy X" with no period is times per month over the last 3 complete months, as the shops'
B13 ("how often aam ruh aa X"): the receipts with the item in those 3 months, and that number divided by 3. The past
"kam marra shtarayt X" / "across all my receipts" stays a count over all receipts (T14): not touched here.

- The batch 3-4 users (kinds.users(): the reviewed catalogue, as every new kind of batch 5), train and validation
  never mixed; an item the user bought on at least 2 receipts in the last 3 complete months before their today, not a
  bill, a subscription or a service (nor water, which is never counted alone, nor fuel: "jib benzine" unconfirmed);
- her approved wordings, rotated in turn, with her spellings 3am / aam and jib / jeeb: 2 lines in 3 Arabizi or mixed,
  1 in 3 English;
- the item word in an Arabizi or mixed line is how her approved lines (batches 2-4, Arabizi or mixed) say that item,
  most used first ("t7in", never the English name); an item they never say in her own word is asked only in English
  or mixed lines, by its English name; the English line leaves out the items
  that would need "a" ("How often do I buy jacket?");
- no line near a test question; every target runs through the app on the seeded user (removed after); an empty
  answer is left out, as in every part.
"""

import argparse
import json
import random
import re
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import date
from functools import cache
from pathlib import Path

from app.domain.assistant.prompt import UserNames, build_prompt

from research.dataset import build
from research.dataset import templates as t
from research.dataset.answers_build import REJECTED
from research.dataset.batch4 import load_batch4_catalogue
from research.dataset.checks import near_duplicate
from research.dataset.kinds import users
from research.dataset.rerender import UnreadablePrompt, read_prompt
from research.dataset.users import gender_of, remove_user, seed_user
from research.dataset.words import WordsError, _rows

RAW_DIR = build.RAW_DIR / "batch5" / "how_often"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
DATA_DIR = build.DATA_DIR / "batch5"
SEED = "fyp-dataset/batch5-how-often"
TEMPLATE = "B13i"  # B13 (how often I go to a shop) for an item; B14 is batch 4's summary
WANT = {"train": 40, "validation": 4}
LEAST_RECEIPTS = 2  # in the last 3 complete months
MONTHS = ("receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '3 months' "
          "AND receipt_date < date_trunc('month', CURRENT_DATE)")  # fmt: skip

# Her approved wordings (2026-11-23); {aam} and {jib} take her spellings in turn.
ARABIZI = (
    ("arabizi", "kam marra {aam} {jib} {x} 3adatan?"),
    ("arabizi", "kam marra bel shaher {aam} {jib} {x}?"),
    ("arabizi", "3adatan kam marra {aam} {jib} {x}?"),
    ("mixed", "how often {aam} {jib} {x}?"),
    ("arabizi", "kam marra beshtre {x} bel shaher?"),
    ("arabizi", "kam marra beshtere {x} bel shaher?"),
)
ENGLISH = ("english", "How often do I buy {x}?")
SPELLINGS = (("3am", "jib"), ("aam", "jeeb"), ("aam", "jib"), ("3am", "jeeb"))

NOT_ITEMS = frozenset({"Utilities", "Subscriptions"})  # bills and subscriptions (every item only some vendors sell)
SERVICES = frozenset({"taxi ride", "parking", "car wash", "haircut", "pool entry", "gym membership", "cinema ticket",
                      "delivery fee", "argile"})  # fmt: skip
LEFT_OUT = frozenset({"water", "fuel", "heated tobacco device"})  # water is never counted alone (her ruling); "jib
# benzine" is not confirmed; the iqos device is not bought every month (its sticks are)
AVOIDED = frozenset({"toun", "gazoz", "safra jale", "man2ish", "noodle", "fershet sean"})  # her notes: not these
# One of these is "a jacket" in English, never a bare "How often do I buy jacket?": not asked in the English line.
COUNTABLE = frozenset({"toy", "light bulb", "jacket", "croissant", "burger", "cable", "toothbrush", "dress", "shirt",
                       "t-shirt", "bag", "wallet", "charger", "mouse", "keyboard", "power bank", "notebook", "pen",
                       "book", "board game", "video game", "frying pan", "phone case", "screen protector", "yoga mat",
                       "donut", "crepe", "sponge", "whole chicken", "energy drink", "salad", "latte", "cappuccino",
                       "espresso", "iced coffee", "kaak", "heated tobacco device", "maamoul"})  # fmt: skip
SEEN_AT_LEAST = 2  # times her approved lines say a word for the item


def _said(word: str, text: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, re.IGNORECASE) is not None


def target(item: str) -> str:
    return (f"SELECT COUNT(DISTINCT receipt_id) AS times, ROUND(COUNT(DISTINCT receipt_id) / 3.0, 1) AS times_per_month "
            f"FROM purchases WHERE {t.item_is(item)} AND {MONTHS}")  # fmt: skip


def three_months(today: date) -> tuple[date, date]:
    """The last 3 complete months before today: their first day, and the first day of this month."""
    end = date(today.year, today.month, 1)
    month = today.month - 3
    return date(today.year + (month - 1) // 12, (month - 1) % 12 + 1, 1), end


def receipts_with(data, item: str) -> int:
    start, end = three_months(data.today)
    return sum(1 for r in data.user.receipts if start <= r.day < end and any(line.item == item for line in r.lines))


@cache
def said_in_arabizi() -> dict[str, Counter]:
    """Per item, how often her approved Arabizi or mixed lines (batches 2-4) say each of its words."""
    catalogue = load_batch4_catalogue()
    known = {item.name: item for item in catalogue.items}
    seen: dict[str, Counter] = defaultdict(Counter)
    for source in ("batch2", "batch3", "batch4"):
        for split in ("train", "validation"):
            for line in (build.DATA_DIR / source / f"{split}.jsonl").read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                if row["labels"]["kind"] != "sql" or row["labels"]["language"] == "english":
                    continue
                try:
                    question = read_prompt(row["messages"][0]["content"]).question
                except UnreadablePrompt:
                    continue
                for name in re.findall(r"item_name = '((?:[^']|'')*)'", row["messages"][1]["content"]):
                    item = known.get(name.replace("''", "'"))
                    for word in t.item_words(item) if item else ():
                        if _said(word, question):
                            seen[item.name][word] += 1
    return dict(seen)


def arabizi_words(item: str) -> tuple[str, ...]:
    """Her own words for the item (not its English name), the 2 her Arabizi lines say most, each said at least twice:
    ("t7in", "ta7in") for flour. None: the item is asked only in English or mixed lines, by its English name."""
    said = said_in_arabizi().get(item, Counter())
    usable = [w for w, n in said.items() if n >= SEEN_AT_LEAST and w.lower() != item.lower()
              and w.lower() not in AVOIDED and not any(_said(r, w) for r in REJECTED)]  # fmt: skip
    usable.sort(key=lambda w: -said[w])
    return tuple(usable[:2])


def can_ask(data, item: str) -> bool:
    found = data.catalogue.item(item)
    return (found.category not in NOT_ITEMS and item not in SERVICES | LEFT_OUT
            and receipts_with(data, item) >= LEAST_RECEIPTS)  # fmt: skip


def spelling(turn: int) -> tuple[str, str]:
    """Her spellings in turn, shifted by one each round: the 4 wordings that take them come round in step with them,
    so without the shift each wording would always get the same spelling."""
    return SPELLINGS[(turn + turn // len(SPELLINGS)) % len(SPELLINGS)]


def _slots(count: int) -> list[tuple[str, str]]:
    """The wordings in turn: every third line English, the others her Arabizi and mixed ones in order."""
    out, other = [], 0
    for index in range(count):
        if index % 3 == 2:
            out.append(ENGLISH)
        else:
            out.append(ARABIZI[other % len(ARABIZI)])
            other += 1
    return out


def plan(held_out: tuple[str, ...] | None = None) -> list[dict]:
    held_out = build.test_questions(None) if held_out is None else held_out
    rng = random.Random(SEED)
    everyone = users()
    jobs, spelled, worded = [], 0, Counter()
    for split, count in WANT.items():
        pool = [(n, d) for n, s, d in everyone if s == split]
        rng.shuffle(pool)
        items_used, asked = Counter(), set()
        for turn, (language, wording) in enumerate(_slots(count)):
            for attempt in range(len(pool)):
                number, data = pool[(turn + attempt) % len(pool)]
                choices = [i for i in data.items if (number, i) not in asked and can_ask(data, i)
                           and (i not in COUNTABLE if language == "english" else
                                language == "mixed" or arabizi_words(i))]  # fmt: skip
                rng.shuffle(choices)
                choices.sort(key=lambda i: items_used[i])
                found = None
                for item in choices:
                    words = arabizi_words(item)
                    x = item if language == "english" or not words else words[worded[item] % len(words)]
                    aam, jib = spelling(spelled)
                    question = wording.format(x=x, aam=aam, jib=jib)
                    if not near_duplicate(question, held_out):
                        found = item, x, question
                        break
                if found is None:
                    continue
                item, x, question = found
                if "{aam}" in wording:
                    spelled += 1
                if language != "english" and arabizi_words(item):
                    worded[item] += 1
                items_used[item] += 1
                asked.add((number, item))
                jobs.append({"job_id": f"h-{split[0]}-{len(jobs)}", "user": number, "split": split,
                             "today": data.today.isoformat(), "item": item, "word": x, "language": language,
                             "wording": wording, "question": question, "target": target(item),
                             "planned_times": receipts_with(data, item)})  # fmt: skip
                break
            else:
                raise WordsError(f"{split}: no user can ask {wording!r}")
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
                    result = services.assistant.run_query(user_id, rules.prepare(guard.check(job["target"]), names,
                                                                                 user.today))  # fmt: skip
                    job["rows"] = _rows(result)
                    job["value"] = [str(v) for v in result.rows[0]] if result.rows else None
            finally:
                remove_user(services, user_id)
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in jobs), encoding="utf-8")
    return jobs


def _empty(job: dict) -> bool:
    return not job["rows"] or job["value"] is None or job["value"][0] in ("0", "None")


def replay(jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR) -> dict:
    jobs = [json.loads(line) for line in jobs_file.read_text(encoding="utf-8").splitlines()]
    same = ("job_id", "user", "question", "target")
    if [{k: j[k] for k in same} for j in jobs] != [{k: j[k] for k in same} for j in plan()]:
        raise WordsError("the saved jobs are not the plan: prepare again")
    out, empty = {"train": [], "validation": []}, []
    for job in jobs:
        if _empty(job):
            empty.append(job["job_id"])
            continue
        prompt = build_prompt(job["question"], UserNames(**job["names"]), date.fromisoformat(job["today"]), (),
                              gender=gender_of(job["user"]))  # fmt: skip
        labels = {"template": TEMPLATE, "kind": "sql", "language": job["language"], "user": job["user"],
                  "split": job["split"], "spec": job["job_id"], "part": "how_often",
                  "period": "last_3_complete_months", "item": job["item"], "result_rows": job["rows"]}  # fmt: skip
        out[job["split"]].append({"messages": [{"role": "user", "content": prompt},
                                               {"role": "assistant", "content": job["target"]}], "labels": labels})
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"how_often_{split}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {split: dict(sorted(Counter(r["labels"]["language"] for r in rows).items())) for split, rows in out.items()} | {
        "empty, left out": empty}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--plan", "--prepare", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.plan:
        jobs = plan()
        for j in jobs:
            print(j["job_id"], j["user"], j["item"], j["planned_times"], "|", j["question"])
        print(len(jobs), "jobs:", dict(Counter(j["split"] for j in jobs)), dict(Counter(j["language"] for j in jobs)),
              "most on one user:", Counter(j["user"] for j in jobs).most_common(1))  # fmt: skip
    elif args.prepare:
        saved = prepare()
        print(len(saved), "jobs; empty:", [j["job_id"] for j in saved if _empty(j)])
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
