"""Old "why so much" answers whose query now gives the lines, receipts and total for all of them (her app test of ft12,
2026-12-10; audit_sql_fixes.why_counts). The mix's 25 such answer lines (17 train, 8 validation) were written from rows whose only count was
COUNT(*) OVER () AS times, the lines in all, so they say "6 osas" or "9 marrat" from lines and add up the lines shown
as if they were the whole. Each line keeps its own prompt (day, gender, question, history) with the result block the
app gives today, and is redrafted from its approved wording, for her review. The steps are usd_answers' (run, check).

    python -m research.dataset.why_answers --inputs   # data/mix12_plain -> raw/why_answers/answer_inputs.json
    python -m research.dataset.why_answers --check    # each draft in raw/why_answers/answers.json through the app
"""

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from research.dataset import build
from research.dataset import usd_answers as u
from research.dataset.audit_sql_fixes import why_counts

RAW = build.RAW_DIR / "why_answers"
INPUTS, WRITTEN = RAW / "answer_inputs.json", RAW / "answers.json"
_OLD_COLUMNS = re.compile(r"^Result columns: .*\bline_total_usd \| times$", re.M)

REVIEWED_BY_HER = False


def stale_lines(mix: Path = u.MIX) -> list[dict]:
    """The answer lines on the old "why" rows (their columns end in line_total_usd | times), each with its query line's
    SQL (same spec and question) as the app's rule gives it now."""
    queries, answers = defaultdict(list), []
    for split in ("train", "validation"):
        for line in (mix / f"{split}.jsonl").open(encoding="utf-8"):
            row = json.loads(line)
            prompt, target, labels = row["messages"][0]["content"], row["messages"][-1]["content"], row["labels"]
            if u.is_query_step(prompt):
                if "COUNT(*) OVER () AS times" in target or "AS lines_in_all" in target:
                    queries[(labels.get("spec"), u._question(prompt))].append((target, labels))
            elif _OLD_COLUMNS.search(prompt):
                answers.append((split, row))
    out = []
    for split, row in answers:
        prompt, labels = row["messages"][0]["content"], row["labels"]
        # its query line: the one the answer batch names (source_spec; ft11 answers name "<id>-answer" for the chat line "ft6-ch-<id>"), else the same spec
        question, spec = u._question(prompt), labels.get("spec") or ""
        own = next((queries[(s, question)] for s in (labels.get("source_spec"), "ft6-ch-" + spec.removesuffix("-answer"), spec)
                    if (s, question) in queries), None)  # fmt: skip
        if not own:  # the question in another gender's form ("defe3" / "def3a"): the spec alone, if its query is one
            named = [q for (s, _), found in queries.items() for q in found
                     if s in (labels.get("source_spec"), "ft6-ch-" + spec.removesuffix("-answer"))]  # fmt: skip
            own = named if named and len({sql for sql, _ in named}) == 1 else None
        if not own:
            raise SystemExit(f"{spec}: no why query for {question!r}")
        user = labels.get("user", own[0][1].get("user"))
        out.append({"split": split, "spec": labels.get("spec"), "user": user, "gender": labels["gender"],
                    "question": u._question(prompt), "answer": row["messages"][-1]["content"], "prompt": prompt,
                    "sql": why_counts(own[0][0]), "sql_swap": own[0][1].get("shop_swap") or {},
                    "shop_swap": labels.get("shop_swap") or {}})  # fmt: skip
    return out


def replacements() -> dict[tuple[str, str, str, str], tuple[str, str]]:
    """(split, spec, question, old answer) -> (new prompt, answer), once she has reviewed the redrafts."""
    if not (REVIEWED_BY_HER and INPUTS.exists()):
        return {}
    drafts = json.loads(WRITTEN.read_text(encoding="utf-8"))
    return {(x["split"], x["spec"], x["question"], x["answer"]): (x["new_prompt"], drafts[u.key(x)])
            for x in json.loads(INPUTS.read_text(encoding="utf-8"))}


def review_section() -> str:
    """Her before -> after of the approved "why" answers whose redraft changed (the others stay as written)."""
    drafts = json.loads(WRITTEN.read_text(encoding="utf-8"))
    changed = [(x, drafts[u.key(x)]) for x in json.loads(INPUTS.read_text(encoding="utf-8"))
               if drafts.get(u.key(x)) and drafts[u.key(x)] != x["answer"]]  # fmt: skip
    lines = ["", f"## \"Why so much\" answers she approved, redrafted for the new counts ({len(changed)}: before -> after)",
             "", "The query now also gives how many lines and receipts there were and their total; each answer adds them.",
             ""]  # fmt: skip
    for x, new in changed:
        lines += [f"- **{x['question']}** ({x['gender']})", f"  - before: {x['answer']}", f"  - after: {new}"]
    return "\n".join(lines) + "\n"


def inputs() -> int:
    lines = u.run(stale_lines())
    if failed := [f"{x['spec']} {x['question']!r}: {x['failed']}" for x in lines if x.get("failed")]:
        raise SystemExit("the app gave no result for:\n  " + "\n  ".join(failed))
    RAW.mkdir(parents=True, exist_ok=True)
    INPUTS.write_text(json.dumps([{k: v for k, v in x.items() if k not in ("shown", "sent_back")} for x in lines],
                                 ensure_ascii=False, indent=1), encoding="utf-8")
    return len(lines)


def check() -> dict:
    """usd_answers.check on these files."""
    saved = u.INPUTS, u.WRITTEN
    u.INPUTS, u.WRITTEN = INPUTS, WRITTEN
    try:
        return u.check()
    finally:
        u.INPUTS, u.WRITTEN = saved


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inputs", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    print(inputs() if args.inputs else check())
    return 0


if __name__ == "__main__":
    sys.exit(main())
