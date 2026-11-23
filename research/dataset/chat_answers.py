"""Batch 5: answer examples for chats, where the answer must name what an EARLIER question asked about (her yes,
2026-11-23; the backend's answer prompt now lists the chat's earlier questions: build_answer_prompt(...,
earlier_questions=...)).

    python -m research.dataset.chat_answers --plan      # the chat rows to answer -> plan.json
    python -m research.dataset.chat_answers --prepare   # seed each user, run the SQL as the app would, build the
                                                        # app's answer prompt with the earlier questions -> jobs.jsonl
    python -m research.dataset.chat_answers --review    # the WRITER's answers -> chat_answers_review.md
    python -m research.dataset.chat_answers --replay    # her reviewed answers -> data/batch5/chat_answers_{split}.jsonl

The rows: the mix's chat SQL rows (data/mix) that follow on from an earlier question (history_role "dependent":
answered questions back, measure changes, corrections, written follow-ups) or keep only its period (CH1), whose SQL
filters on an item, shop or category the current question does not say (so only an earlier question gives it); no made-up
shop names (their shops are not in the seeded data) and no rent rows (seeded only by part 3). CH1 rows (all spending
after a filtered turn) are taken too: their period comes from the earlier question. About 150, spread over
the kinds, 15% from the validation mix. Prepare runs the SQL exactly as answers_build does and builds the app's answer
prompt with the chat's earlier questions, oldest first. Checks: the stored answers' (answers_build.problems) plus:
the answer names what the earlier question gives (the item, shop or category, in any of its spellings).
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
from app.domain.assistant.prompt import UserNames, build_answer_prompt

from research.dataset import answers_build, build
from research.dataset import templates as t
from research.dataset.batch4 import load_batch4_catalogue
from research.dataset.rerender import read_prompt
from research.dataset.users import gender_of, remove_user, seed_user
from research.dataset.words import WordsError, users

RAW_DIR = build.RAW_DIR / "batch5" / "chat_answers"
PLAN_FILE = RAW_DIR / "plan.json"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
WRITE_DIR = RAW_DIR / "write"
REVIEWED = RAW_DIR / "reviewed.json"
REVIEW_FILE = build.RAW_DIR / "batch5" / "chat_answers_review.md"
DATA_DIR = build.DATA_DIR / "batch5"
MIX_DIR = build.DATA_DIR / "mix"
SEED = "fyp-dataset/batch5-chat-answers"
WANT = {"train": 130, "validation": 20}
PER_FILE = 30
_FILTER = re.compile(r"\b(item_name|vendor|category) = '((?:[^']|'')*)'")


def _words(column: str, name: str, catalogue) -> tuple[str, ...]:
    if column == "item_name":
        item = next((i for i in catalogue.items if i.name == name), None)
        return t.item_words(item) if item else (name,)
    if column == "vendor":
        shop = next((s for s in catalogue.shops if s.name == name), None)
        return t.shop_words(shop) if shop else (name,)
    return t.category_words(catalogue, name)


def _said(words, text: str) -> bool:
    return any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text, re.IGNORECASE) for w in words)


def candidates(mix_dir: Path = MIX_DIR) -> list[dict]:
    catalogue = load_batch4_catalogue()
    known = {n for n, _, _ in users()}
    found = []
    for split in ("train", "validation"):
        for line in (mix_dir / f"{split}.jsonl").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            labels = row["labels"]
            if labels["kind"] != "sql" or labels.get("shop_swap") or labels["user"] not in known:
                continue
            if labels.get("history_role") != "dependent" and labels["template"] != "CH1":
                continue
            parts = read_prompt(row["messages"][0]["content"])
            sql = row["messages"][1]["content"]
            if not parts.history or "Rent" in sql:
                continue
            earlier = " ".join(e.question for e in parts.history)
            named = [(c, n.replace("''", "'")) for c, n in _FILTER.findall(sql)]
            given = [(c, n) for c, n in named if not _said(_words(c, n, catalogue), parts.question)]
            if not given and labels["template"] != "CH1":  # CH1: all spending, its period from the earlier turn
                continue
            if not earlier.strip():
                continue
            found.append({"split": split, "user": labels["user"], "template": labels["template"],
                          "language": labels["language"], "spec": labels.get("spec"), "question": parts.question,
                          "earlier": [e.question for e in parts.history], "sql": sql, "today": parts.today.isoformat(),
                          "names": asdict(parts.names), "given": [list(g) for g in given]})  # fmt: skip
    return found


def plan() -> list[dict]:
    """About WANT rows per split, spread over the kinds (templates) in turn, one per (user, question)."""
    rng = random.Random(SEED)
    pool = candidates()
    jobs = []
    for split, want in WANT.items():
        by_kind: dict[str, list[dict]] = {}
        for c in sorted((c for c in pool if c["split"] == split), key=lambda c: (c["template"], c["user"], c["question"])):
            by_kind.setdefault(c["template"], []).append(c)
        for rows in by_kind.values():
            rng.shuffle(rows)
        seen, picked = set(), []
        while len(picked) < want and any(by_kind.values()):
            for kind in sorted(by_kind):
                if by_kind[kind] and len(picked) < want:
                    c = by_kind[kind].pop()
                    if (c["user"], c["question"]) not in seen:
                        seen.add((c["user"], c["question"]))
                        picked.append(c)
        jobs += [{"answer_id": f"ca-{split[0]}-{len(jobs) + i}", **c} for i, c in enumerate(picked)]
    return jobs


def frozen_plan(plan_file: Path = PLAN_FILE) -> list[dict]:
    """The plan as --plan saved it: the mix's chats change whenever the mix is rebuilt (another part's lines shift
    its shuffle), so the chosen rows are frozen once and prepare / replay read them, never a new draw."""
    return json.loads(plan_file.read_text(encoding="utf-8"))


def answer_prompt(job: dict, columns, rows, totals: dict, receipt_count, truncated: bool, today: date) -> str:
    """The app's answer prompt for the row, with the chat's earlier questions (oldest first)."""
    return build_answer_prompt(job["question"], columns, rows, {n: v for n, v in totals.items() if n.endswith("_usd")},
                               receipt_count, truncated, today, gender=gender_of(job["user"]),
                               earlier_questions=job["earlier"])  # fmt: skip


def prepare(jobs_file: Path = JOBS_FILE) -> list[dict]:
    jobs = frozen_plan()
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
                    result = services.assistant.run_query(user_id, rules.prepare(guard.check(job["sql"]), names, today))
                    if app_answers.is_empty_result(result.rows) or result.truncated:
                        continue
                    receipt_ids = services.assistant._sources(user_id, result.sql)
                    totals = app_answers.column_totals(result.columns, result.rows)
                    allowed = [*app_answers.result_numbers(result.rows), *totals.values(), *app_answers.date_numbers(today),
                               Decimal(len(result.rows)), *([Decimal(len(receipt_ids))] if receipt_ids is not None else []),
                               *(n for q in [job["question"], *job["earlier"]] for n in app_answers.numbers_in(q)),
                               *app_answers.numbers_in(result.sql)]  # fmt: skip
                    prompt = answer_prompt(job, result.columns, result.rows, totals,
                                           None if receipt_ids is None else len(receipt_ids), result.truncated, today)
                    kept.append({**job, "kind": job["template"], "gender": str(gender_of(number)),
                                 "columns": list(result.columns),
                                 "rows": [[answers_build._cell(v) for v in r] for r in result.rows],
                                 "allowed": sorted({str(n) for n in allowed}), "prompt": prompt})  # fmt: skip
            finally:
                remove_user(services, user_id)
    order = {j["answer_id"]: i for i, j in enumerate(jobs)}
    kept.sort(key=lambda j: order[j["answer_id"]])
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in kept), encoding="utf-8")
    return kept


def answer_problems(job: dict, text: str) -> list[str]:
    found = answers_build.problems(job, text)
    catalogue = load_batch4_catalogue()
    for column, name in job["given"]:
        if not _said(_words(column, name, catalogue), text):
            found.append(f"the answer names what the earlier question gives: {name}")
    return found


def write_jobs(jobs: list[dict], out_dir: Path = WRITE_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    keep = ("answer_id", "language", "gender", "earlier", "question", "given", "columns", "rows", "allowed", "prompt")
    paths = []
    for start in range(0, len(jobs), PER_FILE):
        path = out_dir / f"answer-jobs-{start // PER_FILE + 1}.json"
        path.write_text(json.dumps([{k: j[k] for k in keep} for j in jobs[start:start + PER_FILE]], ensure_ascii=False,
                                   indent=1), encoding="utf-8")  # fmt: skip
        paths.append(path)
    return paths


def _written(write_dir: Path = WRITE_DIR) -> dict[str, dict]:
    found = {}
    for path in sorted(write_dir.glob("answers-*.json")):
        for answer_id, value in json.loads(path.read_text(encoding="utf-8")).items():
            found[answer_id] = value if isinstance(value, dict) else {"answer": value, "confident": True}
    return found


def review(written: dict[str, dict], jobs: list[dict]) -> str:
    flagged, rest = [], []
    for job in jobs:
        value = written.get(job["answer_id"])
        if value is None:
            flagged.append(f"- `{job['answer_id']}` ⚠ no answer written — {job['question']}")
            continue
        why = answer_problems(job, value["answer"]) + ([] if value.get("confident", True) else
                                                       [value.get("why") or "writer unsure"])  # fmt: skip
        line = (f"- `{job['answer_id']}` ({job['language']}, {job['gender']}) earlier: {' / '.join(job['earlier'])} — "
                f"Q: {job['question']} — A: {value['answer']}")
        (flagged if why else rest).append(line + (f"  ⚠ {'; '.join(why)}" if why else ""))
    return "\n".join(["# Chat answers: to review (name only the wrong lines)", "", f"## Flagged ({len(flagged)})", "",
                      *flagged, "", f"## The rest ({len(rest)})", "", *rest, ""])  # fmt: skip


def replay(reviewed_file: Path = REVIEWED, jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR) -> dict:
    jobs = [json.loads(line) for line in jobs_file.read_text(encoding="utf-8").splitlines()]
    planned = {j["answer_id"]: j for j in frozen_plan()}
    if any({k: j[k] for k in planned[j["answer_id"]]} != planned[j["answer_id"]] for j in jobs):
        raise WordsError("the saved jobs are not the plan: prepare again")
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
            "labels": {"template": "ANSWER", "kind": "answer", "result": "chat", "language": job["language"],
                       "user": job["user"], "split": job["split"], "spec": job["spec"], "source_template":
                       job["template"], "gender": job["gender"], "job_id": job["answer_id"], "part": "chat_answers",
                       "earlier": len(job["earlier"])}})  # fmt: skip
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"chat_answers_{split}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {split: len(rows) for split, rows in out.items()} | {"left out": dict(left)}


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
        print(len(candidates()), "candidates;", len(jobs), "jobs", dict(Counter((j["split"], j["template"]) for j in jobs)))
    elif args.prepare:
        jobs = prepare()
        print(len(jobs), "jobs;", [p.name for p in write_jobs(jobs)])
    elif args.review:
        jobs = [json.loads(line) for line in JOBS_FILE.read_text(encoding="utf-8").splitlines()]
        REVIEW_FILE.write_text(review(_written(), jobs), encoding="utf-8")
        print("written", REVIEW_FILE)
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
