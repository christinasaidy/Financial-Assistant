"""The fine-tune 7 mix: a continuation of ft6 (one epoch from the ft6 adapter), so it holds every ft7 line she reviewed
(data/ft7: words, chats, answers) and a seeded sample of the ft6 mix, spread over every kind, so ft6 forgets nothing.

    python -m research.dataset.ft7_mix     # -> data/mix7/{train,validation}.jsonl, or refuses with what leaks

The old lines are the ft6 mix as it was trained (data/mix), already rebuilt with today's prompt (checked 2026-12-03:
every sampled prompt equals build_prompt's), so they are taken as they are, with two fixes so old and new data agree:
- WHERE: "where did I buy it?" after a total for a period was answered with the latest shop only (LIMIT 1). Her pepsi
  chat (2026-12-01) and ft7's everyshop chats: it lists every shop of that period with how many times. Only a question
  that says "last time / ekher marra" (or follows a last-time question) keeps the latest shop. Every retargeted line is
  in the sample, with the earlier turn's own filter (item and period).
- BRAND: a list of purchase lines (item_name in the SELECT, no GROUP BY) gets the brand after the item, as ft7's
  listbrand does (her chips chat: the answer could not say which chips). On the ft7 lines too, and in the SQL of the
  chat's earlier turns, so a chat never shows the old shape. The rows are the same; the exam's scorer ignores extra
  columns (research/evaluation/scoring.py).
Answer lines (the answer step's own prompt) are kept as written.

Refused before anything is written if a question copies a test question (every repo test set, and the ft6 exam in
fyp_blind when it is on this machine), or a line names one of the 40 items kept out for the unseen-item test.
"""

import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from research.dataset.audit_fixes import dropped_copies
from research.dataset.mix import DATA_DIR, SPLITS, test_copy_check

OLD_DIR = DATA_DIR / "mix"  # the ft6 mix, as trained
NEW_DIR = DATA_DIR / "ft7"
NEW_SOURCES = ("words", "chats", "answers")
OUT_DIR = DATA_DIR / "mix7"
SAMPLE = {"train": 3000, "validation": 400}  # old lines (her plan: about 3,000, 2026-12-02)
SEED = "fyp-dataset/mix-ft7"
BLIND = Path(__file__).resolve().parents[3] / "fyp_blind"  # the ft6 exam, kept outside the repo
BLIND_FILES = ("held_out.json", "held_out_b.json", "held_out_c.json", "items_exam/exam/exam_ft6.jsonl")

LATEST_SHOP = re.compile(r"^SELECT receipt_date, vendor FROM purchases WHERE (item_name = '[^']+') "
                         r"ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1$")
# "the last one", "ekher marra", "e5er mara", "recently": the question asks for the latest purchase
ONE_TIME = re.compile(r"\b(last|latest|recent(ly)?|ekher|e5er|akher|a5er|2akher)\b", re.IGNORECASE)
_HISTORY_REPLY = re.compile(r"^(Reply: )(SELECT .*)$", re.MULTILINE)
_SELECT_LIST = re.compile(r"^SELECT (.*?) FROM ", re.DOTALL)


class LeakError(ValueError):
    pass


# --- the two fixes ---


def _earlier_filter(sql: str) -> str | None:
    """The WHERE filter of an earlier item total (SUM ... GROUP BY currency), or None for any other earlier turn."""
    if "LIMIT" in sql or "SUM(" not in sql or not sql.endswith("GROUP BY currency") or " FROM purchases WHERE " not in sql:
        return None
    return sql.split(" WHERE ", 1)[1].rsplit(" GROUP BY ", 1)[0]


def where_target(question: str, gold: str, earlier: tuple) -> str | None:
    """Every shop of the earlier total's period for a "where" question whose gold is the latest shop only, when
    the question does not ask for the last time; else None (the gold stays). An earlier last-time question is not a
    total (its SQL has LIMIT 1), so it keeps the latest shop; its words are not checked, as "ekher shaher" or "the last
    2 months" there name the period."""
    match = LATEST_SHOP.match(gold)
    if not match or not earlier or ONE_TIME.search(question):
        return None
    condition = _earlier_filter(earlier[-1].reply)
    if condition is None or not condition.startswith(match.group(1)):
        return None
    return (f"SELECT vendor, COUNT(DISTINCT receipt_id) AS times FROM purchases WHERE {condition} "
            "GROUP BY vendor ORDER BY times DESC, vendor")


def retargeted_where(row: dict) -> dict | None:
    from research.dataset.rerender import UnreadablePrompt, read_prompt

    if row["labels"]["kind"] == "answer":
        return None
    try:
        parts = read_prompt(row["messages"][0]["content"])
    except UnreadablePrompt:
        return None
    target = where_target(parts.question, row["messages"][1]["content"], parts.history)
    if target is None:
        return None
    return {**row, "messages": [row["messages"][0], {**row["messages"][1], "content": target}, *row["messages"][2:]],
            "labels": {**row["labels"], "where_fixed": "every shop of the period (ft7 mix)"}}


def with_brand(sql: str) -> str:
    """A list of purchase lines with the brand after the item; any other query as it is."""
    match = _SELECT_LIST.match(sql)
    if not match or "GROUP BY" in sql or "brand" in match.group(1) or " FROM purchases" not in sql:
        return sql
    columns = [c.strip() for c in match.group(1).split(",")]
    if "item_name" not in columns:
        return sql
    columns.insert(columns.index("item_name") + 1, "brand")
    return "SELECT " + ", ".join(columns) + sql[match.end(1):]


def brand_row(row: dict) -> dict:
    """The row's gold and its earlier turns' SQL with the brand column (answer lines untouched)."""
    if row["labels"]["kind"] == "answer":
        return row
    prompt, gold = row["messages"][0]["content"], row["messages"][1]["content"]
    new_prompt = _HISTORY_REPLY.sub(lambda m: m.group(1) + with_brand(m.group(2)), prompt)
    new_gold = with_brand(gold) if gold.startswith("SELECT") else gold
    if (new_prompt, new_gold) == (prompt, gold):
        return row
    return {**row, "messages": [{**row["messages"][0], "content": new_prompt},
                                {**row["messages"][1], "content": new_gold}, *row["messages"][2:]],
            "labels": {**row["labels"], "brand_column": True}}  # fmt: skip


# --- the sample ---


def stratum(row: dict) -> tuple[str, str]:
    return row["labels"]["kind"], str(row["labels"].get("template"))


def sample(rows: list[dict], size: int, forced: list[dict], seed: str) -> list[dict]:
    """`forced` plus a seeded sample of the other rows: one of every (kind, template) first, the rest by each one's
    share of the rows (largest remainder)."""
    taken = {id(r) for r in forced}
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        if id(row) not in taken:
            groups[stratum(row)].append(row)
    for key, group in groups.items():
        random.Random(f"{seed}/{key}").shuffle(group)
    room = max(0, size - len(forced))
    keys = sorted(groups)
    want = {k: 1 for k in keys} if room >= len(keys) else dict.fromkeys(random.Random(seed).sample(keys, room), 1)
    left = room - sum(want.values())
    total = sum(len(groups[k]) - want.get(k, 0) for k in keys)
    if left > 0 and total:
        shares = {k: left * (len(groups[k]) - want.get(k, 0)) / total for k in keys}
        for k in keys:
            want[k] = want.get(k, 0) + int(shares[k])
        for k in sorted(keys, key=lambda k: shares[k] - int(shares[k]), reverse=True)[:room - sum(want.values())]:
            want[k] += 1
    return list(forced) + [row for k in keys for row in groups[k][:want.get(k, 0)]]


# --- the leak checks ---


def blind_questions(blind: Path = BLIND) -> list[str]:
    """Every question of the ft6 exam (fyp_blind), or [] when it is not on this machine."""
    found: list[str] = []

    def walk(value) -> None:
        if isinstance(value, dict):
            for key, inner in value.items():
                if key == "question" and isinstance(inner, str):
                    found.append(inner)
                else:
                    walk(inner)
        elif isinstance(value, list):
            for inner in value:
                walk(inner)

    for name in BLIND_FILES:
        path = blind / name
        if not path.exists():
            continue
        if path.suffix == ".jsonl":
            with path.open(encoding="utf-8") as lines:
                found += [json.loads(line).get("question", "") for line in lines if line.strip()]
        else:
            walk(json.loads(path.read_text(encoding="utf-8")))
    return [q for q in dict.fromkeys(found) if q.strip()]


def held_out_names(row: dict) -> list[str]:
    """The kept-out items (item_names.HELD_OUT_ITEMS) the gold or the earlier turns' SQL name."""
    from research.dataset.item_names import HELD_OUT_ITEMS

    sql = "\n".join([row["messages"][1]["content"], *(m.group(2) for m in _HISTORY_REPLY.finditer(row["messages"][0]["content"]))])
    named = set(re.findall(r"'([^']+)'", sql))
    return sorted(named & HELD_OUT_ITEMS)


_QUESTIONS = re.compile(r"^Question: (.*)$", re.MULTILINE)


def leaks(rows: list[dict], copied) -> dict[str, list[str]]:
    """spec -> what leaks: a question (the earlier turns' too) that copies a test question, or a kept-out item.
    Answer lines are checked on their question only."""
    found: dict[str, list[str]] = {}
    for row in rows:
        spec = str(row["labels"].get("spec"))
        problems = [f"copies a test question: {q!r}" for q in _QUESTIONS.findall(row["messages"][0]["content"]) if copied(q)]
        if row["labels"]["kind"] != "answer":
            problems += [f"names a kept-out item: {name!r}" for name in held_out_names(row)]
        if problems:
            found.setdefault(spec, []).extend(problems)
    return found


# --- the build ---


def _read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as lines:
        return [json.loads(line) for line in lines if line.strip()]


def build(old_dir: Path = OLD_DIR, new_dir: Path = NEW_DIR, out_dir: Path = OUT_DIR, sizes: dict | None = None,
          blind: Path = BLIND) -> dict:
    from research.dataset.ft6_words import test_questions

    sizes = SAMPLE if sizes is None else sizes
    copied = test_copy_check([*test_questions(), *blind_questions(blind)])
    report, splits = {}, {}
    for split in SPLITS:
        old = _read(old_dir / f"{split}.jsonl")
        # ft6 trained on 10 lines whose question is an exam question too (short ones: "jebet khebez hal shaher?",
        # found 2026-12-03); they stay out of the sample. A ft7 line that leaks refuses the mix (below).
        leaking = leaks(old, copied)
        old = [row for row in old if str(row["labels"].get("spec")) not in leaking]
        fixed = {id(row): new for row in old if (new := retargeted_where(row)) is not None}
        chosen = sample(old, sizes[split], [row for row in old if id(row) in fixed], f"{SEED}/{split}")
        chosen = [fixed.get(id(row), row) for row in chosen]
        new = [row | {"labels": {**row["labels"], "source": f"ft7/{name}"}}
               for name in NEW_SOURCES for row in _read(new_dir / f"{name}_{split}.jsonl")]  # fmt: skip
        rows = dropped_copies([brand_row(row) for row in [*new, *chosen]])
        random.Random(f"{SEED}/{split}/order").shuffle(rows)
        splits[split] = rows
        report[split] = {"lines": len(rows), "ft7": sum(str(r["labels"].get("source", "")).startswith("ft7/") for r in rows),
                         "old": len(chosen), "where fixed": len(fixed), "old leaking left out": len(leaking),
                         "brand column": sum(bool(r["labels"].get("brand_column")) for r in rows),
                         "kinds": dict(Counter(r["labels"]["kind"] for r in rows)),
                         "languages": dict(Counter(r["labels"]["language"] for r in rows)),
                         "old kinds x templates": len({stratum(r) for r in chosen}),
                         "of": len({stratum(r) for r in old})}  # fmt: skip
    found = {spec: problems for rows in splits.values() for spec, problems in leaks(rows, copied).items()}
    if found:
        raise LeakError("; ".join(f"{spec}: {', '.join(problems)}" for spec, problems in sorted(found.items())))
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in splits.items():
        (out_dir / f"{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                encoding="utf-8")  # fmt: skip
    report["blind exam checked"] = bool(blind_questions(blind))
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
