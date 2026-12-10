"""Re-render the "Column totals:" line of answer-step training prompts with the app's own column_totals (2026-12-08,
E1: a result split by month, week or year gets each period's total and the difference, never a sum across periods).

    python -m research.dataset.answer_totals data/mix10_plain   # report: lines changed, and answers to redraft

The prompt already holds the result ("Result columns:" and "Row:" lines), so the totals are recomputed from it with the
same function the app calls (app.domain.assistant.answer.column_totals). Training and the app cannot drift apart.

Limitation: the rows are shown rounded to the cent, so a total recomputed from them can differ by a cent from the
app's, which sums the exact values. Within one training line this is consistent: the answer's numbers must be in
that line's own prompt.
"""

import json
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

from app.domain.assistant import answer as app_answers
from app.domain.assistant.prompt import _shown

_NUMBER = re.compile(r"^-?\d+(\.\d+)?$")


def _value(cell: str) -> object:
    cell = cell.strip()
    if cell == "null":
        return None
    if _NUMBER.match(cell):
        try:
            return Decimal(cell)
        except InvalidOperation:
            return cell
    return cell


def rerender(prompt: str) -> str:
    """The prompt with its "Column totals:" line recomputed (added, changed or removed); unchanged if it has no result."""
    lines = prompt.split("\n")
    head = next((i for i, line in enumerate(lines) if line.startswith("Result columns: ")), None)
    if head is None:
        return prompt
    columns = [c.strip() for c in lines[head][len("Result columns: "):].split(" | ")]
    row_at = [i for i, line in enumerate(lines) if line.startswith("Row: ")]
    rows = [tuple(_value(cell) for cell in lines[i][len("Row: "):].split(" | ")) for i in row_at]
    if not app_answers.splits_by_period(columns, rows):
        return prompt  # E1 changed only period splits; other totals stay as rendered from the exact values
    totals = {name: total for name, total in app_answers.column_totals(columns, rows).items()
              if app_answers.is_usd_total(name)}  # what the app shows the answer step (assistant_service)  # fmt: skip
    lines = [line for line in lines if not line.startswith("Column totals: ")]
    if totals:
        at = (row_at[-1] if row_at else head) + 1
        lines.insert(at, "Column totals: " + ", ".join(f"{name} = {_shown(total)}" for name, total in totals.items()))
    return "\n".join(lines)


def without_totals_that_do_not_add_up(prompt: str) -> str:
    """The prompt with the totals the app no longer gives (answer.adds_up: prices and average receipts, 2026-12-10)
    taken out of its "Column totals:" line; the other totals keep their values as rendered. Lines recorded from the
    app before that change had them too, so every answer prompt goes through this."""
    lines = prompt.split("\n")
    at = next((i for i, line in enumerate(lines) if line.startswith("Column totals: ")), None)
    if at is None:
        return prompt
    totals = lines[at][len("Column totals: "):].split(", ")
    kept = [total for total in totals if app_answers.adds_up(total.split(" = ", 1)[0])]
    if len(kept) == len(totals):
        return prompt
    if kept:
        lines[at] = "Column totals: " + ", ".join(kept)
    else:
        del lines[at]
    return "\n".join(lines)


def report(mix: Path) -> dict:
    changed, redraft, total = [], [], 0
    for split in ("train", "validation"):
        for number, line in enumerate((mix / f"{split}.jsonl").open(encoding="utf-8"), 1):
            data = json.loads(line)
            prompt = data["messages"][0]["content"]
            if prompt.startswith("You answer questions"):
                continue  # the SQL step has no result
            total += 1
            new = rerender(prompt)
            if new == prompt:
                continue
            target = data["messages"][-1]["content"]
            changed.append({"split": split, "line": number, "spec": data["labels"].get("spec")})
            numbers = {n.replace(",", "") for n in re.findall(r"(?<![A-Za-z0-9.,])\d[\d,]*(?:\.\d+)?(?![A-Za-z0-9])", target)}
            missing = sorted(n for n in numbers if n not in new.replace(",", ""))
            if missing:
                question = re.findall(r"^Question: (.*)$", prompt, re.M)
                redraft.append({**changed[-1], "question": question[-1] if question else "", "answer": target,
                                "numbers_no_longer_given": missing})  # fmt: skip
    return {"answer_lines": total, "changed": len(changed), "to_redraft": redraft}


if __name__ == "__main__":
    result = report(Path(sys.argv[1]))
    print(json.dumps(result, ensure_ascii=False, indent=1))
