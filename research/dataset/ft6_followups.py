"""Fine-tune 6: follow-ups after a "not found" question (her review of 2026-11-30; the writer's followups_reviewed.json,
51 lines). Two-turn chats: the user asks about something not on their receipts, the app asks back (a stored CLARIFY),
and the user answers it.

  K1  "I don't know" -> a REPLY that it is fine and the receipt may be saved under another name;
  K2  "something similar?" -> a CLARIFY offering the saved item(s), or a REPLY that nothing is close;
  K3  the user insists -> a REPLY or a CLARIFY offering the closest saved item;
  K4  an insult or frustration -> a REPLY.
Every line's text is final, letter for letter ("Ma la2aytesh" in k3-04-1 is deliberate): nothing here writes or changes
a question or a sentence. A line the app or the mix would refuse is left out and listed (`--replay`), never altered.

    python -m research.dataset.ft6_followups --import SRC   # copy the final lines of SRC here
    python -m research.dataset.ft6_followups --prepare      # every line through the app (seeds and removes users)
    python -m research.dataset.ft6_followups --replay       # -> data/ft6/followups_{train,validation}.jsonl

Built like ft6_judgement.py: ft6_requests' drafts, app run (with the user's gender), examples; the earlier turn of each
chat is a draft of its own that is only prepared. k3-04-1..3 (user null: every user with mouthwash also bought Listerine)
stay out until a user has a mouthwash receipt of another brand; k4-08 takes the first training user whose gender is not
given and who has no baby formula.
"""

import argparse
import json
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_requests as r
from research.dataset import ft6_words as w
from research.dataset.genders import UnformedReply
from research.dataset.rerender import UnreadablePrompt, read_prompt, rerender

RAW_DIR = build.RAW_DIR / "ft6" / "followups"
LINES_FILE, JOBS_FILE, REVIEWED = RAW_DIR / "lines.json", RAW_DIR / "jobs.jsonl", RAW_DIR / "reviewed.json"
SPEC_PREFIX, CHAT_SPEC_PREFIX = "ft6-fu-", "ft6-ch-fu-"
PART = "fu"
KEEP = ("id", "base_id", "kind", "language", "gender", "user", "earlier_question", "earlier_reply", "user_reply",
        "target", "saved_items_assumed", "absent_items_assumed", "copy", "main_form")  # fmt: skip
LANGUAGE = {"Arabizi": "ar", "English": "en"}
KINDS = {"K1": "the user does not know", "K2": "the user asks for something similar", "K3": "the user insists",
         "K4": "the user is annoyed"}  # fmt: skip
r.PARTS = tuple(dict.fromkeys(r.PARTS + (PART,)))
r.PART_TITLES[PART] = "Follow-ups after a not-found question"


def _chosen_user_for_k4_08() -> int:
    """The first training user whose gender is not given and who has no baby formula (a batch-5 item no user has)."""
    from research.dataset.users import GENDER_USERS, gender_of  # noqa: PLC0415

    for number in GENDER_USERS["train"]:
        if gender_of(number).value == "not given" and "baby formula" not in w.user_data(number).items:
            return number
    raise r.DraftError("no training user without a gender and without baby formula")


def import_lines(source: Path) -> int:
    lines = json.loads(Path(source).read_text(encoding="utf-8"))["lines"]
    kept = [{k: line[k] for k in KEEP if k in line} for line in lines]
    for line in kept:
        if line["id"] == "k4-08" and line["user"] is None:
            line["user"] = _chosen_user_for_k4_08()  # not held out (item_names.HELD_OUT_ITEMS), nobody has it
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    LINES_FILE.write_text(json.dumps(kept, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return len(kept)


def read_lines() -> list[dict]:
    return json.loads(LINES_FILE.read_text(encoding="utf-8"))


def _ident(text: str) -> str:
    return text.replace("-", "_")


def _gold(text: str) -> str:
    head, _, rest = text.partition(": ")
    if head not in ("REPLY", "CLARIFY"):
        raise r.DraftError(f"not a REPLY or CLARIFY: {text}")
    return f"{head.lower()};{rest}"


def drafts(lines: list[dict] | None = None) -> tuple[list[r.Draft], dict[str, str], list[dict]]:
    """The earlier turns and the lines as drafts, the reviewed ids with their questions, and the lines with no user."""
    lines = read_lines() if lines is None else lines
    found: list[r.Draft] = []
    reviewed: dict[str, str] = {}
    no_user = []
    for line in lines:
        if line["user"] is None:
            no_user.append(line)
            continue
        ident, earlier = _ident(line["id"]), _ident(line["id"]) + "e"
        language = LANGUAGE[line["language"]]
        found.append(r.Draft(earlier, PART, "an earlier turn", "-", line["user"], language, _gold(line["earlier_reply"]),
                             line["earlier_question"]))  # fmt: skip
        found.append(r.Draft(ident, PART, f"{KINDS[line['kind']]}, after {earlier}", "-", line["user"], language,
                             _gold(line["target"]), line["user_reply"]))  # fmt: skip
        reviewed[ident] = line["user_reply"]
    return found, reviewed, no_user


def prepare() -> list[dict]:
    found, reviewed, _ = drafts()
    jobs = r.prepare(found, JOBS_FILE, chains=True, gendered=True,
                     lenient={d.id: "her text wins" for d in found})  # her reviewed text, not the app's own wording
    REVIEWED.write_text(json.dumps(reviewed, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return jobs


_CLAIMS_REFUSAL = "The assistant cannot add, scan, change or delete receipts"


def _claims_only(job: dict) -> bool:
    """A job the app refused only because its reply "claimed an action" (the check was a bare word list when the job was
    prepared, 2026-11-30: "it wasn't scanned", "nothing is saved as X"): the check is run again on the same reply, with the
    user's gender and the chat as it was, and the line stands when it now passes. The run through the whole app is done
    again by --prepare when the database is at this branch's schema."""
    from app.domain.assistant.prompt import Exchange  # noqa: PLC0415
    from app.infrastructure.sql.query_rules import SqlGlotQueryRules  # noqa: PLC0415

    from research.dataset.users import gender_of  # noqa: PLC0415

    problems = job["outcome"]["problems"]
    if not problems or not all(p.startswith(_CLAIMS_REFUSAL) for p in problems):
        return False
    form, _, text = job["gold_reply"].partition(": ")
    history = [Exchange(question, reply) for question, reply, *_ in job.get("history", ())]
    try:
        SqlGlotQueryRules().check_reply(form.lower(), text, job["question"], history, gender_of(job["user"]))
    except Exception:  # noqa: BLE001 (any refusal keeps the line out)
        return False
    return True


def _texts(example: dict) -> tuple[str, list[tuple[str, str]], str]:
    parts = read_prompt(example["messages"][0]["content"])
    return parts.question, [(e.question, e.reply) for e in parts.history], example["messages"][1]["content"]


def replay(out_dir: Path | None = None) -> dict:
    """The lines the app accepted and the mix would take, to the character: a line the app refused, one the mix refuses
    (a masculine reply with no approved woman's or neutral form) or one that rerender would change is left out."""
    jobs = {j["id"]: j for j in r.read_jobs(JOBS_FILE)}
    reviewed = json.loads(REVIEWED.read_text(encoding="utf-8"))
    by_id = {_ident(line["id"]): line for line in read_lines()}
    copied = w.test_copies(list(reviewed.values()))
    out, left = {"train": [], "validation": []}, []
    for line in read_lines():
        if line["user"] is None:
            left.append((line["id"], line["user_reply"], "no user"))
        elif _ident(line["id"]) not in reviewed:
            left.append((line["id"], line["user_reply"], "not prepared"))  # a line added since the last --prepare
    for ident, question in reviewed.items():
        job, line = jobs.get(ident), by_id[ident]
        if job is None or jobs.get(ident + "e") is None:
            left.append((ident, question, "not prepared"))
            continue
        if not job["outcome"]["passed"] and _claims_only(job):
            job = {**job, "outcome": {**job["outcome"], "passed": True, "problems": [], "rechecked": "claims check, offline"}}
        if not job["outcome"]["passed"] or not jobs[ident + "e"]["outcome"]["passed"]:
            why = job["outcome"]["problems"] + jobs[ident + "e"]["outcome"]["problems"]
            left.append((ident, question, "the app refused it: " + "; ".join(why or ["not passed"])))
            continue
        if question in copied:
            left.append((ident, question, "a copy of a test question: " + "; ".join(copied[question])))
            continue
        try:
            (example,) = r.examples([job], {ident: question})
            labels = example["labels"]
            labels["part"] = "ft6_followups"
            labels["spec"] = (labels["spec"].replace(r.CHAT_SPEC_PREFIX, CHAT_SPEC_PREFIX, 1)
                              .replace(r.SPEC_PREFIX, SPEC_PREFIX, 1))  # fmt: skip
            built = rerender(example)
        except (r.DraftError, UnformedReply, UnreadablePrompt) as exc:
            left.append((ident, question, f"the mix would refuse it: {exc}"))
            continue
        want = (line["user_reply"], [(line["earlier_question"], line["earlier_reply"])], line["target"])
        if _texts(example) != want or _texts(built) != want:
            left.append((ident, question, f"rerender would change it: {_texts(built)}"))
            continue
        out[labels["split"]].append(example)
    out_dir = out_dir or w.DATA_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"followups_{split}.jsonl").write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    return {split: len(rows) for split, rows in out.items()} | {"left out": left}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--import", dest="source", type=Path)
    for flag in ("--prepare", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.source:
        print(import_lines(args.source), "lines ->", LINES_FILE)
    elif args.prepare:
        jobs = prepare()
        print(len(jobs), "drafts;", [j["id"] for j in jobs if not j["outcome"]["passed"]], "not passed")
    else:
        print(json.dumps(replay(), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
