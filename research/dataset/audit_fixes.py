"""What the read-only audit of the mix found before fine-tune 6 training (2026-11-30), kept apart from the batches.

1. EXCLUDED: nothing (no reviewed line is dropped). GOLD_DISAGREES_WITH_THE_APP lists the approved golds the app's own
   checks disagree with; they stay in as approved. RETARGETED: one gold the app's check_meaning refused (manicure), back
   in with a corrected target (a not-found question back, an existing sentence) and the question untouched. Key: the
   spec and the question as the mix writes it.
2. relabel_kinds: a stored row labelled "sql" whose gold is a question back (5 rows of b4-43-11, kind B12) gets its
   kind from its gold.
3. dropped_copies: a row whose prompt and gold equal an earlier row's is dropped (2 rows: the mix's cap allows a
   question twice, but a second copy of the very same prompt and gold teaches nothing).
The brand golds are research/dataset/brand_golds.py.

    python -m research.dataset.audit_fixes --write     # relabel the stored rows
"""

import argparse
import json
import re
from pathlib import Path

from research.dataset.rerender import UnreadablePrompt, read_prompt

EXCLUDED: dict[tuple[str, str], str] = {}  # no reviewed line is dropped (her ruling, 2026-11-30: this is the only run)

# Golds her approved lines have and the app's own checks disagree with. They stay in the mix exactly as approved; the list
# makes the disagreement visible (test_audit_fixes.py checks each one is in the mix and still disagrees).
GOLD_DISAGREES_WITH_THE_APP = {
    ("ft6-b2-sh15", "ekher ma7al rehet aalay, w adesh dafa3et honik?"):
        "check_dates: the follow-up names no period; the check wants the earlier question's (the gold may mean ever)",
    ("ft6-cd-j7", "laban?"):
        "check_dates: the answer after a question back names no period; the check wants the earlier question's year",
    ("ft6-cd-n7_8", "el dekhan ghele aw ba3do nafs el se3er?"):
        "check_dates: the follow-up names no period; the check wants the earlier question's (July 2025)",
    ("ft6-cd-n6_11", "bokra ra7 nekol bara, wen akalet ekher mara w aday dafa3et?"):
        "check_meaning: the sentence names eating out only through 'nekol bara' and 'akalet', which the word table does not "
        "know; it was accepted by accident ('bokra' read as 'bakery') until the matcher stopped loose-matching everyday words",
    # ("b5-sl-v-68", "aday dafa3et 3al djej hal chaher?") left this list on 2026-12-02: the app now agrees with its
    # gold ('whole chicken' for 'djej'), since the table's word for an item the user never bought names their items
    # with that item's name in theirs (checks._table_word_in_name).
}  # fmt: skip

# Three of the first eight went back in (her decision, 2026-11-30: no line is dropped); two get a corrected target, with
# their question untouched and only a sentence the batches already use for the case ("ma edert le2e fatoura 3an <the user's
# word>", the question back for an item the user never bought: 51 lines of batch 2, 60 of batch 3, the short lists of batch
# 5). The other three were wrongly changed by the mix itself: ft6-cd-j17, ft6-vs25 and ft6-vs28 are fine as stored but the
# shop swap renamed shops the question never writes in a spelling it can read ("zaatar w zet" for Zaatar w Zeit, "movies"
# for the cinemas): shop_names.NOT_SWAPPED.
RETARGETED = {
    ("b3-36-3", "adeysh bedfa3 3adatan 3al manicure bel shaher?"): "CLARIFY: ma edert le2e fatoura 3an manicure",
}  # fmt: skip


def _key(question: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", question.lower()).split())


_EXCLUDED = {(spec, _key(question)): why for (spec, question), why in EXCLUDED.items()}
_RETARGETED = {(spec, _key(question)): gold for (spec, question), gold in RETARGETED.items()}


def retargeted(row: dict) -> dict:
    """The row with its corrected target (RETARGETED), its question untouched, or the row as it is."""
    spec = row["labels"].get("spec")
    if not any(spec == s for s, _ in _RETARGETED):
        return row
    try:
        question = read_prompt(row["messages"][0]["content"]).question
    except UnreadablePrompt:
        return row
    gold = _RETARGETED.get((spec, _key(question)))
    if gold is None:
        return row
    return {**row, "messages": [row["messages"][0], {**row["messages"][1], "content": gold}, *row["messages"][2:]],
            "labels": {**row["labels"], "kind": "clarify", "retargeted": True}}


def excluded(row: dict) -> bool:
    spec = row["labels"].get("spec")
    if not any(spec == s for s, _ in _EXCLUDED):
        return False
    try:
        question = read_prompt(row["messages"][0]["content"]).question
    except UnreadablePrompt:
        return False
    return (spec, _key(question)) in _EXCLUDED


def dropped_copies(rows: list[dict]) -> list[dict]:
    seen: set[tuple[str, str]] = set()
    out = []
    for row in rows:
        key = (row["messages"][0]["content"], row["messages"][1]["content"])
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


def kind_of(gold: str) -> str:
    gold = gold.strip()
    for head, kind in (("CLARIFY", "clarify"), ("UNSUPPORTED", "unsupported"), ("REPLY", "reply")):
        if gold.startswith(head):
            return kind
    return "sql"


def relabel_kinds(write: bool = False) -> list[tuple[Path, int, str, str]]:
    """Stored rows labelled sql whose gold is a question back, a refusal or a reply (and the other way round)."""
    from research.dataset import brand_golds  # noqa: PLC0415 (it imports the mix, which imports this module)

    found = []
    for path in brand_golds.stored_files():
        lines = path.read_text(encoding="utf-8").splitlines()
        changed = False
        for number, line in enumerate(lines):
            if not line.strip():
                continue
            row = json.loads(line)
            if row["labels"].get("kind") not in ("sql", "clarify", "reply", "unsupported"):
                continue
            kind = kind_of(row["messages"][1]["content"])
            if row["labels"]["kind"] != kind and kind != "sql":
                found.append((path, number, row["labels"]["kind"], kind))
                if write:
                    row["labels"]["kind"] = kind
                    lines[number] = json.dumps(row, ensure_ascii=False)
                    changed = True
        if changed:
            path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    return found


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    found = relabel_kinds(args.write)
    for path, number, old, new in found:
        print(f"{path.parent.name}/{path.name}:{number} kind {old} -> {new}")
    print(len(found), "stored rows", "relabelled" if args.write else "would be relabelled")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
