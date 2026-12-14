"""The last repair batch, chunk C (2026-12-08): answer lines for the kinds the answer step had few or none of
(reports/dataset_records/COVERAGE.md: subscriptions 9 answers, budgets 28, one receipt 18; and the new kinds of
chunk B and step 3: paid in a currency, everything except, a shop's category, two months with E1's totals, the
amount and the date, pushback that lists the receipts, mara, what got more expensive).

Each line is the answer to one of the drafted chats (raw/ft11/drafts.txt), with the prompt the app itself sends: the
chat's query runs on its seeded user, and a recording model stands in for the answer step and keeps the prompt.
The answers are written for her review (raw/ft11/answers.json) in the gender each line is given; none is approved
until she has reviewed it. The split follows the chat's family (its users), as for the chats.

    python -m research.dataset.ft11_answers --inputs   # -> raw/ft11/answer_inputs.json
    python -m research.dataset.ft11_answers --build    # -> data/ft11/answers_{train,validation}.jsonl
"""

import argparse
import json
import tempfile
from collections import defaultdict
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_chats as c
from research.dataset import ft6_words as w
from research.dataset import ft11_chats  # noqa: F401  (its builders)
from research.dataset.ft10_budget_answers import GENDERS, Recorder

RAW = build.RAW_DIR / "ft11"
JOBS = RAW / "jobs.jsonl"
TALK_JOBS = RAW / "talk" / "jobs.jsonl"  # a talk chat whose last turn is a query (r-lt08)
INPUTS, WRITTEN = RAW / "answer_inputs.json", RAW / "answers.json"
OUT = build.DATA_DIR / "ft11"
ITEMS = (
    # subscriptions: due date, amount, due soon, monthly total, dearest, since when, follow-ups
    "x-du01", "x-du04", "x-du06", "x-du09", "x-du11", "x-sb01", "x-sb03", "x-sb06", "x-sb07", "x-sb08", "x-sb10",
    "x-sb12", "x-sb14",
    # budget follow-ups
    "x-bu01", "x-bu02", "x-bu04", "x-bu05", "x-bu07", "x-bu08", "x-bu11",
    # one receipt after different first questions
    "x-or01", "x-or02", "x-or03", "x-or05", "x-or07", "x-or08", "x-or10",
    # paid in a currency, and the amount in a currency
    "x-pi01", "x-pi04", "x-pi06", "x-pi07", "x-pi10", "x-pv01", "x-pv02",
    # everything except; a category at a shop
    "x-ex01", "x-ex03", "x-ex04", "x-ex07", "x-cs01", "x-cs04",
    # two months with each period's total and the difference (E1), then in dollars
    "x-tm01", "x-tm03", "x-tm04", "x-tm05", "x-tm09", "x-tm10",
    # the amount and the date in one question; pushback that lists the receipts; "X and Y are the same"
    "x-aw01", "x-aw04", "x-pb01", "x-pb02", "x-pb04", "x-sm01", "x-sm04",
    # mara, what got more expensive, negation
    "f10-mr-02", "f10-mr-09", "f10-mr-15", "x-pc01", "x-pc07", "x-ng02", "x-ng03",
    # "w er ...": acknowledge first, then the lines (her note of 2026-12-08: "dont just throw the payment lines at user")
    "f10-wr-01", "f10-wr-02", "f10-wr-03", "f10-wr-04", "f10-wr-05", "f10-wr-06", "f10-wr-07", "f10-wr-08",
    # both shops together after a chat about each: the answer names its period ("men awal ma sajalti fwatir")
    "r-lt08",
)
# Items with no answer step any more; they keep their place in ITEMS, since a query chat's answer takes its gender by its
# position (GENDERS[n % 3]) and her answers after them were written in that gender. f10-wr-02 / f10-wr-07: a bare
# "w er hal2ad" with nothing asked gets her offer, not the lines (her decision, 2026-12-09).
RETIRED = frozenset({"f10-wr-02", "f10-wr-07"})


class Replayer(Recorder):
    """The answer step returns the drafted answer, so the app's own checks (numbers, the day, a list) judge it: a
    second prompt means the draft was sent back."""

    def __init__(self) -> None:
        super().__init__()
        self.draft = ""

    def write_answer(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.draft


def _run(model: Recorder, drafts: dict | None = None, items: tuple = ITEMS, jobs_files: tuple = (JOBS,),
         talk_jobs: Path | None = TALK_JOBS, retired: frozenset = RETIRED, after_seed=None,
         what_else: bool = False, genders: dict | None = None) -> list[dict]:
    """Each item's last question through the app with its user's data; `drafts` given, each draft goes through the
    answer step and the result says whether the app took it as written. ft12_answers passes its own items and jobs;
    ft13_answers passes `after_seed`, called as ft6_chats.prepare calls it (its hand-entered subscriptions)."""
    from app.domain.assistant import follow_ups  # noqa: PLC0415
    from app.domain.assistant.prompt import Gender  # noqa: PLC0415
    from research.dataset.users import gender_of, remove_user, seed_user  # noqa: PLC0415

    talk = c.read_jobs(talk_jobs) if talk_jobs else []
    jobs = {j["id"]: j for path in jobs_files for j in c.read_jobs(path)} | {j["id"]: j for j in talk}
    talk_ids = {j["id"] for j in talk}
    missing = [ident for ident in items if ident not in jobs and ident not in retired]
    if missing:
        raise SystemExit(f"not in {', '.join(p.name for p in jobs_files)} (run --prepare first): {missing}")
    by_user = defaultdict(list)
    for n, ident in enumerate(items):
        if ident in retired:
            continue
        by_user[jobs[ident]["user"]].append((n, jobs[ident]))
    settings = build.load_settings()
    out = []
    for number, mine in sorted(by_user.items()):
        data = w.user_data(number)
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, model, data.today, Path(storage))
            user_id = seed_user(services, data.user)
            if after_seed is not None:
                after_seed(services, user_id, number)
            try:
                for n, job in mine:
                    earlier = [(t["question"], t.get("checked_reply") or t["gold_reply"], t.get("shown") or "")
                               for t in job["turns"][:-1]]  # fmt: skip
                    last = job["turns"][-1]
                    model.answer = last.get("checked_reply") or last["gold_reply"]
                    # a talk chat has its user's gender in its earlier replies already; a query chat has none, so its
                    # answer takes one by position
                    gender = gender_of(job["user"]) if job["id"] in talk_ids else GENDERS[n % 3]
                    gender = (genders or {}).get(job["id"], gender)  # one she set in her review
                    model.prompts.clear()
                    if drafts is not None:
                        model.draft = drafts.get(job["id"], "")
                    entry = {"id": job["id"], "split": "validation" if number in w.VALIDATION else "train",
                             "language": job["language"], "gender": gender, "question": last["question"],
                             "answer": ""}  # fmt: skip
                    # "w ghayro?" straight after a query is the app's own (assistant_service._what_else): it runs that
                    # query again with no LIMIT and the model writes the answer from the rows not shown yet. The model
                    # never sees the question at the SQL step, so the answer is recorded as the app asks for it.
                    handled = None
                    if what_else and follow_ups.is_what_else(last["question"]):
                        handled = services.assistant._what_else(user_id, last["question"], c.as_exchanges(earlier), [],
                                                                Gender(gender))  # fmt: skip
                    if handled is not None:
                        out.append(entry | {"prompt": model.prompts[0], "shown": handled[0], "what_else": True,
                                            "sent_back": len(model.prompts) > 1})  # fmt: skip
                        continue
                    outcome = services.assistant.run_question(user_id, last["question"], c.as_exchanges(earlier))
                    result = outcome.result
                    model.prompts.clear()
                    shown = services.assistant.write_answer(last["question"], result,
                                                            services.assistant._sources(user_id, result.sql),
                                                            Gender(gender), tuple(q for q, _, _ in earlier))  # fmt: skip
                    out.append(entry | {"prompt": model.prompts[0], "shown": shown, "sent_back": len(model.prompts) > 1})
            finally:
                remove_user(services, user_id)
    out.sort(key=lambda x: items.index(x["id"]))
    return out


def inputs(inputs_file: Path = INPUTS, **run) -> int:
    out = [{k: v for k, v in x.items() if k not in ("shown", "sent_back")} for x in _run(Recorder(), **run)]
    inputs_file.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(out)


def same_prompt(now: str, recorded: str | None) -> bool:
    """The same prompt, or the same one with its rows in another order: a query with no ORDER BY (an item's total per
    currency) gives its rows in whatever order the database reads them, and the data did not move."""
    if recorded is None or now == recorded:
        return now == recorded

    def parts(prompt: str) -> tuple[list[str], list[str]]:
        lines = prompt.split("\n")
        rows = sorted(line for line in lines if line.startswith("Row: "))
        return [line for line in lines if not line.startswith("Row: ")], rows

    return parts(now) == parts(recorded)


def check(inputs_file: Path = INPUTS, written: Path = WRITTEN, **run) -> dict:
    """Every drafted answer through the app's answer step: its prompt must be the recorded one (the data did not
    move), the app must take it at the first attempt and show it as written."""
    from app.domain.assistant import reply_checks  # noqa: PLC0415
    from app.infrastructure.sql.query_rules import load_reply_forms  # noqa: PLC0415

    drafts = json.loads(written.read_text(encoding="utf-8"))
    recorded = {x["id"]: x["prompt"] for x in json.loads(inputs_file.read_text(encoding="utf-8"))}
    forms = load_reply_forms()
    problems = {}
    for x in _run(Replayer(), drafts, **run):
        draft = drafts.get(x["id"], "")
        found = []
        if not draft:
            found.append("no draft")
        if not same_prompt(x["prompt"], recorded.get(x["id"])):
            found.append("prompt changed since --inputs")
        text, attempts = x["shown"] if isinstance(x["shown"], tuple) else (x["shown"], ())
        if x["sent_back"]:
            found.append("sent back: " + "; ".join(a.problem for a in attempts if a.problem))
        elif text != draft:
            found.append(f"shown changed: {text}")
        if x["gender"] != "man" and x["language"] != "en":
            words = reply_checks.masculine_words(draft, forms)
            if words:
                found.append(f"masculine words for a {x['gender']} user: {words}")
        if found:
            problems[x["id"]] = found
    return {"checked": len(drafts), "problems": problems}


def build_lines(inputs_file: Path = INPUTS, written_file: Path = WRITTEN, out: Path = OUT,
                source: str = "ft11/answers") -> dict:
    items = json.loads(inputs_file.read_text(encoding="utf-8"))
    written = json.loads(written_file.read_text(encoding="utf-8"))
    report = {}
    for split in ("train", "validation"):
        lines = [{"messages": [{"role": "user", "content": x["prompt"]}, {"role": "assistant", "content": written[x["id"]]}],
                  "labels": {"spec": f"{x['id']}-answer", "kind": "answer", "template": "ANSWER", "language": x["language"],
                             "gender": x["gender"], "split": split, "source": source,
                             "app_prompt": True}}  # the app's own prompt, recorded after E1
                 for x in items if x["split"] == split and written.get(x["id"])]  # fmt: skip
        out.mkdir(parents=True, exist_ok=True)
        (out / f"answers_{split}.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines),
                                                     encoding="utf-8")  # fmt: skip
        report[split] = len(lines)
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inputs", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--build", action="store_true")
    args = parser.parse_args(argv)
    print(inputs() if args.inputs else check() if args.check else build_lines())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
