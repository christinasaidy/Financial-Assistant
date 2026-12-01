"""Batch 5 pre-flight set 14: chat answers (the answer step, with the chat's earlier questions), prepare and replay.

    python -m research.dataset.chat_answers2_build --prepare   # run each gold as the app would -> prepared.jsonl
    python -m research.dataset.chat_answers2_build --replay    # the WRITER's answers -> data/batch5/chat_answers2_*

The WRITER's jobs (raw/batch5/chat_answers2/jobs.jsonl: unrelated 100, related 50, long 12, cut 4) are her approved
stored lines on batch 3-4 users. Prepare seeds each user, runs the gold through the app's query path (guard, rules,
the runner's 200-row cut), and adds what the answer step sees: the columns and rows, the USD column totals, the
receipt count the app finds, the truncated flag, the numbers the app's check allows, the app's answer prompt with the
earlier questions, and its length (characters, and tokens at 3.5 characters a token). Refused, with why (the WRITER
swaps them): a long result outside 30-150 rows, a cut result the app does not cut off, a prompt over 8,192 tokens;
an all-empty result is left out (the app answers it with its fixed message). The WRITER's file is not written to.

Replay checks every answer with the stored answers' checks (answers_build.problems) plus the WRITER's rules
(2026-11-24): unrelated never names an earlier shop or item the question does not; long has at most 3 sentences;
cut says it was cut off (200 in it, or "cut off" in English); and the answer is in the question's language (the
evaluation's own judge, ft5_scoring.language_of; the lead, 2026-11-24).
"""

import argparse
import json
import re
import tempfile
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path

from app.domain.assistant import answer as app_answers
from app.domain.assistant.prompt import build_answer_prompt

from research.dataset import answers_build, batch5, build
from research.dataset.users import gender_of, remove_user, seed_user

RAW_DIR = build.RAW_DIR / "batch5" / "chat_answers2"
WRITER_JOBS = RAW_DIR / "jobs.jsonl"  # the WRITER's
PREPARED = RAW_DIR / "prepared.jsonl"
ANSWERS = RAW_DIR / "answers.json"  # the WRITER's
DATA_DIR = build.DATA_DIR / "batch5"
LONG_ROWS = (30, 150)
MAX_TOKENS, CHARS_PER_TOKEN = 8192, 3.5


class ChatAnswersError(ValueError):
    pass


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def refusal(job: dict) -> str | None:
    """Why a prepared job cannot be used, or None."""
    n = len(job["rows"])
    if job["kind"] == "long" and not LONG_ROWS[0] <= n <= LONG_ROWS[1]:
        return f"long: {n} rows, not {LONG_ROWS[0]}-{LONG_ROWS[1]}"
    if job["kind"] == "cut" and not job["truncated"]:
        return f"cut: {n} rows, not cut off"
    if job["kind"] != "cut" and job["truncated"]:
        return "cut off, but not a cut job"
    if job["prompt_tokens"] > MAX_TOKENS:
        return f"prompt of {job['prompt_tokens']} tokens, over {MAX_TOKENS}"
    return None


def prepare(jobs_file: Path = WRITER_JOBS, out: Path = PREPARED) -> list[dict]:
    jobs = load(jobs_file)
    settings = build.load_settings()
    if not settings.readonly_database_url:
        raise ValueError("Prepare requires the configured read-only database role")
    guard, rules = build.SqlGlotGuard(), build.SqlGlotQueryRules()
    kept = []
    for number in sorted({j["user"] for j in jobs}):
        user = batch5.user_data(number).user
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, build.ExpectedAnswersModel([]), user.today, Path(storage))
            user_id = seed_user(services, user)
            try:
                names = services.assistant.prompt_names(user_id)
                for job in (j for j in jobs if j["user"] == number):
                    result = services.assistant.run_query(user_id, rules.prepare(guard.check(job["gold"]), names,
                                                                                 user.today))  # fmt: skip
                    if app_answers.is_empty_result(result.rows):
                        kept.append({**job, "empty": True})
                        continue
                    receipt_ids = services.assistant._sources(user_id, result.sql)
                    totals = app_answers.column_totals(result.columns, result.rows)
                    usd = {n: v for n, v in totals.items() if n.endswith("_usd")}
                    count = None if receipt_ids is None else len(receipt_ids)
                    allowed = [*app_answers.result_numbers(result.rows), *totals.values(),
                               *app_answers.date_numbers(user.today), Decimal(len(result.rows)),
                               *([Decimal(count)] if count is not None else []),
                               *(n for q in [job["question"], *job["earlier"]] for n in app_answers.numbers_in(q)),
                               *app_answers.numbers_in(result.sql)]  # fmt: skip
                    prompt = build_answer_prompt(job["question"], result.columns, result.rows, usd, count,
                                                 result.truncated, user.today, gender=gender_of(number),
                                                 earlier_questions=job["earlier"])  # fmt: skip
                    done = {**job, "today": user.today.isoformat(), "gender": str(gender_of(number)),
                            "columns": list(result.columns), "rows": [[answers_build._cell(v) for v in r] for r in result.rows],
                            "column_totals": {n: str(v) for n, v in usd.items()}, "receipt_count": count,
                            "truncated": result.truncated, "allowed": sorted({str(n) for n in allowed}),
                            "prompt": prompt, "prompt_chars": len(prompt),
                            "prompt_tokens": round(len(prompt) / CHARS_PER_TOKEN)}  # fmt: skip
                    done["refused"] = refusal(done)
                    kept.append(done)
            finally:
                remove_user(services, user_id)
    order = {j["job_id"]: i for i, j in enumerate(jobs)}
    kept.sort(key=lambda j: order[j["job_id"]])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in kept), encoding="utf-8")
    return kept


def _names_said(names, text: str) -> list[str]:
    return [n for n in names if re.search(rf"(?<!\w){re.escape(n)}(?!\w)", text, re.IGNORECASE)]


# The evaluation's own judge (ft5_scoring.language_of): what an answer's language may be, by the question's. An English
# question needs an English answer, an Arabizi one an Arabizi answer, a mixed one anything but English (the lead,
# 2026-11-24); "unclear" (too few marker words to tell) passes, as the evaluation scores it.
ANSWER_LANGUAGES = {"english": ("en", "unclear"), "arabizi": ("arabizi", "unclear"),
                    "mixed": ("arabizi", "mixed", "unclear")}  # fmt: skip


def language_problem(language: str, text: str) -> str | None:
    from research.evaluation.ft5_scoring import language_of  # noqa: PLC0415

    found = language_of(text)
    return None if found in ANSWER_LANGUAGES[language] else f"a {language} question with an answer in {found}"


def answer_problems(job: dict, text: str) -> list[str]:
    found = answers_build.problems({**job, "kind": f"chat {job['kind']}"}, text)
    if wrong := language_problem(job["language"], text):
        found.append(wrong)
    if job["kind"] == "unrelated":
        if leaked := [n for n in _names_said(job.get("earlier_names") or (), text) if not _names_said([n], job["question"])]:
            found.append(f"an unrelated answer names the earlier {leaked}")
    if job["kind"] == "long" and len(re.findall(r"[.!?](?:\s|$)", text.strip())) > 3:
        found.append("a long result's answer has more than 3 sentences")
    if job["kind"] == "cut" and "200" not in text and not re.search(r"\bcut off\b", text, re.IGNORECASE):
        found.append("a cut-off result's answer does not say it was cut off")
    return found


def replay(prepared_file: Path = PREPARED, answers_file: Path = ANSWERS, out_dir: Path = DATA_DIR) -> dict:
    prepared = load(prepared_file)
    writer = {j["job_id"]: j for j in load(WRITER_JOBS)}
    for job in prepared:
        if any(job[k] != writer[job["job_id"]][k] for k in ("user", "split", "question", "gold", "earlier", "kind")):
            raise ChatAnswersError(f"{job['job_id']}: prepared from another version of the job: prepare again")
    answers = json.loads(answers_file.read_text(encoding="utf-8"))
    out, left = {"train": [], "validation": []}, Counter()
    for job in prepared:
        if job.get("empty") or job.get("refused"):
            left["empty" if job.get("empty") else "refused"] += 1
            continue
        value = answers.get(job["job_id"])
        if value is None:
            left["no answer"] += 1
            continue
        text = value if isinstance(value, str) else value["answer"]
        if found := answer_problems(job, text):
            raise ChatAnswersError(f"{job['job_id']}: {text!r}: {'; '.join(found)}")
        out[job["split"]].append({
            "messages": [{"role": "user", "content": job["prompt"]}, {"role": "assistant", "content": text}],
            "labels": {"template": "ANSWER", "kind": "answer", "result": f"chat {job['kind']}", "language": job["language"],
                       "user": job["user"], "split": job["split"], "spec": job["spec"], "gender": job["gender"],
                       "job_id": job["job_id"], "part": "chat_answers2", "earlier": len(job["earlier"]),
                       "truncated": job["truncated"]}})  # fmt: skip
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"chat_answers2_{split}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {split: dict(Counter(r["labels"]["result"] for r in rows)) for split, rows in out.items()} | {"left out": dict(left)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.prepare:
        jobs = prepare()
        print(len(jobs), "jobs; empty:", [j["job_id"] for j in jobs if j.get("empty")])
        print("refused:", {j["job_id"]: j["refused"] for j in jobs if j.get("refused")})
        print("longest prompt:", max(j.get("prompt_tokens", 0) for j in jobs), "tokens")
    else:
        print(json.dumps(replay(), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
