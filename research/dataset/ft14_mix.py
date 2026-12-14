"""The fine-tune 14 mix (the last one): ft13's mix with its edits, the ft14 batch and answers (data/ft14, every
drafts file as she reviewed it), then her before -> after edits of 2026-12-12.

Her ruling of 2026-12-12: after a total, a shock word ("hal2ad?!", "w er", "3anjad?", "😮") gets "Hek tole3 bel
fwatir! ..." and no longer the details offer ("Badak nshuf el tafasil sawa?"), which contradicted her own 12 rows.
The rows are in reports/ft14_hek_tole3_before_after.md (32 train rows, approved) and kept in
raw/ft14/mix_edits.json with the 2 validation rows of the same kind. Each edit names its row by the checksum of the
prompt, since the same shock word can follow different totals and get a different spelling (fwatir / fawatir). An
edit that finds no row refuses the mix, and so does any row still answered with an old line. Her "shu el akhbar"
ruling of 2026-12-13 (7 rows, 3 of them validation) is in the same file with scope "question".

    python -m research.dataset.ft14_mix             # -> data/mix14_plain
    python -m research.dataset.ft14_mix --results   # data/mix14_plain -> data/mix14 (needs the database)
"""

import argparse
import hashlib
import json
import sys
from functools import cache
from pathlib import Path

from research.dataset import build as b
from research.dataset import ft9_mix as m9
from research.dataset import ft10_mix as m10
from research.dataset import ft11_mix as m11
from research.dataset import ft13_mix as m13
from research.dataset.mix import DATA_DIR

SOURCES = {**m13.SOURCES, "ft14": ("batch", "answers")}  # data/ft14: ft14_batch --replay, ft14_answers --build
PLAIN_DIR = DATA_DIR / "mix14_plain"
OUT_DIR = DATA_DIR / "mix14"
EDITS = b.RAW_DIR / "ft14" / "mix_edits.json"
EDITS_USED: set[str] = set()
OLD_LINES_LEFT: list[str] = []


def prompt_sha(prompt: str) -> str:
    return hashlib.sha1(prompt.encode("utf-8")).hexdigest()[:16]


@cache
def edits() -> dict[str, dict]:
    """prompt checksum -> {"split", "question", "before", "after"}, as she approved them."""
    return {e["prompt_sha1"]: e for e in json.loads(EDITS.read_text(encoding="utf-8"))}


def hek_tole3(rows: list[dict], split: str) -> tuple[list[dict], dict]:
    """The row an edit names, holding the old line, gets the new one; any other row with an old line is noted. An edit
    of scope "question" (her "shu el akhbar" ruling of 12-13) makes the old line wrong for that question only: the same
    reply stays right for other lines ("kifak, sho el akhbar?" -> "Mnih, merci! ...")."""
    old_lines = {e["before"] for e in edits().values() if e.get("scope") != "question"}
    old_pairs = {(e["question"].lower(), e["before"]) for e in edits().values() if e.get("scope") == "question"}
    out, changed = [], 0
    for row in rows:
        gold = row["messages"][-1]["content"]
        edit = edits().get(prompt_sha(row["messages"][0]["content"]))
        if edit is None or edit["split"] != split or edit["before"] != gold:
            asked = row["messages"][-2]["content"]
            asked = asked[asked.rfind("\nQuestion: ") + 11:].removesuffix("\nReply:").strip().lower()
            if gold in old_lines or (asked, gold) in old_pairs:
                OLD_LINES_LEFT.append(f"{split}: {gold}")
            out.append(row)
            continue
        EDITS_USED.add(edit["prompt_sha1"])
        changed += 1
        out.append({"messages": [*row["messages"][:-1], {**row["messages"][-1], "content": edit["after"]}],
                    "labels": {**row["labels"], "her_edit": "ft14_hek_tole3"}})
    return out, {"her hek tole3 edits": changed}


def finish(rows: list[dict], split: str) -> tuple[list[dict], dict]:
    rows, report = m13.her_edits(rows, split)
    rows, more = hek_tole3(rows, split)
    return rows, {**report, **more}


def build(out_dir: Path = PLAIN_DIR) -> dict:
    m13.EDITS_USED.clear()
    EDITS_USED.clear()
    OLD_LINES_LEFT.clear()
    report = m11.build(out_dir, SOURCES, then=finish)
    wanted = {("answer", k) for k in m13.edits()["answer"]} | {("question", k) for k in m13.edits()["question"]}
    if lost := sorted(wanted - m13.EDITS_USED):
        raise m11.MixError(f"her ft13 before -> after edits that match no line: {lost}")
    if lost := sorted(set(edits()) - EDITS_USED):
        raise m11.MixError(f"her hek tole3 edits that match no row: {[edits()[k]['question'] for k in lost]}")
    if OLD_LINES_LEFT:
        raise m11.MixError(f"rows still answered with an old line: {OLD_LINES_LEFT}")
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
