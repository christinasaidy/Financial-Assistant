"""The 41 stored rows the brand fix touched (2026-11-30) and how to see what the fix does: the fix itself is
brand_filter.fix_turns, which `rerender` applies to every row the mix reads, so no stored batch, job or plan is edited.

    python -m research.dataset.brand_golds      # lists the stored rows whose gold the fix changes
    python -m research.dataset.brand_golds --undo   # puts back the rows an earlier --write rewrote in data/ (label brand_gold)
"""

import argparse
import json
import re
from pathlib import Path

from research.dataset import build, mix
from research.dataset.brand_filter import brand_items, fix_turns
from research.dataset.rerender import UnreadablePrompt, read_prompt
from research.dataset.user_brands import brands_of


def changes(path: Path) -> list[tuple[int, str, str, str]]:
    """(line number, spec, the question, what the gold becomes) for the stored rows whose gold the fix changes."""
    out = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines()):
        if not line.strip():
            continue
        row = json.loads(line)
        labels = row["labels"]
        if labels.get("kind") == "answer" or labels.get("repair") or "user" not in labels:
            continue
        try:
            parts = read_prompt(row["messages"][0]["content"])
        except UnreadablePrompt:
            continue
        replies, gold = fix_turns(labels["user"], parts.names.vendors, [(e.question, e.reply) for e in parts.history],
                                  parts.question, row["messages"][1]["content"])  # fmt: skip
        if gold != row["messages"][1]["content"] or replies != [e.reply for e in parts.history]:
            out.append((number, labels.get("spec"), parts.question, gold))
    return out


def stored_files(data_dir: Path = build.DATA_DIR) -> list[Path]:
    found = []
    for source in mix.SOURCES:
        for split in mix.SPLITS:
            path = data_dir / source.format(split=split)
            if path.exists():
                found.append(path)
    return found


_PAIR = re.compile(r"item_name = '((?:[^']|'')*)' AND brand = '((?:[^']|'')*)'")
_ALONE = re.compile(r"(?<!AND )brand = '((?:[^']|'')*)'")


def _undo_sql(sql: str, user: int) -> str:
    """The item filter an earlier --write replaced: `item_name = I AND brand = B` back to `item_name = I`, and a lone
    `brand = B` back to the one item the user's receipts print B on."""
    if not sql.startswith(("SELECT", "WITH")):
        return sql
    on = brand_items(user)
    sql = _PAIR.sub(lambda m: f"item_name = '{m.group(1)}'", sql)

    def alone(m: re.Match) -> str:
        items = [i for i, brands in on.items() if m.group(1).replace("''", "'") in brands]
        return f"item_name = '{items[0]}'" if len(items) == 1 else m.group(0)

    return _ALONE.sub(alone, sql)


def undo(write: bool = False) -> int:
    """Put back the rows an earlier --write rewrote (the rows with the label brand_gold): the stored batches are as they
    were, since `rerender` now gives the brand filter to every row it reads."""
    total = 0
    for path in stored_files():
        lines = path.read_text(encoding="utf-8").splitlines()
        changed = False
        for number, line in enumerate(lines):
            if not line.strip():
                continue
            row = json.loads(line)
            if not row["labels"].pop("brand_gold", None):
                continue
            user = row["labels"]["user"]
            prompt = row["messages"][0]["content"]
            for exchange in read_prompt(prompt).history:
                prompt = prompt.replace(f"Reply: {exchange.reply}", f"Reply: {_undo_sql(exchange.reply, user)}", 1)
            row["messages"][0]["content"] = prompt
            row["messages"][1]["content"] = _undo_sql(row["messages"][1]["content"], user)
            lines[number] = json.dumps(row, ensure_ascii=False)
            changed = True
            total += 1
        if changed and write:
            path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    return total


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--undo", action="store_true")
    parser.add_argument("--write", action="store_true", help="with --undo")
    args = parser.parse_args(argv)
    if args.undo:
        print(undo(args.write), "stored rows", "restored" if args.write else "would be restored")
        return 0
    total = 0
    for path in stored_files():
        for number, spec, question, gold in changes(path):
            total += 1
            print(f"{path.parent.name}/{path.name}:{number} {spec} | {question[-70:]} | {gold[:170]}")
    print(total, "stored rows have a gold the fix changes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
