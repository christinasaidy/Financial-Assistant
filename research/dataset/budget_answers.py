"""Old answers to a category's spending this month whose query now reads the budget (her yes of 2026-12-11: a spending
question on a category with a budget this month gets the budget answer, audit_sql_fixes.as_budget). Each answer line
keeps its own prompt (day, gender, question, history) with the result block the app gives today (limit, spent,
remaining), and is redrafted for her review. As usd_answers, whose steps it reuses.

    python -m research.dataset.budget_answers --inputs   # data/mix12_plain -> raw/budget_answers/answer_inputs.json
    python -m research.dataset.budget_answers --check    # each draft in raw/budget_answers/answers.json through the app
"""

import argparse
import json
import sys
from pathlib import Path

from research.dataset import build, usd_answers

RAW = build.RAW_DIR / "budget_answers"
INPUTS, WRITTEN = RAW / "answer_inputs.json", RAW / "answers.json"
SPENT_COLUMNS = "Result columns: currency | total_spent | total_spent_usd"

# Her review of reports/budget_answers_review.md: until then the old lines stay as they are.
REVIEWED_BY_HER = True  # she reviewed them in reports/ft13_budgets_review.md: no edits (2026-12-11)


def stale_lines(mix: Path = usd_answers.MIX) -> list[dict]:
    """The answer lines with a category's spending rows whose query line (same user, same question) now reads the
    budget, with the user's budgets as the mix gives them."""
    from research.dataset.audit_sql_fixes import as_budget  # noqa: PLC0415
    from research.dataset.budgets_subs import budget_categories  # noqa: PLC0415

    queries, answers = {}, []
    for split in ("train", "validation"):
        for line in (mix / f"{split}.jsonl").open(encoding="utf-8"):
            row = json.loads(line)
            prompt, target, labels = row["messages"][0]["content"], row["messages"][-1]["content"], row["labels"]
            question = usd_answers._question(prompt)
            if usd_answers.is_query_step(prompt):
                new = as_budget(target, frozenset(budget_categories(labels["user"])))
                if new != target:
                    queries[(labels["user"], question)] = (new, labels)
            elif SPENT_COLUMNS in prompt:
                answers.append((split, row, question))
    out = []
    for split, row, question in answers:
        labels = row["labels"]
        found = queries.get((labels.get("user"), question))
        if found is None:
            continue
        out.append({"split": split, "spec": labels.get("spec"), "user": labels["user"], "gender": labels["gender"],
                    "question": question, "answer": row["messages"][-1]["content"], "prompt": row["messages"][0]["content"],
                    "sql": found[0], "sql_swap": found[1].get("shop_swap") or {},
                    "shop_swap": labels.get("shop_swap") or {}})  # fmt: skip
    return out


def replacements() -> dict[tuple[str, str, str, str], tuple[str, str]]:
    """(split, spec, question, old answer) -> (new prompt, answer) for the mix, once she has reviewed them."""
    if not INPUTS.exists() or not REVIEWED_BY_HER:
        return {}
    drafts = json.loads(WRITTEN.read_text(encoding="utf-8"))
    return {(x["split"], x["spec"], x["question"], x["answer"]): (x["new_prompt"], drafts[usd_answers.key(x)])
            for x in json.loads(INPUTS.read_text(encoding="utf-8"))}  # fmt: skip


def inputs() -> int:
    lines = usd_answers.run(stale_lines())
    if failed := [f"{x['spec']} {x['question']!r}: {x['failed']}" for x in lines if x.get("failed")]:
        raise SystemExit("the app gave no result for:\n  " + "\n  ".join(failed))
    RAW.mkdir(parents=True, exist_ok=True)
    INPUTS.write_text(json.dumps([{k: v for k, v in x.items() if k not in ("shown", "sent_back")} for x in lines],
                                 ensure_ascii=False, indent=1), encoding="utf-8")
    return len(lines)


def check() -> dict:
    """As usd_answers.check, on these lines."""
    saved = usd_answers.INPUTS, usd_answers.WRITTEN
    usd_answers.INPUTS, usd_answers.WRITTEN = INPUTS, WRITTEN
    try:
        return usd_answers.check()
    finally:
        usd_answers.INPUTS, usd_answers.WRITTEN = saved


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
