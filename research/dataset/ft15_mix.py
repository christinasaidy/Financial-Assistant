"""The fine-tune 15 mix (2026-12-13): ft14's mix with every edit, plus the ft15 batches that live in the ft14 tools
(data/ft14: subspend, shortshop, g9 + its answers, g10, after ft14_batch --replay and ft14_answers --build), then her
"kam + verb" ruling of 2026-12-13: "kam sarafet / kam dafa3et ..." is not said, the amount word is aday / adesh / adde
(reports/ft15_kam_before_after.md, approved with her edits, kept in raw/ft15/mix_edits.json). Every edit must find a
question, or the mix is refused.

    python -m research.dataset.ft15_mix             # -> data/mix15_plain
    python -m research.dataset.ft15_mix --results   # data/mix15_plain -> data/mix15 (needs the database)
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
from research.dataset import ft13_mix as m13
from research.dataset import ft14_mix as m14
from research.dataset.mix import DATA_DIR

SOURCES = m14.SOURCES  # data/ft14 now holds the ft15 batches too
PLAIN_DIR = DATA_DIR / "mix15_plain"
OUT_DIR = DATA_DIR / "mix15"
EDITS = b.RAW_DIR / "ft15" / "mix_edits.json"
EDITS_USED: set[str] = set()
_QUESTION_LINE = re.compile(r"^(Question: |- )(.*)$")


@cache
def edits() -> dict[str, str]:
    """Old question -> her new one."""
    return json.loads(EDITS.read_text(encoding="utf-8"))["question"]


def kam_edits(rows: list[dict], split: str) -> tuple[list[dict], dict]:
    """A question that is an old one becomes her new one wherever the prompt shows it (the asked line and the chat's
    earlier questions)."""
    out, changed = [], 0
    for row in rows:
        prompt = row["messages"][0]["content"]
        lines = prompt.split("\n")
        for i, line in enumerate(lines):
            if (m := _QUESTION_LINE.match(line)) and m.group(2) in edits():
                EDITS_USED.add(m.group(2))
                lines[i] = m.group(1) + edits()[m.group(2)]
        new_prompt = "\n".join(lines)
        if new_prompt == prompt:
            out.append(row)
            continue
        changed += 1
        out.append({"messages": [{**row["messages"][0], "content": new_prompt}, *row["messages"][1:]],
                    "labels": {**row["labels"], "her_edit": "ft15_kam"}})
    return out, {"her kam edits": changed}


def finish(rows: list[dict], split: str) -> tuple[list[dict], dict]:
    rows, report = m14.finish(rows, split)
    rows, more = kam_edits(rows, split)
    return rows, {**report, **more}


def build(out_dir: Path = PLAIN_DIR) -> dict:
    m13.EDITS_USED.clear()
    m14.EDITS_USED.clear()
    m14.OLD_LINES_LEFT.clear()
    EDITS_USED.clear()
    report = m11.build(out_dir, SOURCES, then=finish)
    wanted = {("answer", k) for k in m13.edits()["answer"]} | {("question", k) for k in m13.edits()["question"]}
    if lost := sorted(wanted - m13.EDITS_USED):
        raise m11.MixError(f"her ft13 before -> after edits that match no line: {lost}")
    if lost := sorted(set(m14.edits()) - m14.EDITS_USED):
        raise m11.MixError(f"her hek tole3 edits that match no row: {[m14.edits()[k]['question'] for k in lost]}")
    if m14.OLD_LINES_LEFT:
        raise m11.MixError(f"rows still answered with an old line: {m14.OLD_LINES_LEFT}")
    if lost := sorted(set(edits()) - EDITS_USED):
        raise m11.MixError(f"her kam edits that match no question: {lost}")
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
