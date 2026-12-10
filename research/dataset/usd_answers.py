"""Old answers to a price comparison whose rows the app now gives in USD (her decision of 2026-12-10: prices set side by
side are compared in dollars, audit_sql_fixes.in_dollars). The mix's answer lines that compare shops, brands or years
were written from rows split by currency ("w hayda bel lira, ma ba3ref eza arkhas"); the app no longer sends such rows
for a comparison, and 80 of these answers say something that is now never true. Each line keeps its own prompt (day,
gender, question, history) with the result block the app gives today, and is redrafted from its approved wording, the
numbers changed, for her review. One item's own prices, histories and last prices keep the currency paid: not here.

    python -m research.dataset.usd_answers --inputs   # data/mix12_plain -> raw/usd_answers/answer_inputs.json
    python -m research.dataset.usd_answers --check    # each draft in raw/usd_answers/answers.json through the app
"""

import argparse
import json
import re
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_words as w

RAW = build.RAW_DIR / "usd_answers"
INPUTS, WRITTEN = RAW / "answer_inputs.json", RAW / "answers.json"
MIX = build.DATA_DIR / "mix12_plain"
USD_PRICE = "line_total_usd / quantity"
_QUESTION = re.compile(r"^Question: (.*)$", re.M)
_COLUMNS = re.compile(r"^Result columns: (.*)$", re.M)
_RESULT = ("Result columns: ", "Row: ", "Column totals: ", "Number of receipts used: ")


def _question(prompt: str) -> str | None:
    found = _QUESTION.findall(prompt)
    return found[-1] if found else None


def is_query_step(prompt: str) -> bool:
    return prompt.startswith("You answer") or "Result columns:" not in prompt


def stale_lines(mix: Path = MIX) -> list[dict]:
    """The answer lines whose rows split a comparison by currency while their query (the query line with the same
    spec and question, else the user's other query line of that spec) now gives the prices in USD. A comparison with
    no query line is one whose columns hold a shop, brand or year and no date. Rows that are empty are left: their
    answer says no price."""
    queries, by_spec, answers = defaultdict(list), defaultdict(list), []
    for split in ("train", "validation"):
        for line in (mix / f"{split}.jsonl").open(encoding="utf-8"):
            row = json.loads(line)
            prompt, target, labels = row["messages"][0]["content"], row["messages"][-1]["content"], row["labels"]
            if is_query_step(prompt):
                if target.startswith(("SELECT", "WITH")):
                    queries[(labels.get("spec"), _question(prompt))].append((target, labels))
                    by_spec[(labels.get("user"), labels.get("spec"))].append((target, labels))
                continue
            columns = _COLUMNS.search(prompt).group(1).split(" | ")
            if any("price" in c for c in columns) and "currency" in columns and "\nRow: " in prompt:
                answers.append((split, row, columns))
    out, by_result = [], {}
    for split, row, columns in answers:
        prompt, labels = row["messages"][0]["content"], row["labels"]
        own = queries.get((labels.get("spec"), _question(prompt)))
        if own and USD_PRICE not in own[0][0]:
            continue  # its query keeps the currency paid
        compares = any(c in columns for c in ("vendor", "brand", "year")) and not (
            "receipt_date" in columns or "month" in columns)
        if not own and not compares:
            continue
        found = own or [q for q in by_spec.get((labels.get("user"), labels.get("spec")), []) if USD_PRICE in q[0]]
        x = {"split": split, "spec": labels.get("spec"), "user": labels["user"], "gender": labels["gender"],
             "question": _question(prompt), "answer": row["messages"][-1]["content"], "prompt": prompt,
             "sql": found[0][0] if found else None,
             # the mix's shop names {seeded name: name in the line}: the query line's for its SQL, the answer
             # line's own for its question and rows (a query borrowed from another line can have other names)
             "sql_swap": (found[0][1].get("shop_swap") or {}) if found else None,
             "shop_swap": labels.get("shop_swap") or {}}
        out.append(x)
        if found:
            by_result.setdefault((x["user"], _result_text(prompt)), x)
    for x in out:
        if x["sql"] is None:
            # another wording of the same question, same user and same rows, has the query
            sibling = by_result.get((x["user"], _result_text(x["prompt"])))
            if sibling is None:
                raise SystemExit(f"{x['spec']}: no query in USD for {x['question']!r}")
            x["sql"], x["sql_swap"] = sibling["sql"], sibling["sql_swap"]
    return out


def _result_text(prompt: str) -> str:
    return "\n".join(line for line in prompt.split("\n") if line.startswith(("Today: ", "Period: ", *_RESULT)))


# Her review of reports/usd_answers_review.md: until then only the lines whose answer stays as it was (their rows were
# in dollars already, only the column names change) take their new prompt in the mix.
REVIEWED_BY_HER = True  # she reviewed reports/usd_answers_review.md: no edits (2026-12-10)


def replacements() -> dict[tuple[str, str, str, str], tuple[str, str]]:
    """(split, spec, question, old answer) -> (new prompt, answer) for the mix: every line whose answer is unchanged,
    and the redrafted ones once she has reviewed them."""
    if not INPUTS.exists():
        return {}
    drafts = json.loads(WRITTEN.read_text(encoding="utf-8"))
    out = {}
    for x in json.loads(INPUTS.read_text(encoding="utf-8")):
        answer = drafts[key(x)]
        if answer == x["answer"] or REVIEWED_BY_HER:
            out[(x["split"], x["spec"], x["question"], x["answer"])] = (x["new_prompt"], answer)
    return out


def result_block(prompt: str) -> list[str]:
    return [line for line in prompt.split("\n") if line.startswith(_RESULT)]


def with_result(prompt: str, block: list[str]) -> str:
    """The prompt with its result block (columns, rows, totals, receipts used) replaced; the rest stays as it is."""
    lines = prompt.split("\n")
    at = [i for i, line in enumerate(lines) if line.startswith(_RESULT)]
    return "\n".join([*lines[:at[0]], *block, *lines[at[-1] + 1:]])


def _named(text: str, names: dict) -> str:
    for old, new in names.items():
        text = text.replace(old, new)
    return text


def run(lines: list[dict], drafts: dict | None = None) -> list[dict]:
    """Each line's dollar query through the app with its user's data; the answer step's prompt gives the new result
    block. With `drafts`, each draft goes through the answer step too: the app must take it as written."""
    from app.domain.assistant.prompt import Gender  # noqa: PLC0415
    from research.dataset.ft10_budget_answers import Recorder  # noqa: PLC0415  (it loads the later chat batches, which rebind ft6_chats)
    from research.dataset.ft11_answers import Replayer  # noqa: PLC0415
    from research.dataset.users import remove_user, seed_user  # noqa: PLC0415

    by_user = defaultdict(list)
    for n, x in enumerate(lines):
        by_user[x["user"]].append((n, x))
    settings, out = build.load_settings(), [None] * len(lines)
    for number, mine in sorted(by_user.items()):
        data = w.user_data(number)
        model = Replayer() if drafts is not None else Recorder()
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, model, data.today, Path(storage))
            user_id = seed_user(services, data.user)
            try:
                for n, x in mine:
                    seeded = {shown: seed for seed, shown in x["shop_swap"].items()}
                    sql_seeded = {shown: seed for seed, shown in x["sql_swap"].items()}
                    # inside the SQL a name is a quoted literal: McDonald's is 'McDonald''s'
                    model.answer = _named(x["sql"], {s: n.replace("'", "''") for s, n in sql_seeded.items()})
                    outcome = services.assistant.run_question(user_id, _named(x["question"], seeded), ())
                    if outcome.result is None:
                        out[n] = {**x, "new_prompt": None, "failed": repr(outcome)[:300]}
                        continue
                    result = outcome.result
                    model.prompts.clear()
                    if drafts is not None:
                        model.draft = drafts.get(key(x), "")
                    shown = services.assistant.write_answer(x["question"], result,
                                                            services.assistant._sources(user_id, result.sql),
                                                            Gender(x["gender"]), ())  # fmt: skip
                    block = [_named(line, x["shop_swap"]) for line in result_block(model.prompts[0])]
                    out[n] = {**x, "new_prompt": with_result(x["prompt"], block), "shown": shown,
                              "sent_back": len(model.prompts) > 1}
            finally:
                remove_user(services, user_id)
    return out


def key(x: dict) -> str:
    return f"{x['split']}|{x['spec']}|{x['question']}|{x['answer']}"


def inputs() -> int:
    lines = run(stale_lines())
    if failed := [f"{x['spec']} {x['question']!r}: {x['failed']}" for x in lines if x.get("failed")]:
        raise SystemExit("the app gave no result for:\n  " + "\n  ".join(failed))
    RAW.mkdir(parents=True, exist_ok=True)
    INPUTS.write_text(json.dumps([{k: v for k, v in x.items() if k not in ("shown", "sent_back")} for x in lines],
                                 ensure_ascii=False, indent=1), encoding="utf-8")
    return len(lines)


def check() -> dict:
    """Every draft through the app's answer step (taken at the first attempt, shown as written) and through the mix's
    own number check against the line's new prompt; its prompt must be the recorded one (the data did not move), and
    a woman's or a not-given line has no masculine words (as ft11_answers.check)."""
    from app.domain.assistant import reply_checks  # noqa: PLC0415
    from app.infrastructure.sql.query_rules import load_reply_forms  # noqa: PLC0415
    from research.dataset.ft11_mix import number_problem  # noqa: PLC0415

    lines = json.loads(INPUTS.read_text(encoding="utf-8"))
    drafts = json.loads(WRITTEN.read_text(encoding="utf-8"))
    forms, problems = load_reply_forms(), {}
    for recorded, x in zip(lines, run(lines, drafts), strict=True):
        draft, found = drafts.get(key(x), ""), []
        text, attempts = x["shown"] if isinstance(x["shown"], tuple) else (x["shown"], ())
        if not draft:
            found.append("no draft")
        if x["new_prompt"] != recorded["new_prompt"]:
            found.append("prompt changed since --inputs")
        if x["sent_back"]:
            found.append("sent back: " + "; ".join(a.problem for a in attempts if a.problem))
        elif text != draft:
            found.append(f"shown changed: {text}")
        if problem := number_problem(x["new_prompt"], draft):
            found.append(problem)
        if x["gender"] != "man" and (words := reply_checks.masculine_words(draft, forms)):
            found.append(f"masculine words for a {x['gender']} user: {words}")
        if found:
            problems[key(x)] = found
    return {"checked": len(lines), "problems": problems}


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
