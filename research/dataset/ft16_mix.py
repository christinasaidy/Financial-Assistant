"""The fine-tune 16 mix (2026-12-13): ft15's mix with every edit, plus
- branch names (branch_names.py): in ~30% of the rows whose question names a listed chain shop, the list / SQL / replies
  show a branch name ("Foodies Hamra", "New Spinneys", "Achrafieh - Dunkin") while the question keeps the user's word,
  because ft15 failed "foodies" 0/4 on her account (training users had exactly "Foodies"; she has "New Foodies");
- the g14 short-name chats (data/ft14, once she approves them): a real part of a shop's name, half as a chat's first line.

    python -m research.dataset.ft16_mix             # -> data/mix16_plain
    python -m research.dataset.ft16_mix --results   # data/mix16_plain -> data/mix16 (needs the database)
"""

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

from research.dataset import branch_names as bn
from research.dataset import contained_items as ci
from research.dataset import ft9_mix as m9
from research.dataset import ft10_mix as m10
from research.dataset import ft11_mix as m11
from research.dataset import ft15_mix as m15
from research.dataset.mix import DATA_DIR

PLAIN_DIR = DATA_DIR / "mix16_plain"
OUT_DIR = DATA_DIR / "mix16"
_FT15_FINISH = m15.finish  # kept before build() swaps it in


def branches(rows: list[dict], split: str) -> tuple[list[dict], dict]:
    out, shops, extra = [], Counter(), []
    for index, row in enumerate(rows):
        # no generated both-names copies (2026-12-14): bn.both_listed made 80 rows that asked "X aw Y?" on an exact
        # name (exam S09 375 -> 178); her word: no generator. exact_shop_check.py gates the mix instead.
        new = bn.renamed(row, index, split)
        shops.update((new["labels"].get("branch_names") or {}).keys() if new is not row else ())
        out.append(new)
    changed = sum(1 for a, b in zip(rows, out) if a is not b)
    out += extra
    return out, {f"{split} both-names ask-back rows": len(extra), f"{split} branch-name rows": changed, f"{split} branch-name shops": len(shops),
                 f"{split} foodies rows": shops["Foodies"], f"{split} dunkin rows": shops["Dunkin"]}  # per split: the report merges


_ITEMS = re.compile(r"^The user's items: (.*)$", re.M)


def widened(rows: list[dict], split: str) -> tuple[list[dict], dict]:
    """Her rule (2026-12-13): an item asked includes the listed items containing it (jeans -> bell jeans). Only the
    trained SQL changes; answer rows keep their query, result and numbers matched; history lines stay as written
    (input, not trained). A longer item the user set apart by name is not added."""
    out, n, skipped = [], 0, 0
    for row in rows:
        gold = row["messages"][-1]["content"]
        prompt = row["messages"][-2]["content"]
        m = _ITEMS.search(prompt)
        if row["labels"].get("kind") == "answer" or not m or not gold.startswith(("SELECT", "WITH")):
            out.append(row)
            continue
        items = re.findall(r'"([^"]+)"', m.group(1))
        said = " ".join(re.findall(r"^Question: (.*)$", prompt, re.M))
        apart = ci.said_apart(gold, items, said)
        new = ci.widen(gold, [i for i in items if i not in apart])
        skipped += bool(apart) and ci.widen(gold, items) != new
        if new == gold:
            out.append(row)
            continue
        row = {**row, "messages": row["messages"][:-1] + [{**row["messages"][-1], "content": new}],
               "labels": {**row["labels"], "contained_items": True}}
        out.append(row)
        n += 1
    return out, {f"{split} contained-items rows": n, f"{split} contained-items kept apart by the user": skipped}


CONTRAST_SHARE = 0.25


def _share(row: dict, salt: str) -> float:
    text = salt + row["messages"][-2]["content"] + row["messages"][-1]["content"]
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:8], 16) / 0xFFFFFFFF


def contrasted(rows: list[dict], split: str) -> tuple[list[dict], dict]:
    """The other half of her rule: a listed item that contains the asked name but is another thing (DIFFERENT:
    water bill for "water") stays out. In ~25% of the SQL rows asking such an item, the list gains that other thing
    and the query is unchanged, so the model must judge by meaning, not by the shared word."""
    out, pairs = [], Counter()
    for row in rows:
        gold = row["messages"][-1]["content"]
        prompt = row["messages"][-2]["content"]
        m = _ITEMS.search(prompt)
        if row["labels"].get("kind") == "answer" or not m or not gold.startswith(("SELECT", "WITH")) \
                or _share(row, "contrast") >= CONTRAST_SHARE:
            out.append(row)
            continue
        items = re.findall(r'"([^"]+)"', m.group(1))
        asked = [n for f in ci._FILTER.finditer(gold) if not ci._NEGATED.search(gold[: f.start()]) for n in ci._names(f)]
        options = [(a, b) for a in asked if a in items for b in ci.DIFFERENT.get(a, ()) if b not in items and b not in gold]
        if not options:
            out.append(row)
            continue
        a, b = options[int(_share(row, "pick") * len(options)) % len(options)]
        at = int(_share(row, "place") * (len(items) + 1)) % (len(items) + 1)
        line = "The user's items: " + ", ".join(f'"{i}"' for i in items[:at] + [b] + items[at:])
        prompt = prompt[: m.start()] + line + prompt[m.end():]
        row = {**row, "messages": row["messages"][:-2] + [{**row["messages"][-2], "content": prompt}, row["messages"][-1]],
               "labels": {**row["labels"], "contrast_item": [a, b]}}
        pairs[(a, b)] += 1
        out.append(row)
    return out, {f"{split} contrast rows": sum(pairs.values()), f"{split} contrast pairs": {f"{a} / {b}": n for (a, b), n in pairs.most_common()}}


def finish(rows: list[dict], split: str) -> tuple[list[dict], dict]:
    rows, report = _FT15_FINISH(rows, split)
    rows, more = branches(rows, split)
    rows, wide = widened(rows, split)
    rows, contrast = contrasted(rows, split)
    return rows, {**report, **more, **wide, **contrast}


def build(out_dir: Path = PLAIN_DIR) -> dict:
    original = m15.finish
    m15.finish = finish  # ft15's build runs every ft15 check; only its last step gains the branch names
    try:
        return m15.build(out_dir)
    finally:
        m15.finish = original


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
