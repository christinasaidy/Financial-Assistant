"""Batch 5 pre-flight set 17: thanks and "that's what I wanted" after a real answer (approved 2026-11-24).

    python -m research.dataset.acks --plan     # -> raw/batch5/acks/plan.json
    python -m research.dataset.acks --review   # -> raw/batch5/acks_review.md
    python -m research.dataset.acks --replay   # -> data/batch5/acks_{split}.jsonl

Every thanks and acknowledgement line of part 2 (smalltalk) is a first message; the mix's history gives only some of
them a chat. Here 40 come after a real answer: one of her approved stored questions with its own gold, then one of her
approved thanks lines (part 2's, word for word), with part 2's reply for its kind (smalltalk.reply_for, table F).
No new wording. "ma fhemet" is left out (the "simpler" question is open). The talk set's reactions ("ok mnih",
"hahaha ok") are not used, so the two sets do not double up.
"""

import argparse
import json
import random
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from app.domain.assistant.prompt import Exchange, build_prompt

from research.dataset import batch5, build, chat_gaps, smalltalk, test_copies
from research.dataset.rerender import read_prompt
from research.dataset.users import gender_of

RAW_DIR = build.RAW_DIR / "batch5" / "acks"
PLAN_FILE = RAW_DIR / "plan.json"
REVIEW_FILE = build.RAW_DIR / "batch5" / "acks_review.md"
DATA_DIR = build.DATA_DIR / "batch5"
SEED = "fyp-dataset/batch5-acks"
# Her approved lines (part 2, data/batch5/smalltalk_*.jsonl, approved 2026-11-20): (kind, language, line).
APPROVED = (
    ("acknowledgement", "arabizi", "eh hek tamam"), ("thanks", "arabizi", "eh hek tamam, merci"),
    ("thanks", "arabizi", "eh hek tamem, shukran"), ("thanks", "arabizi", "eh hek tamem, teslam"),
    ("thanks", "arabizi", "eh tamam, hayda li badde ye."), ("thanks", "arabizi", "hayda li badde ye, merci"),
    ("thanks", "arabizi", "khalas shukran"), ("thanks", "arabizi", "khalas, teslam 3al ma3lomet"),
    ("thanks", "arabizi", "merci ktir 3al mse3ade"), ("thanks", "arabizi", "merci ktir 3al mse3adtak"),
    ("thanks", "arabizi", "merci, hayda li ken badi yeh"), ("thanks", "arabizi", "shokran, halla2 tamam."),
    ("thanks", "arabizi", "teslam, hayda li ken badde ye"), ("thanks", "arabizi", "teslam, hek ken badde ye."),
    ("thanks", "mixed", "3al 2ad, exactly what I wanted"), ("thanks", "mixed", "deal, perfect thank you"),
    ("thanks", "mixed", "eh hek perfect, thank you!"), ("thanks", "mixed", "eh hek tamam, thank you"),
    ("thanks", "mixed", "eh perfect, thank you!"), ("thanks", "mixed", "khay, that is what I wanted"),
    ("thanks", "mixed", "merci, this is exactly what I wanted"), ("thanks", "mixed", "perfect teslam"),
    ("thanks", "mixed", "tamem, that is exactly what I wanted"), ("thanks", "mixed", "thanks ktir"),
    ("thanks", "english", "Okay, perfect. Thank you for that."), ("thanks", "english", "Thanks, that's exactly what I needed."),
    ("thanks", "english", "ok, that is what I wanted"), ("thanks", "english", "ok, thanks for the help"),
    ("thanks", "english", "perfect, thank you so much"), ("thanks", "english", "thanks, that's it"),
    ("thanks", "english", "Thanks a lot!"), ("thanks", "english", "ok, perfect. thanks!"),
)  # fmt: skip
# How many of each language, per split: 22 Arabizi, 8 mixed, 10 English in all.
COUNTS = {"train": {"arabizi": 20, "mixed": 7, "english": 9}, "validation": {"arabizi": 2, "mixed": 1, "english": 1}}
TALK_REACTIONS = ("ok mnih", "hahaha ok", "ok mesh ktir", "ok mish ktir, tamem")  # the talk set's: never here


class AcksError(ValueError):
    """A plan that breaks the set's rules."""


def _user_prompts() -> dict[int, object]:
    """Each batch-3/4 user's prompt parts (names, today), from one of its stored examples."""
    found = {}
    for batch in ("batch3", "batch4"):
        for split in ("train", "validation"):
            for line in (build.DATA_DIR / batch / f"{split}.jsonl").read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                found.setdefault(row["labels"]["user"], read_prompt(row["messages"][0]["content"]))
    return found


def plan(stored=None) -> list[dict]:
    """The chats: per split and language, users in turn; her approved lines in turn (each at most twice); a stored
    question with its gold first."""
    stored = stored or batch5.load_stored()
    jobs, uses = [], Counter()
    for split, users in (("train", batch5.TRAIN), ("validation", batch5.VALIDATION)):
        rng = random.Random(f"{SEED}/{split}")
        turn, used = 0, set()
        for language, count in COUNTS[split].items():
            lines = [a for a in APPROVED if a[1] == language]
            for index in range(count):
                number = users[turn % len(users)]
                turn += 1
                mine = sorted((s for s in stored[number] if s.kind == "sql" and s.spec not in used), key=lambda s: s.spec)
                first = rng.choice(mine)
                used.add(first.spec)
                kind, _, line = min(lines, key=lambda a: (uses[a], lines.index(a)))
                uses[(kind, language, line)] += 1
                job_id = f"b5-ack-{split[0]}-{len(jobs)}"
                jobs.append({"job_id": job_id, "user": number, "gender": gender_of(number).value, "split": split,
                             "language": language, "kind": kind, "line": line,
                             "first": chat_gaps._first_from_stored(first),
                             "reply": smalltalk.reply_for(kind, language, line, f"{job_id}|{line}")})  # fmt: skip
    return jobs


def check(jobs: list[dict]) -> None:
    approved = set(APPROVED)
    for job in jobs:
        if (job["kind"], job["language"], job["line"]) not in approved:
            raise AcksError(f"{job['job_id']}: {job['line']!r} is not one of her approved lines")
        if job["line"].lower() in TALK_REACTIONS or "fhemet" in job["line"].lower():
            raise AcksError(f"{job['job_id']}: {job['line']!r} belongs to another set")
        if job["first"]["who"] != "stored" or not job["first"]["reply"].startswith(("SELECT", "WITH")):
            raise AcksError(f"{job['job_id']}: the earlier turn is not a real answer")
        if not job["reply"].startswith("REPLY: ") or job["reply"] != smalltalk.reply_for(
                job["kind"], job["language"], job["line"], f"{job['job_id']}|{job['line']}"):  # fmt: skip
            raise AcksError(f"{job['job_id']}: not part 2's reply for its kind")


def examples(jobs: list[dict], prompts: dict | None = None) -> list[dict]:
    check(jobs)
    prompts = prompts or _user_prompts()
    out = []
    for job in jobs:
        parts = prompts[job["user"]]
        first_q = chat_gaps._stored_question(job["first"], 0, job["language"])[1]
        prompt = build_prompt(job["line"], parts.names, parts.today, (Exchange(first_q, job["first"]["reply"]),),
                              gender=gender_of(job["user"]))  # fmt: skip
        labels = {"template": smalltalk.NEW_TEMPLATES["thanks"], "kind": "reply", "language": job["language"],
                  "user": job["user"], "split": job["split"], "spec": job["job_id"], "result_rows": None, "history": 1,
                  "history_role": "dependent", "first_spec": job["first"]["spec"], "part": "acks",
                  "smalltalk": job["kind"]}  # fmt: skip
        out.append({"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": job["reply"]}],
                    "labels": labels})
    return out


def review(jobs: list[dict]) -> str:
    out = ["# Thanks after a real answer (all your approved lines and replies; for your information)", "",
           "Each is a chat: your approved question first, then one of your approved thanks lines, with part 2's reply.", ""]
    for job in jobs:
        q = chat_gaps._stored_question(job["first"], 0, job["language"])[1]
        out.append(f"- `{job['job_id']}` ({job['language']}, {job['gender']}) _{q}_ (yours)  →  **{job['line']}** (yours)"
                   f"  →  {job['reply'].removeprefix('REPLY: ')}")
    return "\n".join(out) + "\n"


def replay(out_dir: Path = DATA_DIR, held_out: tuple[str, ...] | None = None) -> dict:
    jobs = json.loads(PLAN_FILE.read_text(encoding="utf-8"))
    if jobs != plan():
        raise AcksError("the saved plan is not the plan: plan again")
    held_out = test_copies.test_texts() if held_out is None else held_out  # the agreed copy rule (2026-11-24)
    out, near = {"train": [], "validation": []}, 0
    for example in examples(jobs):
        if test_copies.copies(read_prompt(example["messages"][0]["content"]).question, held_out):
            near += 1
            continue
        out[example["labels"]["split"]].append(example)
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, found in out.items():
        (out_dir / f"acks_{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in found),
                                                     encoding="utf-8")  # fmt: skip
    return {split: dict(Counter(r["labels"]["language"] for r in found)) for split, found in out.items()} | {
        "copies of test questions, dropped": near}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--plan", "--review", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.plan:
        jobs = plan()
        check(jobs)
        PLAN_FILE.parent.mkdir(parents=True, exist_ok=True)
        PLAN_FILE.write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
        print(len(jobs), "jobs:", dict(Counter((j["split"], j["language"]) for j in jobs)))
    elif args.review:
        REVIEW_FILE.write_text(review(json.loads(PLAN_FILE.read_text(encoding="utf-8"))), encoding="utf-8")
        print("written", REVIEW_FILE)
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
