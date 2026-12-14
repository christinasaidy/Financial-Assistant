"""The fine-tune 12 mix (2026-12-10): ft11's mix, with every fix and her rulings, plus

- data/ft12: the gap batch (ft12_gaps --replay) as she reviewed it in two files: a brand named alone filtered on the
  brand only (307 lines, mostly spending totals, where ft11's data was 747 item-and-brand lines to 75 brand-only),
  places in her words, an item carried over a short reply, "X w Y nafs el shi", "bel X asde Y" and questions back
  with no gender.
- data/ft12 answers (ft12_answers --build): 76 answers to a brand named alone in a price question, each item shown
  apart and prices set side by side in USD (her review of ft12_brand_items_review_v2.md, 2026-12-10).

The lines are finished exactly as ft11's (ft11_mix.finish, same seed), so the two mixes differ only by the batch.

    python -m research.dataset.ft12_mix             # -> data/mix12_plain
    python -m research.dataset.ft12_mix --results   # data/mix12_plain -> data/mix12 (needs the database)
"""

import argparse
import json
import sys
from pathlib import Path

from research.dataset import ft9_mix as m9
from research.dataset import ft10_mix as m10
from research.dataset import ft11_mix as m11
from research.dataset.mix import DATA_DIR

SOURCES = {**m11.SOURCES, "ft12": ("gaps", "answers")}
PLAIN_DIR = DATA_DIR / "mix12_plain"
OUT_DIR = DATA_DIR / "mix12"


def build(out_dir: Path = PLAIN_DIR) -> dict:
    return m11.build(out_dir, SOURCES)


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
