"""Fine-tune 10: answer lines for budgets, subscriptions and her friend's chat (2026-12-05).

The answer step had never seen a budget or subscription result (monthly_limit, spent, remaining, next_payment), and in
her friend's chat it said "aktar shi" over a one-row result and "hal shaher" about one receipt. These lines are the
answers to some of the new chats (raw/ft10/drafts_gaps.txt), each with the prompt the app itself sends: the chat's
query is run on its seeded user, and a recording model stands in for the answer step and keeps the prompt.
The answers are written for her review (raw/ft10/budget_answers.json), in the gender each line is given.

    python -m research.dataset.ft10_budget_answers --inputs   # -> raw/ft10/budget_answer_inputs.json
    python -m research.dataset.ft10_budget_answers --build    # -> data/ft10/budget_answers_{train,validation}.jsonl
"""

import argparse
import json
import tempfile
from collections import defaultdict
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_words as w
from research.dataset import ft10_chats as f

RAW = build.RAW_DIR / "ft10"
INPUTS, WRITTEN = RAW / "budget_answer_inputs.json", RAW / "budget_answers.json"
OUT = build.DATA_DIR / "ft10"
ITEMS = ("f10-bud-01", "f10-bud-02", "f10-bud-03", "f10-bud-04", "f10-bud-05", "f10-bud-06", "f10-bud-07", "f10-bud-08",
         "f10-bud-09", "f10-bud-12", "f10-bud-13", "f10-bud-14", "f10-bud-26", "f10-bud-33", "f10-bud-43", "f10-bud-45",
         "f10-old-02", "f10-sub-01", "f10-sub-02", "f10-sub-03", "f10-sub-04", "f10-sub-05", "f10-sub-06", "f10-sub-07",
         "f10-sub-08", "f10-sub-09", "f10-frd-05", "f10-frd-09", "f10-frd-12", "f10-frd-15", "f10-frd-23",
         # when / which purchase, other months, last year, last week, percent, closest, per day, months over, this month
         # against last, one subscription, the priciest, "bi hay el fatoura", and one-row results without "aktar"
         "f10-bw-01", "f10-bw-03", "f10-bw-09", "f10-bw-11", "f10-bw-15", "f10-bw-17", "f10-bw-19", "f10-bw-21",
         "f10-bw-23", "f10-bw-25", "f10-bw-27", "f10-sb-01", "f10-sb-04", "f10-fr2-01", "f10-fr2-02", "f10-fr2-07",
         "f10-fr2-08",
         # her review 3: a budget already over (negative per day / per week), the reason, since when, "too many?", a
         # month's budgets, and one-row results answered without "aktar"
         "f10-bw-24b", "f10-bw-35", "f10-bw-33", "f10-sb-06", "f10-sb-11", "f10-bw-34a", "f10-one-01", "f10-one-02",
         "f10-one-03",
         # her review 4: after an over-budget answer, "ley?" / "ley hal2ad?" explained by where the money went
         "f10-re-01", "f10-re-04",
         # 2026-12-06: answers about ONE receipt ("Period: one receipt"), never "hal shaher"
         "f10-hf-01", "f10-hf-03", "f10-ar-01", "f10-ar-03", "f10-it-01", "f10-it-02", "f10-it-04", "f10-it-05",
         "f10-sh-03", "f10-rc-04")  # fmt: skip
VALIDATION = frozenset({"f10-bud-07", "f10-sub-05", "f10-frd-12", "f10-bw-21", "f10-fr2-07"})
GENDERS = ("man", "woman", "not given")


class Recorder(f.c.StandIn):
    """The SQL step answers with the gold; the answer step's prompt is kept (and nothing usable is returned)."""

    def __init__(self) -> None:
        super().__init__()
        self.prompts: list[str] = []

    def write_answer(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return ""


def inputs() -> int:
    from app.domain.assistant.prompt import Gender  # noqa: PLC0415
    from research.dataset.users import remove_user, seed_user  # noqa: PLC0415

    jobs = {j["id"]: j for j in f.c.read_jobs(f.JOBS_FILE)}
    by_user = defaultdict(list)
    for n, ident in enumerate(ITEMS):
        by_user[jobs[ident]["user"]].append((n, jobs[ident]))
    settings = build.load_settings()
    out = []
    for number, mine in sorted(by_user.items()):
        data = w.user_data(number)
        model = Recorder()
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, model, data.today, Path(storage))
            user_id = seed_user(services, data.user)
            try:
                for n, job in mine:
                    earlier = [(t["question"], t.get("checked_reply") or t["gold_reply"], t.get("shown") or "")
                               for t in job["turns"][:-1]]  # fmt: skip
                    last = job["turns"][-1]
                    model.answer = last.get("checked_reply") or last["gold_reply"]
                    outcome = services.assistant.run_question(user_id, last["question"], f.c.as_exchanges(earlier))
                    result = outcome.result
                    gender = GENDERS[n % 3]
                    model.prompts.clear()
                    services.assistant.write_answer(last["question"], result, services.assistant._sources(user_id, result.sql),
                                                    Gender(gender), tuple(q for q, _, _ in earlier))  # fmt: skip
                    out.append({"id": job["id"], "split": "validation" if job["id"] in VALIDATION else "train",
                                "language": job["language"], "gender": gender, "question": last["question"],
                                "prompt": model.prompts[0], "answer": ""})  # fmt: skip
            finally:
                remove_user(services, user_id)
    out.sort(key=lambda x: ITEMS.index(x["id"]))
    INPUTS.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(out)


def build_lines() -> dict:
    items = json.loads(INPUTS.read_text(encoding="utf-8"))
    written = json.loads(WRITTEN.read_text(encoding="utf-8"))
    report = {}
    for split in ("train", "validation"):
        lines = [{"messages": [{"role": "user", "content": x["prompt"]}, {"role": "assistant", "content": written[x["id"]]}],
                  "labels": {"spec": f"{x['id']}-answer", "kind": "answer", "template": "ANSWER", "language": x["language"],
                             "gender": x["gender"], "split": split, "source": "ft10/budget_answers"}}
                 for x in items if x["split"] == split and written.get(x["id"])]  # fmt: skip
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / f"budget_answers_{split}.jsonl").write_text(
            "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines), encoding="utf-8")
        report[split] = len(lines)
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inputs", action="store_true")
    mode.add_argument("--build", action="store_true")
    args = parser.parse_args(argv)
    print(inputs() if args.inputs else build_lines())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
