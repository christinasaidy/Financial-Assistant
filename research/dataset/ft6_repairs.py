"""Second attempts (fine-tune 6, the pre-ft6 audit of 2026-11-27): the app sends a reply back once when a check rejects
it (prompt.repair_prompt: "That reply could not be used: <why> / Reply again, following the rules above.", and
prompt.answer_repair_prompt: "That answer could not be used: <why> / Write it again."), and training had 0 of them.

Every example is an approved stored line, unchanged: the prompt as the app sends it on the second attempt (the line's
own prompt as rebuilt today, a wrong first reply of a kind the checks catch, and the app's own message, got by calling
the app's checks on that wrong reply), and the line's approved gold as the target. No new wording: the wrong replies
are the gold with one thing broken.

- SQL step (the query checks, query_rules.SqlGlotQueryRules): a shop or item matched loosely (ILIKE / LIKE), a shop
  name in lower case (not in the user's list), a shop name inside lower(), or the clock read directly (now(),
  CURRENT_TIMESTAMP, 'today'). The gold must pass the same checks.
- SQL step, small talk: the chat's earlier REPLY sent again (reply_checks.repeats), when the gold is another REPLY.
- Answer step (answer.check_numbers): one amount of the approved answer replaced by the total of two row amounts, a
  number the result does not give (as fa-two-048 did). The approved answer must pass the same check.

    python -m research.dataset.ft6_repairs     # writes data/ft6/repairs_{train,validation}.jsonl
"""

import hashlib
import json
import re
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from app.domain.assistant import answer as answers
from app.domain.assistant.errors import QueryRejected, UnusableReply
from app.domain.assistant.prompt import Gender, answer_repair_prompt, repair_prompt

from research.dataset.fixes import wrong_gold
from research.dataset.genders import UnformedReply
from research.dataset.rerender import UnreadablePrompt, read_prompt, rerender
from research.dataset.users import gender_of

DATA_DIR = Path(__file__).parent / "data"
OUT = "ft6/repairs_{split}.jsonl"
WANTED = {"train": {"sql": 34, "reply": 6, "answer": 15}, "validation": {"sql": 5, "reply": 1, "answer": 3}}
ARABIZI_SHARE = 0.8
SQL_KINDS = ("loose shop", "loose item", "lower case shop", "lower() shop", "now()", "current_timestamp", "'today'")
SALT = "ft6-repairs"


def _rank(*parts: object) -> int:
    return int(hashlib.sha256("/".join(map(str, (SALT, *parts))).encode("utf-8")).hexdigest(), 16)


# --- the wrong first replies ---

_VENDOR = re.compile(r"vendor = '((?:[^']|'')+)'")
_ITEM = re.compile(r"item_name = '((?:[^']|'')+)'")


def wrong_sql(gold: str, kind: str) -> str | None:
    """The gold with one thing broken that the query checks catch, or None when it has nothing of that kind."""
    if kind == "loose shop" and (m := _VENDOR.search(gold)):
        return gold[:m.start()] + f"vendor ILIKE '%{m.group(1).lower()}%'" + gold[m.end():]
    if kind == "loose item" and (m := _ITEM.search(gold)):
        return gold[:m.start()] + f"item_name LIKE '%{m.group(1)}%'" + gold[m.end():]
    if kind == "lower case shop" and (m := _VENDOR.search(gold)) and m.group(1).lower() != m.group(1):
        return gold[:m.start()] + f"vendor = '{m.group(1).lower()}'" + gold[m.end():]
    if kind == "lower() shop" and (m := _VENDOR.search(gold)):
        return gold[:m.start()] + f"lower(vendor) = '{m.group(1).lower()}'" + gold[m.end():]
    if "CURRENT_DATE" in gold:
        clock = {"now()": "now()", "current_timestamp": "CURRENT_TIMESTAMP", "'today'": "'today'::date"}.get(kind)
        if clock:
            return gold.replace("CURRENT_DATE", clock, 1)
    return None


def query_problem(rules, sql: str, names, today: date, asked: str, question: str, history) -> str | None:
    """The app's own message for an SQL reply (the checks it runs before the query, in its order), or None."""
    try:
        rules.prepare(sql, names, today)
        rules.check_dates(sql, asked, today)
        rules.check_meaning(sql, question, history, names, today)
    except (QueryRejected, UnusableReply) as exc:
        return str(exc)
    return None


def _cell(text: str) -> object:
    text = text.strip()
    if text in ("", "None", "NULL"):
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        pass
    try:
        return date.fromisoformat(text)
    except ValueError:
        return text


def allowed_numbers(prompt: str) -> list[Decimal]:
    """What the app lets an answer state, read back from the answer prompt: the result's numbers, the column totals,
    the number of receipts and of rows, today's date and the question's numbers (the query's own are not in the
    prompt, so an answer that needs them is not used)."""
    rows = [[_cell(c) for c in line[len("Row: "):].split(" | ")] for line in prompt.splitlines() if line.startswith("Row: ")]
    found = answers.result_numbers(rows) + [Decimal(len(rows))]
    for line in prompt.splitlines():
        if line.startswith("Column totals: "):
            found += [Decimal(v) for v in re.findall(r"= (-?[\d.]+)", line)]
        elif line.startswith("Number of receipts used: "):
            found.append(Decimal(line.rsplit(" ", 1)[1]))
        elif line.startswith("Today: "):
            found += answers.date_numbers(date.fromisoformat(line.split()[1]))
        elif line.startswith("Question: "):
            found += answers.numbers_in(line)
    return found


_AMOUNT = re.compile(r"\$(\d[\d,]*\.\d\d)|(\d{1,3}(?:,\d{3})+) LBP")


def wrong_answer(answer: str, prompt: str) -> str | None:
    """The answer with its first amount replaced by the total of two amounts in the same currency, a number the
    result does not give; None when there is no such pair."""
    found = list(_AMOUNT.finditer(answer))
    usd = [Decimal(m.group(1).replace(",", "")) for m in found if m.group(1)]
    lbp = [Decimal(m.group(2).replace(",", "")) for m in found if m.group(2)]
    for m in found:
        if m.group(1) and len(usd) >= 2:
            total = usd[0] + usd[1]
            text = f"${total:,.2f}"
        elif m.group(2) and len(lbp) >= 2:
            total = lbp[0] + lbp[1]
            text = f"{int(total):,} LBP"
        else:
            continue
        if any(total == value for value in allowed_numbers(prompt)):
            return None
        return answer[:m.start()] + text + answer[m.end():]
    return None


# --- the examples ---

def _stored(split: str):
    from research.dataset.mix import NEW_SMALLTALK_SOURCES, SMALLTALK_TEMPLATES, SOURCES

    for source in SOURCES:
        for line in (DATA_DIR / source.format(split=split)).read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                if source in NEW_SMALLTALK_SOURCES or row["labels"]["template"] not in SMALLTALK_TEMPLATES:
                    yield row


def _example(prompt: str, gold: str, labels: dict, part: str, kind: str, problem: str) -> dict:
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": gold}],
            "labels": {**{k: v for k, v in labels.items() if not k.startswith("history")}, "template": "REPAIR",
                       "repair": kind, "repair_problem": problem, "part": f"ft6_repairs_{part}",
                       "source_spec": labels.get("spec"), "spec": f"rp-{labels.get('spec')}-{kind.replace(' ', '_')}"}}


def sql_examples(split: str, rules, tests: set[str]) -> list[dict]:
    rows = [row for row in _stored(split) if row["labels"]["kind"] == "sql"]
    rows.sort(key=lambda row: _rank(split, row["labels"].get("spec"), row["messages"][0]["content"][-200:]))
    wanted = WANTED[split]["sql"]
    out, used, kinds = [], set(), {kind: 0 for kind in SQL_KINDS}
    for row in rows:
        if len(out) == wanted:
            break
        arabizi = row["labels"]["language"] != "english"
        if not arabizi and sum(e["labels"]["language"] == "english" for e in out) >= wanted * (1 - ARABIZI_SHARE):
            continue
        try:
            new = rerender(row)
            parts = read_prompt(new["messages"][0]["content"])
        except (UnreadablePrompt, UnformedReply):  # a stored line the mix could not rebuild is not used here either
            continue
        gold = new["messages"][1]["content"]
        if parts.question in used or _plain(parts.question) in tests or wrong_gold(parts.question, gold):
            continue
        asked = "\n".join([*(e.question for e in parts.history), parts.question])
        if query_problem(rules, gold, parts.names, parts.today, asked, parts.question, parts.history) is not None:
            continue
        for kind in sorted(SQL_KINDS, key=lambda k: (kinds[k], _rank(row["labels"].get("spec"), k))):
            wrong = wrong_sql(gold, kind)
            if wrong is None:
                continue
            problem = query_problem(rules, wrong, parts.names, parts.today, asked, parts.question, parts.history)
            if problem is None:
                continue
            out.append(_example(repair_prompt(new["messages"][0]["content"], wrong, problem), gold, new["labels"],
                                "sql", kind, problem))  # fmt: skip
            used.add(parts.question)
            kinds[kind] += 1
            break
    return out


def reply_examples(split: str, rules, tests: set[str]) -> list[dict]:
    rows = [row for row in _stored(split) if row["messages"][1]["content"].startswith("REPLY:")]
    rows.sort(key=lambda row: _rank(split, "reply", row["labels"].get("spec"), row["messages"][0]["content"][-200:]))
    out = []
    for row in rows:
        if len(out) == WANTED[split]["reply"]:
            break
        try:
            new = rerender(row)
            parts = read_prompt(new["messages"][0]["content"])
        except (UnreadablePrompt, UnformedReply):
            continue
        gold = new["messages"][1]["content"]
        earlier = [e.reply for e in parts.history if e.reply.startswith("REPLY:") and e.reply != gold]
        if not earlier or _plain(parts.question) in tests:
            continue
        gender = gender_of(new["labels"]["user"])
        try:  # the gold must pass the reply checks
            rules.check_reply("reply", gold.split(":", 1)[1].strip(), parts.question, parts.history, gender)
        except (UnusableReply, QueryRejected):
            continue
        try:
            rules.check_reply("reply", earlier[-1].split(":", 1)[1].strip(), parts.question, parts.history, gender)
        except (UnusableReply, QueryRejected) as exc:
            if "same as an earlier one" in str(exc):
                out.append(_example(repair_prompt(new["messages"][0]["content"], earlier[-1], str(exc)), gold,
                                    new["labels"], "reply", "repeated reply", str(exc)))  # fmt: skip
    return out


def answer_examples(split: str, tests: set[str]) -> list[dict]:
    from research.dataset.mix import ANSWER_SOURCES

    rows = [json.loads(line) for source in ANSWER_SOURCES
            for line in (DATA_DIR / source.format(split=split)).read_text(encoding="utf-8").splitlines() if line.strip()]
    rows.sort(key=lambda row: _rank(split, "answer", row["labels"].get("spec"), row["labels"].get("job_id")))
    out = []
    for row in rows:
        if len(out) == WANTED[split]["answer"]:
            break
        prompt, gold = row["messages"][0]["content"], row["messages"][1]["content"]
        question = re.search(r"^Question: (.*)$", prompt, re.MULTILINE)
        if not question or _plain(question.group(1)) in tests:
            continue
        arabizi = row["labels"].get("language") != "english"
        if not arabizi and sum(e["labels"].get("language") == "english" for e in out) >= WANTED[split]["answer"] * (
                1 - ARABIZI_SHARE):  # fmt: skip
            continue
        allowed = allowed_numbers(prompt)
        try:
            answers.check_numbers(gold, allowed, "the result")
        except UnusableReply:
            continue
        wrong = wrong_answer(gold, prompt)
        if wrong is None:
            continue
        try:
            answers.check_numbers(wrong, allowed, "the result")
        except UnusableReply as exc:
            out.append(_example(answer_repair_prompt(prompt, wrong, str(exc)), gold, row["labels"], "answer",
                                "number not in the result", str(exc)))  # fmt: skip
    return out


def _plain(text: str) -> str:
    return " ".join(text.lower().split()).rstrip("?.! ")


def build(data_dir: Path = DATA_DIR) -> dict[str, int]:
    from app.infrastructure.sql.query_rules import SqlGlotQueryRules
    from research.dataset.ft6_words import test_questions

    rules = SqlGlotQueryRules()
    tests = {_plain(q) for q in test_questions()}
    counts = {}
    for split in ("train", "validation"):
        rows = sql_examples(split, rules, tests) + reply_examples(split, rules, tests) + answer_examples(split, tests)
        (data_dir / OUT.format(split=split)).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                        encoding="utf-8")  # fmt: skip
        counts[split] = len(rows)
    return counts


if __name__ == "__main__":
    print(build())
    sys.exit(0)
