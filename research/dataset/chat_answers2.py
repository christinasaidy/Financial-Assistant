"""Batch 5 pre-flight set 14: answers in a chat (answer step, approved 2026-11-24; jobs agreed with the BUILDER).

    python -m research.dataset.chat_answers2 --jobs   # -> raw/batch5/chat_answers2/jobs.jsonl (the BUILDER prepares)

Four kinds, each an answer-step job with the chat's earlier questions:
- unrelated (100): an earlier question of the same user about another shop or item; the answer must not name it;
- related (50): a follow-up of her reviewed chats (chat_gaps), whose answer names what it follows on from;
- long (12): her listing question ("3edele kel shi sarafto ...", B1's form) over a month: 30-150 rows;
- cut (4): the same over the year: over 200 rows, so the app cuts it off and the answer says so.
Questions and earlier questions are her approved lines with their own gold. The rows come from the BUILDER's prepare
(prepared.jsonl); a job the BUILDER refuses (a long result outside 30-150 rows, a cut one not cut off, a prompt over
8,192 tokens) is swapped here. The WRITER's answers then go in answers.json.
"""

import argparse
import json
import random
import re
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path

from app.domain.assistant import answer as app_answers
from app.domain.assistant.errors import UnusableReply

from research.dataset import answers, answers_build, batch5, build, chat_gaps, periods
from research.dataset import templates as t
from research.dataset.batch4 import load_batch4_catalogue
from research.dataset.rerender import read_prompt

RAW_DIR = build.RAW_DIR / "batch5" / "chat_answers2"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
PREPARED_FILE = RAW_DIR / "prepared.jsonl"  # the BUILDER's prepare: the jobs with their results
ANSWERS_FILE = RAW_DIR / "answers.json"  # the WRITER's answers (write_answers), the BUILDER replays them
SEED = "fyp-dataset/batch5-chat-answers2"
COUNTS = {"unrelated": 100, "related": 50, "long": 12, "cut": 4}
LONG_ROWS, CUT_ROWS = (30, 150), 200
# Her B1 listing forms (batch 3, approved), with an approved period: (language, question, period name).
LISTING = {"long": (("arabizi", "3edele kel shi sarafto hal shaher", "this_month"),
                    ("arabizi", "3edele kel shi sarafto el shaher li mara2", "last_month"),
                    ("mixed", "list me kel shi dafa3to hal shaher please", "this_month"),
                    ("english", "List everything I bought last month.", "last_month")),
           "cut": (("arabizi", "3edele kel shi sarafto mn awal el sene", "since_start_of_year"),
                   ("english", "List everything I bought since the start of the year.", "since_start_of_year"))}  # fmt: skip


class ChatAnswersError(ValueError):
    """A job that breaks the set's rules."""


def _names_in(sql: str) -> set[str]:
    return {m.replace("''", "'") for m in re.findall(r"(?:vendor|item_name|category) = '((?:[^']|'')*)'", sql)}


def _period(name: str, today):
    return {"since_start_of_year": periods.since_start_of_year}.get(name, lambda d: chat_gaps._period(name, d))(today)


def _listing(period_sql: str) -> str:
    return (f"SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases{t._where(period_sql)} "
            "ORDER BY receipt_date")  # fmt: skip


def _split(number: int) -> str:
    return "train" if number in batch5.TRAIN else "validation"


def unrelated_jobs(stored, rng, many: bool = False) -> list[dict]:
    """A pair of the same user's SQL questions about different things: the earlier one first (many: up to 6 rounds
    of the users, for the swap; 20 rounds)."""
    out, users = [], [*batch5.TRAIN, *batch5.VALIDATION]
    turn = 0
    while (turn < len(users) * 20) if many else len(out) < COUNTS["unrelated"]:
        number = users[turn % len(users)]
        turn += 1
        mine = sorted((s for s in stored[number] if s.kind == "sql" and _names_in(s.target)), key=lambda s: s.spec)
        rng.shuffle(mine)
        for earlier in mine:
            current = next((s for s in mine if s is not earlier and not (_names_in(earlier.target) & _names_in(s.target))
                            and not (_names_in(earlier.target) & {w for _, q in s.versions for w in [q]})), None)  # fmt: skip
            if current is None:
                continue
            language = ("arabizi", "arabizi", "mixed", "english")[len(out) % 4]
            q = chat_gaps._stored_question(chat_gaps._first_from_stored(current), len(out), language)
            e = chat_gaps._stored_question(chat_gaps._first_from_stored(earlier), len(out), q[0])
            if any(name.lower() in q[1].lower() for name in _names_in(earlier.target)):
                continue
            out.append({"user": number, "split": _split(number), "language": q[0], "earlier": [e[1]], "question": q[1],
                        "gold": current.target, "kind": "unrelated", "spec": current.spec,
                        "earlier_names": sorted(_names_in(earlier.target))})  # fmt: skip
            break
    return out


def related_jobs(rng, many: bool = False) -> list[dict]:
    """Her reviewed chat-gap chats whose last turn is SQL: the earlier questions, the follow-up and its gold."""
    rows = []
    for split in ("train", "validation"):
        for line in (build.DATA_DIR / "batch5" / f"chat_gaps_{split}.jsonl").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row["messages"][1]["content"].startswith("SELECT"):
                rows.append(row)
    rows.sort(key=lambda r: r["labels"]["spec"])
    rng.shuffle(rows)
    out, kinds = [], Counter()
    for row in rows:
        kind = row["labels"]["chat_kind"]
        if not many and (kinds[kind] >= 6 or len(out) >= COUNTS["related"]):
            continue
        parts = read_prompt(row["messages"][0]["content"])
        kinds[kind] += 1
        out.append({"user": row["labels"]["user"], "split": row["labels"]["split"], "language": row["labels"]["language"],
                    "earlier": [e.question for e in parts.history], "question": parts.question,
                    "gold": row["messages"][1]["content"], "kind": "related", "spec": row["labels"]["spec"]})  # fmt: skip
    return out


def listing_jobs(kind: str, stored, rng) -> list[dict]:
    """Her listing question over a month (long) or the year (cut), on a user whose receipts give that many rows, after
    one of the user's own earlier questions."""
    low, high = (LONG_ROWS if kind == "long" else (CUT_ROWS + 1, 10**6))
    out, users = [], [*batch5.TRAIN, *batch5.VALIDATION]
    rng.shuffle(users)
    options = list(LISTING[kind])
    for number in users:
        data = batch5.user_data(number)
        for offset in range(len(options)):  # her forms in turn; a user gives one job of a kind
            if len(out) >= COUNTS[kind]:
                break
            language, question, name = options[(len(out) + offset) % len(options)]
            p = _period(name, data.today)
            if not low <= len(data.bought(p)) <= high:
                continue
            earlier = next(s for s in sorted(stored[number], key=lambda s: s.spec) if s.kind == "sql")
            e = chat_gaps._stored_question(chat_gaps._first_from_stored(earlier), 0, language)[1]
            out.append({"user": number, "split": _split(number), "language": language, "earlier": [e],
                        "question": question, "gold": _listing(p.sql), "kind": kind, "spec": f"listing/{name}",
                        "expected_rows": len(data.bought(p))})  # fmt: skip
            break
    if len(out) < COUNTS[kind]:
        raise ChatAnswersError(f"only {len(out)} users give a {kind} result")
    return out


# The swap (the lead, 2026-11-24): 50 of the first jobs had no approved answer pattern for their result (a month
# comparison with one or three months, price comparisons, ...), so 50 more, of the same kinds, whose gold has one.
SWAP = {"unrelated": 32, "related": 18}
PATTERNED = {("currency", "total_spent", "total_spent_usd"), ("visits",), ("times",), ("vendor", "total_spent_usd"),
             ("vendor", "visits"), ("last_time",)}  # her answer patterns: total, visits, times, top shop, last time


def columns_of(sql: str) -> tuple[str, ...]:
    """The result's columns, from the gold's SELECT list (its aliases)."""
    head = re.match(r"SELECT (.*?) FROM ", sql, re.S).group(1)
    parts, depth, cur = [], 0, ""
    for ch in head:
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return tuple((re.search(r"\bAS (\w+)\s*$", x.strip()) or re.search(r"(\w+)\s*$", x.strip())).group(1) for x in parts)


def swap_jobs(first: list[dict], stored, rng) -> list[dict]:
    """Unrelated pairs and her reviewed follow-ups not used yet, whose gold's result has an approved pattern."""
    used = {(j["user"], j["question"]) for j in first} | {j["spec"] for j in first}
    pool = [j for j in unrelated_jobs(stored, random.Random(f"{SEED}/swap"), many=True)
            if j["spec"] not in used and columns_of(j["gold"]) in PATTERNED]
    related = [j for j in related_jobs(random.Random(f"{SEED}/swap"), many=True)
               if j["spec"] not in used and columns_of(j["gold"]) in PATTERNED]
    out, seen = [], set()
    for kind, wanted, found in (("unrelated", SWAP["unrelated"], pool), ("related", SWAP["related"], related)):
        taken = 0
        for job in found:
            if taken >= wanted or (job["user"], job["question"]) in seen:
                continue
            seen.add((job["user"], job["question"]))
            out.append({**job, "swap": True})
            taken += 1
        if taken < wanted:
            raise ChatAnswersError(f"only {taken} {kind} jobs to swap in")
    return out


def jobs(stored=None) -> list[dict]:
    stored = stored or batch5.load_stored()
    rng = random.Random(SEED)
    found = [*unrelated_jobs(stored, rng), *related_jobs(rng), *listing_jobs("long", stored, rng),
             *listing_jobs("cut", stored, rng)]  # fmt: skip
    found += swap_jobs(found, stored, rng)
    out = []
    for index, job in enumerate(found):
        out.append({"job_id": f"b5-ca2-{job['split'][0]}-{index}", **job})
    check(out)
    return out


def check(found: list[dict]) -> None:
    if Counter(j["kind"] for j in found) != Counter(COUNTS) + Counter(SWAP):
        raise ChatAnswersError(f"kinds {Counter(j['kind'] for j in found)} are not {COUNTS}")
    for job in found:
        if not job["earlier"] or not job["gold"].startswith("SELECT"):
            raise ChatAnswersError(f"{job['job_id']}: an answer job needs earlier questions and an SQL gold")
        if job["kind"] == "unrelated" and _names_in(job["gold"]) & set(job["earlier_names"]):
            raise ChatAnswersError(f"{job['job_id']}: the earlier question is about the same thing")
        if "abssat" in job["question"].lower():
            raise ChatAnswersError(f"{job['job_id']}: abssat")


# --- the answers: her approved patterns on the BUILDER's prepared results ---


def labels_of(job: dict, stored: dict, chats: dict) -> dict:
    """What the answer may repeat, in the job's own language: the stored line's labels (unrelated), the chat's
    earlier item or shop (related), or the listing's period (long, cut)."""
    if job["kind"] == "unrelated":  # the job's language, not the stored line's first version's (the bug of 2026-11-24)
        return {**stored[job["spec"]].labels, "language": job["language"], "user": job["user"]}
    if job["kind"] == "related":
        chat = chats[job["spec"].rsplit(".", 1)[0]]
        names = sorted(_names_in(job["gold"]))
        item = next((n for n in names if f"item_name = {t.quoted(n)}" in job["gold"]), "")
        shop = next((n for n in names if f"vendor = {t.quoted(n)}" in job["gold"]), "")
        period = (chat["turns"][-1].get("labels") or {}).get("period") or "none"
        return {"language": job["language"], "user": job["user"], "item": item, "shop": shop, "period": period}
    return {"language": job["language"], "user": job["user"], "period": job["spec"].split("/")[1]}


def _own_word_in_chat(job: dict, asked: answers.Asked, catalogue) -> answers.Asked:
    """A follow-up names the item in the chat's own word (an earlier question's), when its own question has none."""
    if not asked.arabizi or not asked.item or asked.item.lower() in job["question"].lower():
        return asked
    known = next((i for i in catalogue.items if i.name == asked.item), None)
    word = answers.own_word(" ".join(job["earlier"]), (asked.item,) + ((known.words + known.suggested) if known else ()))
    return answers.Asked(asked.question, asked.arabizi, asked.gender, word or asked.item, asked.shop, asked.period,
                         asked.bill)  # fmt: skip


def long_answer(job: dict) -> str:
    """Her forms 21 and 20 (new_phrases.md): the receipt count and the two biggest lines; when cut off, says so."""
    rows = sorted(job["rows"], key=lambda r: Decimal(str(r[4])) / (1 if r[3] == "USD" else 89500), reverse=True)
    top = [f"{r[2]} ({answers.money(r[3], r[4])})" for r in rows[:2]]
    if job["language"] != "english":
        text = f"Fi {job['receipt_count']} fatoura; aktar shi kenet {top[0]} w {top[1]}."
        return text + (" Hayda bas awal 200 shaghle, fi aktar." if job.get("truncated") else "")
    text = f"There are {job['receipt_count']} receipts; the biggest lines were {top[0]} and {top[1]}."
    return text + (" This shows only the first 200 lines; there are more." if job.get("truncated") else "")


def answer_for(job: dict, stored: dict, chats: dict, catalogue) -> tuple[str | None, str]:
    """The answer and "" , or None and why it is left out."""
    if not job.get("rows"):
        return None, "empty result (the app's own message)"
    if job["kind"] in ("long", "cut"):
        text = long_answer(job)
    else:
        c = {"labels": labels_of(job, stored, chats), "question": job["question"], "today": date.fromisoformat(job["today"])}
        asked = _own_word_in_chat(job, answers_build.asked_words(c, catalogue), catalogue)
        kind = answers.layout(job["columns"])
        text = answers.render(kind or "", job["columns"], job["rows"], asked, random.Random(f"ca2/{job['job_id']}"))
        if not text:
            return None, f"no approved pattern ({kind})"
    try:
        app_answers.check_numbers(text, [Decimal(str(a)) for a in job["allowed"]], "the result")
    except UnusableReply:
        return None, "a number not in the result"
    if job["kind"] == "unrelated" and earlier_named(job, text):
        return None, "names an earlier shop or item"
    return text, ""


def earlier_named(job: dict, text: str) -> list[str]:
    """The earlier question's shops and items the answer names, which the question itself does not."""
    return [n for n in job.get("earlier_names", []) if re.search(rf"(?i)(?<!\w){re.escape(n)}(?!\w)", text)
            and n.lower() not in job["question"].lower()]  # fmt: skip


def write_answers(prepared_file: Path = PREPARED_FILE, out_file: Path | None = ANSWERS_FILE) -> tuple[dict, Counter]:
    """Every prepared job's answer (her patterns), and why the others are left out; written to out_file."""
    stored = {s.spec: s for ss in batch5.load_stored().values() for s in ss}
    chats = {j["job_id"]: j for j in chat_gaps.load_jobs()}
    catalogue = load_batch4_catalogue()
    out, left = {}, Counter()
    for line in prepared_file.read_text(encoding="utf-8").splitlines():
        job = json.loads(line)
        text, why = answer_for(job, stored, chats, catalogue)
        if text is None:
            left[why] += 1
        else:
            out[job["job_id"]] = text
    if out_file is not None:
        out_file.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return out, left


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--jobs", "--answers"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.answers:
        out, left = write_answers()
        print(len(out), "answers;", dict(left))
        return 0
    found = jobs()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    JOBS_FILE.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in found), encoding="utf-8")
    print(len(found), "jobs:", dict(Counter((j["split"], j["kind"]) for j in found)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
