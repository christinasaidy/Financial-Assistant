"""The fine-tune 9 mix: a continuation of ft8 (one epoch from the ft8 adapter). Every ft9 line she reviewed (data/ft9),
samples of ft8's and ft7's own lines (so their lessons stay), and a fresh seeded sample of the ft6 mix with ft7's and
ft8's fixes (every shop for "where", the brand on line lists, her ask-back wording) and two more:

- WHY: batch 5 taught "ley hal2ad defe3" / "aanjad, ley hal2ad defe3" / "Ma habait, ley hal2ad def3a" after a total as a
  reaction ("Eh, ktir!"); ft8 kept answering her "ley hal2ad def3a" that way despite 32 new why lines. Her call of
  2026-12-03 ("it can be both"): the query, the biggest lines of that total (a whole total: by category). RELABEL
  holds the three, and all three are in the sample.
- BRAND: the share of brand-filter lines fell from 4.3% (ft6's mix) to 2.9% (ft8's), and ft8's exam brand section fell
  from 392 to 357 (it filtered the item: "Panadol" -> painkillers). BRAND_FORCED old brand-filter lines go in on top
  of their share.

CLARIFY_FORCED and GENDERED_EACH keep a smaller share of ft8's extra asking back and gender forms, as ft9 starts from
ft8. Refused before anything is written if a question copies a test question (every repo test set, the ft6 exam and
the held-out tests, her ft7 chat included) or a line names one of the 40 kept-out items.
"""

import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

from research.dataset import ft7_mix as m7
from research.dataset import ft8_mix as m8
from research.dataset.audit_fixes import dropped_copies
from research.dataset.mix import DATA_DIR, SPLITS, test_copy_check

OLD_DIR = DATA_DIR / "mix"
SOURCES = {"ft9": ("chats",), "ft8": ("chats",), "ft7": ("words", "chats", "answers")}
OUT_DIR = DATA_DIR / "mix9"
SAMPLE = {"train": 2000, "validation": 280}  # old ft6 lines, the forced ones included
OWN_SAMPLE = {"ft8": {"train": 150, "validation": 20}, "ft7": {"train": 100, "validation": 20}}
CLARIFY_FORCED = {"train": 60, "validation": 8}
GENDERED_EACH = {"train": 30, "validation": 5}
BRAND_FORCED = {"train": 120, "validation": 16}
SEED = "fyp-dataset/mix-ft9"
# spec -> (builder, argument, period) of the why it now answers, from the total just before it
RELABEL = {"b5-talk-t-130": ("bycat", "", "lm"),  # after last month's whole total
           "b5-talk-t-131": ("whyspent", "shop:Medco", "tw"),  # after Medco this week
           "b5-talk-t-126": ("whyspent", "croissant", "tm")}  # after croissant this month
_BRAND_FILTER = re.compile(r"\bbrand\s*(=|IN\b)")


class LeakError(ValueError):
    pass


def relabelled(row: dict) -> dict | None:
    """One of the three old reactions, answered with its why query (the user's own data), or None for any other row."""
    spec = row["labels"].get("spec")
    if spec not in RELABEL:
        return None
    from research.dataset import ft6_chats as c  # noqa: PLC0415
    from research.dataset import ft6_words as w  # noqa: PLC0415
    from research.dataset import ft8_chats  # noqa: F401, PLC0415  (ft7's builders, whyspent among them)

    builder, arg, period = RELABEL[spec]
    data = w.user_data(row["labels"]["user"])
    sql = c.BUILDERS[builder](arg, c.period_sql(period, data.today), "", data)
    messages = [*row["messages"][:-1], {**row["messages"][-1], "content": sql}]
    return {"messages": messages, "labels": {**row["labels"], "kind": "sql", "why_relabelled": True}}


def is_brand_filter(row: dict) -> bool:
    return bool(_BRAND_FILTER.search(row["messages"][-1]["content"]))


def _read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as lines:
        return [json.loads(line) for line in lines if line.strip()]


def build(old_dir: Path = OLD_DIR, data_dir: Path = DATA_DIR, out_dir: Path = OUT_DIR, sizes: dict | None = None,
          own: dict | None = None, blind: Path = m7.BLIND) -> dict:  # fmt: skip
    from research.dataset.ft6_words import test_questions

    sizes, own = SAMPLE if sizes is None else sizes, OWN_SAMPLE if own is None else own
    blind_files = m7.BLIND_FILES
    m7.BLIND_FILES = m8.BLIND_FILES
    try:
        copied = test_copy_check([*test_questions(), *m7.blind_questions(blind)])
    finally:
        m7.BLIND_FILES = blind_files
    report, splits = {}, {}
    for split in SPLITS:
        old = _read(old_dir / f"{split}.jsonl")
        leaking = m7.leaks(old, copied)
        old = [row for row in old if str(row["labels"].get("spec")) not in leaking]
        fixed = {id(row): new for row in old if (new := m7.retargeted_where(row) or relabelled(row)) is not None}
        rng = random.Random(f"{SEED}/{split}/brand")
        brands = [row for row in old if is_brand_filter(row) and id(row) not in fixed]
        rng.shuffle(brands)
        must = [row for row in old if id(row) in fixed]
        for extra in (m8.clarify_sample(old, CLARIFY_FORCED[split], f"{SEED}/{split}/clarify"),
                      m8.gendered_sample(old, GENDERED_EACH[split], f"{SEED}/{split}/gender"),
                      brands[:BRAND_FORCED[split]]):  # fmt: skip
            taken = {id(row) for row in must}
            must += [row for row in extra if id(row) not in taken]
        chosen = m7.sample(old, sizes[split], must, f"{SEED}/{split}")
        chosen = [fixed.get(id(row), row) for row in chosen]
        rows = []
        for source, names in SOURCES.items():
            lines = [row | {"labels": {**row["labels"], "source": f"{source}/{name}"}}
                     for name in names for row in _read(data_dir / source / f"{name}_{split}.jsonl")]  # fmt: skip
            rows += lines if source == "ft9" else m7.sample(lines, own[source][split], [], f"{SEED}/{split}/{source}")
        rows = dropped_copies([m8.fix_ask_back(m7.brand_row(row)) for row in [*rows, *chosen]])
        random.Random(f"{SEED}/{split}/order").shuffle(rows)
        splits[split] = rows
        source = Counter(str(r["labels"].get("source", "ft6")).split("/")[0] for r in rows)
        report[split] = {"lines": len(rows), **{s: source[s] for s in ("ft9", "ft8", "ft7", "ft6")},
                         "why relabelled": sum(bool(r["labels"].get("why_relabelled")) for r in rows),
                         "brand filter share": round(sum(is_brand_filter(r) for r in rows) / len(rows), 3),
                         "CLARIFY share": round(sum(m8.is_clarify(r) for r in rows) / len(rows), 3),
                         "REPLY share": round(sum(r["messages"][-1]["content"].startswith("REPLY") for r in rows) / len(rows), 3),
                         "where fixed": sum(bool(r["labels"].get("where_fixed")) for r in rows),
                         "old leaking left out": len(leaking),
                         "old kinds x templates": len({m7.stratum(r) for r in chosen}),
                         "of": len({m7.stratum(r) for r in old})}  # fmt: skip
    found = {spec: problems for rows in splits.values() for spec, problems in m7.leaks(rows, copied).items()}
    if found:
        raise LeakError("; ".join(f"{spec}: {', '.join(problems)}" for spec, problems in sorted(found.items())))
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in splits.items():
        (out_dir / f"{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                encoding="utf-8")  # fmt: skip
    report["blind tests checked"] = sorted(name for name in m8.BLIND_FILES if (blind / name).exists())
    return report


def main() -> int:
    try:
        report = build()
    except LeakError as exc:
        print("REFUSED, the mix leaks:", *str(exc).split("; "), sep="\n  ")
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
