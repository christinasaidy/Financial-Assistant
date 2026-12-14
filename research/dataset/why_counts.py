"""Her ruling of 2026-12-08 on "why so much" ("w er ktir def3a", "lesh hal2ad tole3?"): the answer names how many
times, never "ktir marrat", so the query counts every purchase, not only the 10 biggest it lists, and breaks ties at the
cut by date so the same rows come back every time.

`counted` turns the old query into the new one; the mix applies it to every gold and earlier reply (ft10_mix). The
answers to the old query were written without the count: each is run again through the app with the new query on its
seeded user (the prompt the app now sends, with the count and the brand column) and redrafted for her review.

    python -m research.dataset.why_counts --inputs   # -> raw/ft11/why_inputs.json
    python -m research.dataset.why_counts --check    # every redraft through the app's answer step
"""

import argparse
import json
import re
import tempfile
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_words as w
from research.dataset.ft10_budget_answers import Recorder

RAW = build.RAW_DIR / "ft11"
INPUTS, WRITTEN = RAW / "why_inputs.json", RAW / "why_answers.json"
MIX = build.DATA_DIR / "mix10_plain"
# her review of 2026-12-08: the line takes the gender of her wording ("jebet", "shtrit"), as her B option 1
GENDER_SET = {"ft7-answer-f7a-why-025": "man", "ft7-answer-f7a-why-027": "man", "ft7-answer-f7a-why-031": "man"}
from research.dataset.why_query import _WHY, counted, is_why  # noqa: F401  (re-exported)


def answer_rows(mix: Path = MIX) -> list[dict]:
    """The answer lines whose query (their source_spec's gold) is the old "why so much" query, with that query."""
    rows = [json.loads(line) for split in ("train", "validation")
            for line in (mix / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()]  # fmt: skip
    golds = {}
    for row in rows:
        gold = row["messages"][-1]["content"]
        if row["labels"].get("kind") != "answer" and is_why(gold):
            golds.setdefault(row["labels"].get("spec"), gold)
    return [{**row, "why_sql": golds[row["labels"]["source_spec"]]} for row in rows
            if row["labels"].get("kind") == "answer" and row["labels"].get("source_spec") in golds]


class _Replayer(Recorder):
    def __init__(self) -> None:
        super().__init__()
        self.draft = ""

    def write_answer(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.draft


def _run(model: Recorder, drafts: dict | None = None) -> list[dict]:
    from app.domain.assistant.prompt import Gender  # noqa: PLC0415
    from research.dataset.users import remove_user, seed_user  # noqa: PLC0415

    settings = build.load_settings()
    out = []
    for row in answer_rows():
        labels, prompt = row["labels"], row["messages"][0]["content"]
        from research.dataset.ft10_mix import AUDIT_FIXES, _sub_all  # noqa: PLC0415  (it imports this module)

        question = _sub_all(prompt.rsplit("Question: ", 1)[-1].split("\n", 1)[0], AUDIT_FIXES)  # her spellings
        gender = GENDER_SET.get(labels["spec"], labels["gender"])
        earlier = tuple(line[2:] for line in prompt.split("Earlier questions in this chat", 1)[-1]
                        .split("\nQuestion: ", 1)[0].split("\n")[1:] if line.startswith("- ")) \
            if "Earlier questions in this chat" in prompt else ()  # fmt: skip
        data = w.user_data(labels["user"])
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, model, data.today, Path(storage))
            user_id = seed_user(services, data.user)
            try:
                model.answer = counted(row["why_sql"])
                result = services.assistant.run_question(user_id, question, []).result
                model.prompts.clear()
                if drafts is not None:
                    model.draft = drafts.get(labels["spec"], "")
                shown = services.assistant.write_answer(question, result, services.assistant._sources(user_id, result.sql),
                                                        Gender(gender), earlier)  # fmt: skip
            finally:
                remove_user(services, user_id)
        today = next(line for line in prompt.split("\n") if line.startswith("Today: "))
        if today not in model.prompts[0]:
            raise SystemExit(f"{labels['spec']}: the user's today moved ({today})")
        out.append({"spec": labels["spec"], "split": labels["split"], "gender": gender,
                    "language": labels["language"], "question": question, "prompt": model.prompts[0],
                    "old_answer": row["messages"][-1]["content"], "shown": shown,
                    "sent_back": len(model.prompts) > 1})  # fmt: skip
    return out


def inputs() -> int:
    out = [{k: v for k, v in x.items() if k not in ("shown", "sent_back")} for x in _run(Recorder())]
    INPUTS.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(out)


def check() -> dict:
    drafts = json.loads(WRITTEN.read_text(encoding="utf-8"))
    recorded = {x["spec"]: x["prompt"] for x in json.loads(INPUTS.read_text(encoding="utf-8"))}
    problems = {}
    for x in _run(_Replayer(), drafts):
        draft, found = drafts.get(x["spec"], ""), []
        if not draft:
            found.append("no draft")
        if x["prompt"] != recorded.get(x["spec"]):
            found.append("prompt changed since --inputs")
        text, _ = x["shown"]
        if x["sent_back"]:
            found.append("sent back")
        elif draft and text != draft:
            found.append(f"shown differently: {text}")
        if found:
            problems[x["spec"]] = found
    return {"checked": len(drafts), "problems": problems}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inputs", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    print(inputs() if args.inputs else check())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
