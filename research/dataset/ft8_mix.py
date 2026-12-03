"""The fine-tune 8 mix: a continuation of ft7 (one epoch from the ft7 adapter). It holds every ft8 line she reviewed
(data/ft8: chats), a seeded sample of ft7's own lines (data/ft7) so ft7's lessons stay, and a fresh seeded sample of
the ft6 mix (data/mix, with ft7_mix's two fixes: every shop for "where", the brand on line lists), spread over every
kind as ft7_mix does.

    python -m research.dataset.ft8_mix     # -> data/mix8/{train,validation}.jsonl, or refuses with what leaks

Asking back weighs more than in ft7 (the exam's not-in-the-list and one-name-two-things sections fell by 29 and 24
from ft6 to ft7; ft7's new lines held 3 questions back in 402): CLARIFY_FORCED old CLARIFY lines are in the sample on
top of their usual share (8% of the ft6 mix), drawn from every CLARIFY template.

Her ask-back wording (2026-12-03, "there is no such thing as ma l2it fatoura 3an X"): the 295 old lines (and 234 chat
histories) that say "ma edert le2e fatoura 3an X" take her forms instead ("fatoura fiha / fiya X", "fatourit X",
"fatoura khasa bl X"), seeded per line, in the reply and in the earlier turns the prompt shows (fix_ask_back).

Old replies in each gender's form are forced in, GENDERED_EACH of each, every "ntebeh / ntebhe" among them: ft6's mix
held 120 in a woman's form and ft6 gave the woman's form on the tweets' first try 193 times in 200; ft7's mix held 29
and ft7 fell to 171 (mostly "ntebeh" to a woman). Both forms, so the man's does not lose in turn.

Refused before anything is written if a question copies a test question (every repo test set, the ft6 exam and the
held-out tests in fyp_blind, her ft7 chat included when they are on this machine), or a line names one of the 40
items kept out for the unseen-item test.
"""

import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from research.dataset import ft7_mix as m7
from research.dataset.audit_fixes import dropped_copies
from research.dataset.mix import DATA_DIR, SPLITS, test_copy_check

OLD_DIR = DATA_DIR / "mix"  # the ft6 mix, as trained
FT7_DIR = DATA_DIR / "ft7"
FT7_SOURCES = ("words", "chats", "answers")
NEW_DIR = DATA_DIR / "ft8"
NEW_SOURCES = ("chats",)
OUT_DIR = DATA_DIR / "mix8"
SAMPLE = {"train": 2200, "validation": 300}  # old ft6 lines, CLARIFY_FORCED included
CLARIFY_FORCED = {"train": 120, "validation": 16}  # about 13.5% CLARIFY in all (ft7 mix: 7.8%, ft6 mix: 8.2%)
FT7_SAMPLE = {"train": 200, "validation": 40}
SEED = "fyp-dataset/mix-ft8"
BLIND_FILES = (*m7.BLIND_FILES, "held_out_d.json")  # her ft7 chat (2026-12-03)


class LeakError(ValueError):
    pass


_OLD_ASK_BACK = re.compile(r"\b(ma edert le2e|ma la2ayt|ma l2it) fatoura (?:3an|aan) (el |l )?", re.IGNORECASE)
HER_OPENINGS = ("{verb} fatoura fiha ", "{verb} fatoura fiya ", "{verb} fatourit ", "{verb} fatoura khasa bl ")


def fix_ask_back(row: dict) -> dict:
    """ "ma edert le2e fatoura 3an X" -> one of her forms (one per line, seeded by its spec); an X with an article takes
    "fiha / fiya", as "fatourit el X" and "khasa bl el X" are not said."""
    text = "\n".join(m["content"] for m in row["messages"])
    if not _OLD_ASK_BACK.search(text):
        return row
    pick = random.Random(f"{SEED}/ask-back/{row['labels'].get('spec')}").randrange(len(HER_OPENINGS))

    def her(m: re.Match) -> str:
        opening = HER_OPENINGS[pick if not m.group(2) else pick % 2]
        return opening.format(verb=m.group(1)) + (m.group(2) or "")

    messages = [{**msg, "content": _OLD_ASK_BACK.sub(her, msg["content"])} for msg in row["messages"]]
    return {"messages": messages, "labels": {**row["labels"], "ask_back_wording": True}}


# The gendered words of the replies (genders.py), to keep both forms in the sample (see the module's docstring).
_WOMAN_FORM = re.compile(r"(?<![\w])(ntebhe|3endik|masarifik|masroufik|kifik|ente|baddik|badik|se3dik|fiki|azdik|2asdik|"
                         r"ta3rfe|tshoufe)(?![\w])", re.IGNORECASE)
_WARNING = re.compile(r"(?<![\w])(ntebeh|ntebhe)(?![\w])")


_MAN_FORM = re.compile(r"(?<![\w])(ntebeh|3endak|masarifak|masroufak|kifak|enta|baddak|badak|se3dak|fik|azdak|2asdak|"
                       r"ta3ref|tshuf)(?![\w])", re.IGNORECASE)
GENDERED_EACH = {"train": 50, "validation": 8}  # old replies in each form forced in (both forms, so neither wins)


def gender_form(row: dict) -> str | None:
    """ "woman" / "man" for an old reply written in that form, else None."""
    reply = row["messages"][-1]["content"]
    if not reply.startswith("REPLY"):
        return None
    return "woman" if _WOMAN_FORM.search(reply) else "man" if _MAN_FORM.search(reply) else None


def keeps_gender(row: dict) -> bool:
    """An old reply in a gendered form (or a ntebeh / ntebhe one)."""
    return gender_form(row) is not None


def gendered_sample(rows: list[dict], each: int, seed: str) -> list[dict]:
    """Every ntebeh / ntebhe reply, then old replies of each form up to `each` per form (seeded)."""
    rng = random.Random(seed)
    picked = [r for r in rows if _WARNING.search(r["messages"][-1]["content"]) and keeps_gender(r)]
    for form in ("woman", "man"):
        pool = [r for r in rows if gender_form(r) == form and r not in picked]
        rng.shuffle(pool)
        picked += pool[:max(0, each - sum(gender_form(r) == form for r in picked))]
    return picked


def is_clarify(row: dict) -> bool:
    return row["messages"][-1]["content"].startswith("CLARIFY")


def clarify_sample(rows: list[dict], size: int, seed: str) -> list[dict]:
    """`size` CLARIFY lines, one of every CLARIFY template first, the rest at random (seeded)."""
    by_template: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        if is_clarify(row):
            by_template[str(row["labels"].get("template"))].append(row)
    rng = random.Random(seed)
    firsts, rest = [], []
    for template in sorted(by_template):
        group = by_template[template]
        rng.shuffle(group)
        firsts.append(group[0])
        rest += group[1:]
    rng.shuffle(rest)
    return (firsts + rest)[:size]


def _read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as lines:
        return [json.loads(line) for line in lines if line.strip()]


def build(old_dir: Path = OLD_DIR, ft7_dir: Path = FT7_DIR, new_dir: Path = NEW_DIR, out_dir: Path = OUT_DIR,
          sizes: dict | None = None, forced: dict | None = None, ft7_sizes: dict | None = None,
          blind: Path = m7.BLIND) -> dict:  # fmt: skip
    from research.dataset.ft6_words import test_questions

    sizes, forced = SAMPLE if sizes is None else sizes, CLARIFY_FORCED if forced is None else forced
    ft7_sizes = FT7_SAMPLE if ft7_sizes is None else ft7_sizes
    blind_files = m7.BLIND_FILES
    m7.BLIND_FILES = BLIND_FILES
    try:
        copied = test_copy_check([*test_questions(), *m7.blind_questions(blind)])
    finally:
        m7.BLIND_FILES = blind_files
    report, splits = {}, {}
    for split in SPLITS:
        old = _read(old_dir / f"{split}.jsonl")
        leaking = m7.leaks(old, copied)
        old = [row for row in old if str(row["labels"].get("spec")) not in leaking]
        fixed = {id(row): new for row in old if (new := m7.retargeted_where(row)) is not None}
        clarify = clarify_sample(old, forced[split], f"{SEED}/{split}/clarify")
        gendered = [row for row in gendered_sample(old, GENDERED_EACH[split], f"{SEED}/{split}/gender") if id(row) not in fixed]
        must = [row for row in old if id(row) in fixed] + [row for row in clarify if id(row) not in fixed] + gendered
        chosen = m7.sample(old, sizes[split], must, f"{SEED}/{split}")
        chosen = [fixed.get(id(row), row) for row in chosen]
        ft7 = [row | {"labels": {**row["labels"], "source": f"ft7/{name}"}}
               for name in FT7_SOURCES for row in _read(ft7_dir / f"{name}_{split}.jsonl")]  # fmt: skip
        ft7 = m7.sample(ft7, ft7_sizes[split], [], f"{SEED}/{split}/ft7")
        new = [row | {"labels": {**row["labels"], "source": f"ft8/{name}"}}
               for name in NEW_SOURCES for row in _read(new_dir / f"{name}_{split}.jsonl")]  # fmt: skip
        rows = dropped_copies([fix_ask_back(m7.brand_row(row)) for row in [*new, *ft7, *chosen]])
        random.Random(f"{SEED}/{split}/order").shuffle(rows)
        splits[split] = rows
        source = Counter(str(r["labels"].get("source", "ft6")).split("/")[0] for r in rows)
        report[split] = {"lines": len(rows), "ft8": source["ft8"], "ft7": source["ft7"], "ft6": source["ft6"],
                         "ft6 CLARIFY": sum(is_clarify(r) for r in chosen), "where fixed": len(fixed),
                         "ft6 replies in a woman's form or ntebeh": sum(keeps_gender(r) for r in chosen),
                         "old leaking left out": len(leaking),
                         "ask-back wording fixed": sum(bool(r["labels"].get("ask_back_wording")) for r in rows),
                         "CLARIFY share": round(sum(is_clarify(r) for r in rows) / len(rows), 3),
                         "kinds": dict(Counter(r["labels"]["kind"] for r in rows)),
                         "languages": dict(Counter(r["labels"]["language"] for r in rows)),
                         "old kinds x templates": len({m7.stratum(r) for r in chosen}),
                         "of": len({m7.stratum(r) for r in old})}  # fmt: skip
    found = {spec: problems for rows in splits.values() for spec, problems in m7.leaks(rows, copied).items()}
    if found:
        raise LeakError("; ".join(f"{spec}: {', '.join(problems)}" for spec, problems in sorted(found.items())))
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in splits.items():
        (out_dir / f"{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                encoding="utf-8")  # fmt: skip
    report["blind tests checked"] = sorted(name for name in BLIND_FILES if (blind / name).exists())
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
