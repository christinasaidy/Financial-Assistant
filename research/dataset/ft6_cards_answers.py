"""Fine-tune 6: the ANSWER step's examples for the kinds the last cards added (2026-11-29).

Her question: "for all these new examples, are we telling the model how to reply, or will it only output gibberish?"
The cards teach the SQL step only. The answer step had 1,917 examples and none for an amount limit, the second or
third of a ranking, things bought once, a total in one currency, the last N receipts, the rate, a day N days ago, a
date in digits, a season. These are their answers, written by hand in her approved answer style and reviewed by her.

    python -m research.dataset.ft6_cards_answers --prepare  # each picked card's gold through the app -> jobs.jsonl
    python -m research.dataset.ft6_cards_answers --check    # the written answers (answers.json) through the checks
    python -m research.dataset.ft6_cards_answers --review   # -> reports/ft6_cards_answers_review.md
    python -m research.dataset.ft6_cards_answers --replay   # her reviewed answers -> data/ft6/cards_answers_{split}.jsonl

Everything but the picks is ft6_answers': the app's own run of the gold on the seeded user, the app's answer prompt,
its number check and answer checks, the stored answers' checks (gender words, rejected spellings), her rule that a
list of 6-29 rows names every row. A job is "list" with 6-29 rows, "long" with 30 or more, else "new".
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_answers as fa
from research.dataset import ft6_words as w

RAW_DIR = build.RAW_DIR / "ft6" / "cards_answers"
JOBS_FILE, ANSWERS_FILE, REVIEWED = RAW_DIR / "jobs.jsonl", RAW_DIR / "answers.json", RAW_DIR / "reviewed.json"
DATA_DIR = build.DATA_DIR / "ft6"
REVIEW_FILE = Path(__file__).resolve().parents[2] / "reports" / "ft6_cards_answers_review.md"
# the cards whose answers are written (their ids in raw/ft6/cards/drafts.txt)
PICKS = ("vt1 vt3 vt6 vt7 j53 j30 j31 vs1 vs2 vs5 vs9 vs10 vk2b vo1 vo2 vc5 vc6 vc7 vc1 j25 j26 j27 jd1 jd3 jd6 jx1 "
         "vy1 vn2 vn5 j21 j35 j40 j44 j1 j4 ja1 ja5 a2 vz5 j22 "
         # the three kinds given a query on 2026-11-29: the average a week, the category that rose, a total without one
         "qa3 qa1 qa4 qr2 qr5 qr1 qr4 qx3 qx1 qx4 hc6 hc7 hc3 "
         # the "zero" kinds (2026-11-29): the days with no receipt, the categories not spent on, a receipt's discount
         "yd1 yc3 ys5").split()


class CardsAnswersError(ValueError):
    """A pick, a job or an answer that cannot be kept."""


def card_lines(data_dir: Path = DATA_DIR) -> dict[str, dict]:
    found = {}
    for split in ("train", "validation"):
        path = data_dir / f"cards_{split}.jsonl"
        for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else ():
            row = json.loads(line)
            found[row["labels"]["spec"].rsplit("-", 1)[-1]] = row
    return found


def plan(picks=PICKS) -> list[dict]:
    from research.dataset.rerender import read_prompt  # noqa: PLC0415
    from research.dataset.users import gender_of  # noqa: PLC0415

    lines, jobs = card_lines(), []
    for ident in picks:
        line = lines.get(ident)
        if line is None:
            raise CardsAnswersError(f"{ident}: not a card line (replay the cards first)")
        labels = line["labels"]
        if labels["kind"] not in ("sql", "follow_up") or not line["messages"][-1]["content"].startswith(("SELECT", "WITH")):
            raise CardsAnswersError(f"{ident}: its gold is not a query")
        parts = read_prompt(line["messages"][0]["content"])
        jobs.append({"job_id": f"ca-{ident}", "kind": "new", "source": ident, "spec": labels["spec"], "file": "cards",
                     "template": labels["template"], "user": labels["user"], "source_user": labels["user"],
                     "split": labels["split"], "language": labels["language"], "gender": str(gender_of(labels["user"])),
                     "question": parts.question, "earlier": [e.question for e in parts.history],
                     "sql": line["messages"][-1]["content"]})  # fmt: skip
    return jobs


def _kind(job: dict) -> str:
    rows = len(job["rows"])
    return "list" if fa.LIST_ROWS[0] <= rows <= fa.LIST_ROWS[1] else "long" if rows >= 30 or job["truncated"] else "new"


def read_jobs() -> list[dict]:
    return [job | {"kind": _kind(job)} for job in fa.read_jobs(JOBS_FILE)]


def prepare() -> dict:
    return fa.prepare(plan(), JOBS_FILE)


def read_written() -> dict[str, str]:
    return json.loads(ANSWERS_FILE.read_text(encoding="utf-8")) if ANSWERS_FILE.exists() else {}


def check(jobs=None, written=None) -> dict[str, list[str]]:
    jobs = read_jobs() if jobs is None else jobs
    written = read_written() if written is None else written
    by_id = {job["job_id"]: job for job in jobs}
    bad = {k: ["no such job"] for k in written if k not in by_id}
    for job_id, text in written.items():
        if job_id in by_id and (found := fa.answer_problems(by_id[job_id], text)):
            bad[job_id] = found
    return bad


def review() -> str:
    jobs, written = read_jobs(), read_written()
    bad = check(jobs, written)
    out = ["# Fine-tune 6: answers for the new kinds of question", "",
           f"{len(written)} answers, each the sentence the user reads after the app has run the query. Every one is a "
           "**draft for your review**: name only the wrong ones.", "",
           "Each passes the app's own checks (every number is in the result, the right gender form, no word you ruled "
           "out). The result rows are shown so you can see what the answer had to say.", ""]
    for job in jobs:
        text = written.get(job["job_id"])
        if text is None:
            continue
        rows = "; ".join(" | ".join(str(v) for v in row) for row in job["rows"][:6])
        more = f" ... ({len(job['rows'])} rows)" if len(job["rows"]) > 6 else ""
        out += [f"### {job['source']} ({job['gender']})", "",
                *(f"- earlier: {q}" for q in job["earlier"]),
                f"- **Question:** {job['question']}", f"- Result ({', '.join(job['columns'])}): {rows}{more}",
                f"- **Answer:** {text}", *(f"- ⚠ {problem}" for problem in bad.get(job["job_id"], ())), ""]
    return "\n".join(out) + "\n"


def replay() -> dict:
    jobs = {job["job_id"]: job for job in read_jobs()}
    planned = {job["job_id"]: job for job in plan()}
    reviewed = json.loads(REVIEWED.read_text(encoding="utf-8"))
    out, left = {"train": [], "validation": []}, Counter()
    for job_id, text in reviewed.items():
        if text is None:
            left["dropped"] += 1
            continue
        job = jobs.get(job_id)
        if job is None or job_id not in planned or any(job[k] != planned[job_id][k] for k in planned[job_id] if k != "kind"):
            raise CardsAnswersError(f"{job_id}: the saved job is not the card as it is now: prepare again")
        if found := fa.answer_problems(job, text):
            raise CardsAnswersError(f"{job_id}: {text!r}: {'; '.join(found)}")
        out[job["split"]].append({
            "messages": [{"role": "user", "content": job["prompt"]}, {"role": "assistant", "content": text}],
            "labels": {"template": "ANSWER", "kind": "answer", "result": f"ft6 cards {job['kind']}",
                       "language": job["language"], "user": job["user"], "split": job["split"],
                       "spec": f"ft6-cards-answer-{job_id}", "source_spec": job["spec"], "source_template": job["template"],
                       "gender": job["gender"], "job_id": job_id, "part": "ft6_cards_answers", "rows": len(job["rows"])}})  # fmt: skip
    left["not reviewed"] = len(set(jobs) - set(reviewed))
    for split, rows in out.items():
        (DATA_DIR / f"cards_answers_{split}.jsonl").write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    return {split: len(rows) for split, rows in out.items()} | {"left out": dict(left)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--check", "--review", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.prepare:
        print(json.dumps(prepare(), indent=1, ensure_ascii=False))
    elif args.check:
        print(json.dumps({"jobs": len(read_jobs()), "written": len(read_written()), "failing": check()}, indent=1,
                         ensure_ascii=False))  # fmt: skip
    elif args.review:
        REVIEW_FILE.write_text(review(), encoding="utf-8")
        print("written", REVIEW_FILE)
    else:
        print(json.dumps(replay(), indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
