"""Fine-tune 7, the answer step: the sentence the model writes from the result of ft7's new kinds (her request of
2026-12-02: "make sure ... qwen can present these answers and not speak gibberish").

    python -m research.dataset.ft7_answers --prepare   # seed each user, run each gold as the app would -> jobs.jsonl
    python -m research.dataset.ft7_answers --check     # the written answers (answers.json) through every check
    python -m research.dataset.ft7_answers --review    # -> reports/ft7_answers_review.md (flagged answers first)
    python -m research.dataset.ft7_answers --replay    # her reviewed answers -> data/ft7/answers_{train,validation}.jsonl

Built on ft6_answers: its app-exact prepare (the app's own answer prompt: USD totals, receipt count, the chat's earlier
questions, the speaker's gender), every one of its checks (the app's number check and check_answer, gender words,
rejected spellings, a list names every row, the period said, copies of test answers) and its review layout. Only the
sources differ: lines she approved in data/ft7 (words, chats), picked with a fixed seed, spread over the kinds:
- brand: a list of an item's lines with the brand ("chips master"), every line accounted for (her chips chat: two
  lines of 90,000 LBP answered as one purchase);
- why: "why so much on X": the biggest lines, every one named with its amount, biggest first; no advice;
- usual: usual quantity, usual price (average and range), a shop's visits per month;
- list: places by visits, and other lists of 6-29 rows (every row named);
- total: a total wrapped in a complaint or for last week (the period said; no comment on the mood);
- price: the latest price at a shop, a subscription's latest payment;
- followup: the final turn of a ft7 chat (every shop for "where", "and last month?", everything together).
An all-empty result never reaches the model (the app answers it with its fixed message), so no answer is written for one.
"""

import argparse
import json
import random
from collections import Counter
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_answers as a

RAW_DIR = build.RAW_DIR / "ft7" / "answers"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
ANSWERS_FILE = RAW_DIR / "answers.json"  # English (mine)
ARABIZI_ANSWERS = RAW_DIR / "answers_arabizi.json"  # Arabizi and mixed (the writer's), for her review
REVIEWED = RAW_DIR / "reviewed.json"
DATA_DIR = build.DATA_DIR / "ft7"
REVIEW_FILE = a.REVIEW_FILE.parent / "ft7_answers_review.md"
SOURCES = ("words", "chats")
# kind -> (the source lines' builder words, how many jobs)
WANT = {"brand": 18, "why": 18, "usual": 16, "list": 8, "total": 14, "price": 4, "followup": 24}  # jobs per kind
SEED = 20261204
PICKS_FILE = RAW_DIR / "picks.json"  # job_id -> source spec, frozen once her review started (new lines never reshuffle)


def ft7_lines(data_dir: Path = DATA_DIR) -> dict[str, dict]:
    found = {}
    for name in SOURCES:
        for split in ("train", "validation"):
            path = data_dir / f"{name}_{split}.jsonl"
            for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else ():
                row = json.loads(line)
                found[row["labels"]["spec"]] = row | {"file": name}
    return found


KIND_OF_WORD = {"listbrand": "brand", "boughtatbrand": "brand", "whyspent": "why", "bycat": "why",
                "usualqty": "usual", "usualprice": "usual", "shopoften": "usual", "places": "list", "visits": "list",
                "complaint": "total", "total": "total", "cat": "total", "lastweek": "total", "itemshop": "total",
                "shop": "total", "latestat": "price", "lastreceipt": "price"}  # fmt: skip


def _kind_of(row: dict) -> str | None:
    """The answer kind of a source line: a chat's final query is a follow-up; a single line by its draft's kind."""
    if row["file"] == "chats":
        return "followup" if row["labels"]["kind"] == "sql" else None
    return KIND_OF_WORD.get(row["labels"].get("word"))


def plan(lines: dict[str, dict] | None = None) -> list[dict]:
    """Jobs from the approved ft7 lines: per kind, a seeded pick spread over users and languages."""
    from research.dataset.rerender import read_prompt
    from research.dataset.users import gender_of

    lines = ft7_lines() if lines is None else lines
    if PICKS_FILE.exists():
        return [_job(job_id, spec, lines) for job_id, spec in json.loads(PICKS_FILE.read_text(encoding="utf-8")).items()]
    rng = random.Random(SEED)
    jobs, index = [], 0
    for kind, count in WANT.items():
        pool = sorted(spec for spec, row in lines.items() if row["labels"]["kind"] == "sql" and _kind_of(row) == kind)
        rng.shuffle(pool)
        by_user = Counter()
        chosen = []
        for spec in pool:  # at most 2 per user per kind
            user = lines[spec]["labels"]["user"]
            if by_user[user] < 2:
                chosen.append(spec)
                by_user[user] += 1
            if len(chosen) == count:
                break
        for spec in chosen:
            index += 1
            jobs.append(_job(f"f7a-{kind}-{index:03d}", spec, lines))
    return jobs


def _job(job_id: str, spec: str, lines: dict[str, dict]) -> dict:
    from research.dataset.rerender import read_prompt  # noqa: PLC0415
    from research.dataset.users import gender_of  # noqa: PLC0415

    row = lines[spec]
    labels, parts = row["labels"], read_prompt(row["messages"][0]["content"])
    user, kind = labels["user"], job_id.split("-")[1]
    return {"job_id": job_id, "kind": "followup" if kind == "followup" else "ft7-" + kind, "source": spec, "spec": spec,
            "file": row["file"], "template": labels.get("template", ""), "user": user, "source_user": user,
            "split": labels["split"], "language": labels["language"], "gender": str(gender_of(user)),
            "question": parts.question, "earlier": [e.question for e in parts.history],
            "sql": row["messages"][-1]["content"]}  # fmt: skip


def written() -> dict[str, dict]:
    return {**a.read_written(ANSWERS_FILE), **(a.read_written(ARABIZI_ANSWERS) if ARABIZI_ANSWERS.exists() else {})}


def replay(reviewed_file: Path = REVIEWED, jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR) -> dict:
    jobs = {j["job_id"]: j for j in a.read_jobs(jobs_file)}
    reviewed = json.loads(reviewed_file.read_text(encoding="utf-8"))
    out, left = {"train": [], "validation": []}, Counter()
    for job_id, text in reviewed.items():
        if text is None:
            left["dropped"] += 1
            continue
        job = jobs[job_id]
        if found := a.answer_problems(job, text):
            raise a.AnswersError(f"{job_id}: {text!r}: {'; '.join(found)}")
        out[job["split"]].append({
            "messages": [{"role": "user", "content": job["prompt"]}, {"role": "assistant", "content": text}],
            "labels": {"template": "ANSWER", "kind": "answer", "result": f"ft7 {job['kind']}", "language": job["language"],
                       "user": job["user"], "split": job["split"], "spec": f"ft7-answer-{job_id}",
                       "source_spec": job["spec"], "gender": job["gender"], "job_id": job_id, "part": "ft7_answers",
                       "rows": len(job["rows"])}})  # fmt: skip
    left["not reviewed"] = len(set(jobs) - set(reviewed))
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"answers_{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                        encoding="utf-8")  # fmt: skip
    return {split: len(rows) for split, rows in out.items()} | {"left out": dict(left)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--check", "--review", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if args.prepare:
        print(json.dumps(a.prepare(plan(), JOBS_FILE), ensure_ascii=False, indent=1)[:2000])
    elif args.check:
        problems = a.check_all(a.read_jobs(JOBS_FILE), written())
        print(json.dumps(problems, ensure_ascii=False, indent=1))
    elif args.review:
        a.KINDS = tuple(dict.fromkeys((*a.KINDS, *(f"ft7-{kind}" for kind in WANT if kind != "followup"))))
        text = a.review(a.read_jobs(JOBS_FILE), written()).replace("# Fine-tune 6: answers", "# Fine-tune 7: answers", 1)
        REVIEW_FILE.write_text(text, encoding="utf-8")
        print("written", REVIEW_FILE)
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
