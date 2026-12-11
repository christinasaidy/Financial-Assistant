"""The fine-tune 13 mix (2026-12-11): ft12's mix, with every fix and her rulings, plus

- data/ft13 batch (ft13_batch --replay): her app test of ft12 as chats, the after-insult chats, the thick lines of
  reports/ft13_coverage_plan.md (her forms on many lines, written by hand) and the budget questions;
- data/ft13 answers (ft13_answers --build): the answers to those chats' last questions, drafted from each user's rows.

Last, her before -> after edits of the old lines (reports/ft13_mix_before_after.md, reviewed 2026-12-11, kept in
raw/ft13/mix_edits.json): "wa7de" -> we7de / wehde in answers, "Hamdella" -> Hamdela in replies, and "kallafne" /
"kallafetne" -> kalafne / kalafetne in the user's questions, everywhere the line or its chat shows them. Every edit
must find a line, or the mix is refused.

    python -m research.dataset.ft13_mix             # -> data/mix13_plain
    python -m research.dataset.ft13_mix --results   # data/mix13_plain -> data/mix13 (needs the database)
"""

import argparse
import json
import re
import sys
from functools import cache
from pathlib import Path

from research.dataset import build as b
from research.dataset import ft9_mix as m9
from research.dataset import ft10_mix as m10
from research.dataset import ft11_mix as m11
from research.dataset import ft12_mix as m12
from research.dataset.mix import DATA_DIR

SOURCES = {**m12.SOURCES, "ft13": ("batch", "answers")}
PLAIN_DIR = DATA_DIR / "mix13_plain"
OUT_DIR = DATA_DIR / "mix13"
EDITS = b.RAW_DIR / "ft13" / "mix_edits.json"
EDITS_USED: set[tuple[str, str]] = set()
_QUESTION_LINE = re.compile(r"^(Question: |- )(.*)$")
_ANSWER_LINE = re.compile(r"^(Reply: |Earlier answer: )(.*)$")


@cache
def edits() -> dict[str, dict[str, str]]:
    """{"answer": old assistant line -> new, "question": old question -> new}, as she approved them."""
    return json.loads(EDITS.read_text(encoding="utf-8"))


def her_edits(rows: list[dict], split: str) -> tuple[list[dict], dict]:
    """Her before -> after edits: an assistant line that is an old one becomes the new one, and so does a chat's
    earlier reply that quotes it; a question that is an old one becomes the new one wherever the prompt shows it."""
    answers, questions = edits()["answer"], edits()["question"]
    out, changed = [], 0
    for row in rows:
        prompt, gold = row["messages"][0]["content"], row["messages"][-1]["content"]
        new_gold = answers.get(gold, gold)
        if new_gold != gold:
            EDITS_USED.add(("answer", gold))
        lines = prompt.split("\n")
        for i, line in enumerate(lines):
            if (m := _QUESTION_LINE.match(line)) and m.group(2) in questions:
                EDITS_USED.add(("question", m.group(2)))
                lines[i] = m.group(1) + questions[m.group(2)]
            elif (m := _ANSWER_LINE.match(line)) and m.group(2) in answers:
                lines[i] = m.group(1) + answers[m.group(2)]
        new_prompt = "\n".join(lines)
        if new_prompt == prompt and new_gold == gold:
            out.append(row)
            continue
        changed += 1
        out.append({"messages": [{**row["messages"][0], "content": new_prompt}, *row["messages"][1:-1],
                                 {**row["messages"][-1], "content": new_gold}],
                    "labels": {**row["labels"], "her_edit": "ft13_mix_before_after"}})
    return out, {"her before -> after edits": changed}


def build(out_dir: Path = PLAIN_DIR) -> dict:
    EDITS_USED.clear()
    report = m11.build(out_dir, SOURCES, then=her_edits)
    wanted = {("answer", k) for k in edits()["answer"]} | {("question", k) for k in edits()["question"]}
    if lost := sorted(wanted - EDITS_USED):
        raise m11.MixError(f"her before -> after edits that match no line: {lost}")
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", action="store_true")
    parser.add_argument("--out", type=Path, default=None, help="write the plain mix here instead (a scratch build)")
    args = parser.parse_args(argv)
    try:
        report = m10.with_results(PLAIN_DIR, OUT_DIR) if args.results else build(args.out or PLAIN_DIR)
    except (m9.LeakError, m11.MixError) as exc:
        print("REFUSED:", *str(exc).split("; "), sep="\n  ")
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
