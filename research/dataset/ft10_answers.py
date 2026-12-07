"""Fine-tune 10: the answer step's two untrained paths (the rule-by-rule check of 2026-12-05).

- "w ghayro? / what else?" with nothing left beyond what the earlier answers showed: the app sends the answer prompt
  with `nothing_else` and no rows; the answer is one of the app's own forms (follow_ups: "Hayda bas.", "Heda howe bas.",
  "Ma fi ghayro."; English "That's all." ...), chosen as the app chooses it. 0 training lines had this prompt.
- "ma fhemet / shra7le / shu ya3ne" straight after an answer: the app asks for the same answer again more simply
  (`simpler`: the earlier answer and the user's message), one short sentence with the main number. 0 lines had it.
  The sentences are the writer's (raw/ft10/simpler.json), for her review.

    python -m research.dataset.ft10_answers --inputs    # raw/ft10/simpler_inputs.json for the writer
    python -m research.dataset.ft10_answers --build     # -> data/ft10/answers_{train,validation}.jsonl
"""

import argparse
import json
import random
import re

from app.domain.assistant.follow_ups import ARABIZI_NOTHING_ELSE, ENGLISH_NOTHING_ELSE, is_explain_again, is_what_else
from research.dataset import build

MIX = build.DATA_DIR / "mix"
RAW = build.RAW_DIR / "ft10"
INPUTS, WRITTEN = RAW / "simpler_inputs.json", RAW / "simpler.json"
OUT = build.DATA_DIR / "ft10"
SEED = "fyp-dataset/ft10-answers"
WHAT_ELSE = {"arabizi": ["w ghayro?", "shu kamen?", "fi shi tene?", "w ghayra?", "tayeb ghayro?", "kamen shi?"],
             "english": ["what else?", "anything else?", "and what else?"]}
NOT_UNDERSTOOD = ["ma fhemet", "ma fhemt shi", "shra7le aktar", "shu ya3ne?", "ma fhemet, shra7le", "ya3ne shu?",
                  "sorry ma fhemt", "wade7le aktar"]  # every one is caught by the app's is_explain_again
SIMPLER_RULE = ("- The user did not understand the earlier answer below. Write it again more simply: one short sentence "
                "with the main number, in the language of the user's last message.")  # prompt.py, word for word
NOTHING_RULE = ("- The user asked what else there is, and nothing is left beyond what the earlier answers showed. Say so "
                "in one short sentence, in the language of the question, for example \"Hayda bas.\", \"Heda howe bas.\" "
                "or \"Ma fi ghayro.\"")  # prompt.py, word for word
_ADVICE = "- You may comment briefly on the numbers when the question asks for it. Give no other advice."


def answers(split):
    for line in (MIX / f"{split}.jsonl").open(encoding="utf-8"):
        row = json.loads(line)
        if row["labels"].get("kind") == "answer":
            yield row


def _rows(prompt):
    return re.findall(r"^Row: .*$", prompt, re.M)


def nothing_else_line(row, question):
    """The same answer prompt for "w ghayro?" with nothing left: no rows, no totals, the earlier question listed."""
    prompt = row["messages"][0]["content"]
    asked = re.search(r"^Question: (.*)$", prompt, re.M).group(1)
    head, tail = prompt.split("\nQuestion: ", 1)
    head = head.replace(_ADVICE, _ADVICE + "\n" + NOTHING_RULE, 1)
    if "Earlier questions in this chat" not in head:
        head += "\nEarlier questions in this chat (the question below may follow on from them; name what it is about):"
    head += f"\n- {asked}"
    columns = re.search(r"^Result columns: .*$", tail, re.M).group(0)
    new = f"{head}\nQuestion: {question}\n{columns}\n\nAnswer:"
    arabizi = row["labels"].get("language") in ("arabizi", "mixed")
    forms = ARABIZI_NOTHING_ELSE if arabizi else ENGLISH_NOTHING_ELSE
    gold = forms[sum(map(ord, question)) % len(forms)]  # follow_ups.nothing_else, as the app picks it
    return {"messages": [{"role": "user", "content": new}, {"role": "assistant", "content": gold}],
            "labels": {**row["labels"], "spec": f"f10-nothing-{row['labels'].get('spec')}", "kind": "answer",
                       "source": "ft10/answers"}}  # fmt: skip


def simpler_prompt(row, message):
    prompt = row["messages"][0]["content"]
    prompt = prompt.replace(_ADVICE, _ADVICE + "\n" + SIMPLER_RULE, 1)
    asked = re.search(r"^Question: .*$", prompt, re.M).group(0)
    shown = row["messages"][-1]["content"]
    return prompt.replace(asked, f"{asked}\nEarlier answer: {shown}\nThe user's last message: {message}", 1)


def pick(split, n, rng):
    rows = [r for r in answers(split) if 1 <= len(_rows(r["messages"][0]["content"])) <= 6]
    rng.shuffle(rows)
    return rows[:n]


def inputs():
    rng = random.Random(f"{SEED}/simpler")
    chosen = [r for r in pick("train", 400, rng) if r["labels"].get("language") in ("arabizi", "mixed")][:24]
    chosen += [r for r in pick("validation", 200, rng) if r["labels"].get("language") in ("arabizi", "mixed")][:4]
    out = []
    for n, row in enumerate(chosen):
        message = NOT_UNDERSTOOD[n % len(NOT_UNDERSTOOD)]
        assert is_explain_again(message), message
        prompt = row["messages"][0]["content"]
        out.append({"id": f"f10-simpler-{n + 1:02d}", "spec": row["labels"].get("spec"), "split": row["labels"].get("split"),
                    "gender": re.search(r"The user is a (woman|man)\.|The user's gender is not given", prompt).group(0),
                    "question": re.search(r"^Question: (.*)$", prompt, re.M).group(1), "rows": _rows(prompt),
                    "totals": re.findall(r"^Column totals: .*$", prompt, re.M), "earlier_answer": row["messages"][-1]["content"],
                    "user_message": message, "simpler": ""})  # fmt: skip
    INPUTS.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(out)


def build_lines():
    rng = random.Random(f"{SEED}/nothing")
    report = {}
    by_spec = {(r["labels"].get("spec"), r["messages"][-1]["content"]): r for split in ("train", "validation") for r in answers(split)}
    written = {x["id"]: x for x in json.loads(WRITTEN.read_text(encoding="utf-8"))} if WRITTEN.exists() else {}
    for split, n in (("train", 30), ("validation", 4)):
        lines = []
        for k, row in enumerate(r for r in pick(split, 200, rng) if any(c in r["messages"][0]["content"]
                                                                     for c in ("item_name |", "vendor |", "category |"))):  # fmt: skip
            if k >= n:
                break
            lang = "arabizi" if row["labels"].get("language") in ("arabizi", "mixed") else "english"
            question = WHAT_ELSE[lang][k % len(WHAT_ELSE[lang])]
            assert is_what_else(question), question
            lines.append(nothing_else_line(row, question))
        for item in written.values():
            if item.get("split") != split or not item.get("simpler"):
                continue
            row = by_spec[(item["spec"], item["earlier_answer"])]
            lines.append({"messages": [{"role": "user", "content": simpler_prompt(row, item["user_message"])},
                                       {"role": "assistant", "content": item["simpler"]}],
                          "labels": {**row["labels"], "spec": item["id"], "kind": "answer", "source": "ft10/answers"}})  # fmt: skip
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / f"answers_{split}.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines),
                                                   encoding="utf-8")  # fmt: skip
        report[split] = {"nothing else": sum("f10-nothing" in x["labels"]["spec"] for x in lines),
                         "simpler": sum("f10-simpler" in x["labels"]["spec"] for x in lines)}  # fmt: skip
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inputs", action="store_true")
    mode.add_argument("--build", action="store_true")
    args = parser.parse_args(argv)
    print(inputs() if args.inputs else build_lines())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
