"""The fine-tune 17 mix (2026-12-14), the last run: ft15's mix with every edit, plus
- the branch names of ft16 (branch_names.renamed: "foodies" -> "Antelias - Foodies" in some users' lists), which fixed
  Foodies 0/4 -> 4/4 and 10/10 on new short names;
- the batches she approves for ft17 (data/ft14, through ft15's sources).
Not in it, on purpose (her ft16 results of 2026-12-14):
- no generated "X aw Y?" copies (branch_names.both_listed): 80 rows asked on an exact shop name, exam S09 375 -> 178;
- no widening and no code-made contrast rows (contained_items): cream -> hand cream, fish -> canned fish.
The build refuses (MixError) if exact_shop_check finds one ask-back or pick of a longer name when the exact listed name
was typed, in train or validation.

    python -m research.dataset.ft17_mix             # -> data/mix17_plain
    python -m research.dataset.ft17_mix --results   # data/mix17_plain -> data/mix17 (needs the database)
"""

import argparse
import json
import sys
from pathlib import Path

from research.dataset import exact_shop_check as esc
from research.dataset import ft9_mix as m9
from research.dataset import ft10_mix as m10
from research.dataset import ft11_mix as m11
from research.dataset import ft15_mix as m15
from research.dataset import ft16_mix as m16
from research.dataset.mix import DATA_DIR

PLAIN_DIR = DATA_DIR / "mix17_plain"
OUT_DIR = DATA_DIR / "mix17"
_FT15_FINISH = m15.finish  # kept before build() swaps it in
WRONG_ASK = "ask-back, one of the names typed exactly (wrong)"


def finish(rows: list[dict], split: str) -> tuple[list[dict], dict]:
    rows, report = _FT15_FINISH(rows, split)
    rows, more = m16.branches(rows, split)  # renames only: m16.branches makes no both-names copies any more
    return rows, {**report, **more}


def shop_gate(out_dir: Path) -> dict:
    """Her warning of 2026-12-13 as a hard stop: 0 wrong ask-backs and 0 picks of the longer name, train and validation."""
    report, bad = {}, []
    for split in ("train", "validation"):
        path = out_dir / f"{split}.jsonl"
        r = esc.audit(str(path))
        report[f"{split} exact-shop check"] = r["counts"]
        n = len(r["violations"]) + r["counts"].get(WRONG_ASK, 0)
        if n:
            bad.append(f"{split}: {n} rows ask 'X aw Y?' or pick the longer shop when the exact name was typed, e.g. "
                       + " / ".join(r["violations"][:3]))
    if bad:
        raise m11.MixError("; ".join(bad))
    return report


def build(out_dir: Path = PLAIN_DIR) -> dict:
    original = m15.finish
    m15.finish = finish  # ft15's build runs every ft15 check; only its last step gains the branch names
    try:
        report = m15.build(out_dir)
    finally:
        m15.finish = original
    return {**report, **shop_gate(out_dir)}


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
