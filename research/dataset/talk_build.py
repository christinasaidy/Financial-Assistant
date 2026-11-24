"""Batch 5: the talk set's SQL, prepare and replay (talk.py's plan and her reviewed lines, 2026-11-24).

    python -m research.dataset.talk_build --prepare   # every SQL turn's target from its slot, run as the app would
    python -m research.dataset.talk_build --replay    # her reviewed lines -> data/batch5/talk_{split}.jsonl

talk.py (the WRITER's) plans the chats and checks the lines; each SQL turn carries a slot (what it asks). This module
writes the SQL from the slot in the house shapes the batches already use, runs every SQL turn through the app on the
seeded user (removed after), and builds one example per chat: its last turn, with the earlier turns as the chat's
history (as chat_gaps). A chat whose last turn has no answer is left out, as in every part; so is a line near a test
question. Her 4 "simpler" chats stay out until she decides.

The slots and their SQL:
- categories: T4 (spending by category, per currency); money total: T1; money item: T9; money shop: T6; times shop:
  T8; money category: T3; top category: T5's shape, top one; top shop item: the shop it was bought at most (by
  receipts), top one; last shop item: its latest purchase's date and shop; last time item: B11 (MAX(receipt_date));
  time before: the date before the latest;
- again: the first question (its view, measure and filter) with the new period (batch5._target), including her
  "khabes-month" (this month) and this month a year ago (talk._this_month_last_year);
- again per month: the first question month by month over its period, money as one USD number a month (her Q1 of the
  new kinds' answers, 2026-11-23), counts per month;
- receipts behind: the first question's receipts (or lines, for an item) with date, shop and amount, by date;
- receipts list: the period's receipts (date, shop, total), by date;
- top month / top day: M1 highest / M15 top day (USD), over talk._period (since_start_of_year, last_year, last_6_months).
"""

import argparse
import json
import tempfile
from collections import Counter
from dataclasses import asdict
from datetime import date
from pathlib import Path

from app.domain.assistant.prompt import Exchange, UserNames, build_prompt

from research.dataset import batch5, build, chat_gaps, talk, test_copies
from research.dataset import templates as t
from research.dataset.rerender import read_prompt
from research.dataset.users import gender_of, remove_user, seed_user

JOBS_FILE = talk.RAW_DIR / "jobs.jsonl"
DATA_DIR = build.DATA_DIR / "batch5"
LEFT_OUT = frozenset({"simpler"})  # her 4 "simpler" chats: until she decides


class TalkBuildError(ValueError):
    pass


def _where(*conditions: str) -> str:
    return t._where(*(c for c in conditions if c))


def target(slot: dict, today: date) -> str:
    """The SQL a slot asks for, in the house shapes."""
    kind, p = slot["kind"], talk._period(slot["period"], today)
    item = t.item_is(slot["item"]) if slot.get("item") else ""
    shop = f"vendor = {t.quoted(slot['shop'])}" if slot.get("shop") else ""
    what = slot.get("what", "")
    if kind == "categories":
        return (f"SELECT category, currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd FROM "
                f"category_spending{_where(p.sql)} GROUP BY category, currency ORDER BY total_spent_usd DESC")
    if kind == "money total":
        return t.money("receipts", "total", p.sql)
    if kind == "money item":
        return t.money("purchases", "line_total", item, p.sql)
    if kind == "money shop":
        return t.money("receipts", "total", shop, p.sql)
    if kind == "times shop":
        return f"SELECT COUNT(DISTINCT receipt_id) AS visits FROM receipts{_where(shop, p.sql)}"
    if kind == "money category":
        return t.money("category_spending", "amount", f"category = {t.quoted(slot['category'])}", p.sql)
    if kind == "top category":
        return (f"SELECT category, SUM(amount_usd) AS total_spent_usd FROM category_spending"
                f"{_where(f'category <> {t.quoted(t.TAX_CATEGORY)}', p.sql)} GROUP BY category "
                "ORDER BY total_spent_usd DESC LIMIT 1")  # fmt: skip
    if kind == "top shop item":
        return (f"SELECT vendor, COUNT(DISTINCT receipt_id) AS times FROM purchases{_where(item, p.sql)} "
                "GROUP BY vendor ORDER BY times DESC, vendor LIMIT 1")
    if kind == "last shop item":
        return (f"SELECT receipt_date, vendor FROM purchases{_where(item, p.sql)} "
                "ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")
    if kind == "last time item":
        return f"SELECT MAX(receipt_date) AS last_time FROM purchases{_where(item, p.sql)}"
    if kind == "time before":
        return (f"SELECT DISTINCT receipt_date FROM purchases{_where(item, p.sql)} "
                "ORDER BY receipt_date DESC LIMIT 1 OFFSET 1")
    if kind == "again":
        return batch5._target(slot["view"], slot["measure"], what, p.sql)
    if kind == "again per month":
        view = slot["view"]
        if slot["measure"] == "money":
            amount = "total_usd" if view == "receipts" else "line_total_usd"
            return (f"SELECT date_trunc('month', receipt_date) AS month, SUM({amount}) AS total_spent_usd FROM {view}"
                    f"{_where(what, p.sql)} GROUP BY month ORDER BY month")
        name = "visits" if view == "receipts" else "times"
        return (f"SELECT date_trunc('month', receipt_date) AS month, COUNT(DISTINCT receipt_id) AS {name} FROM {view}"
                f"{_where(what, p.sql)} GROUP BY month ORDER BY month")
    if kind == "receipts behind":
        if what.startswith("item_name"):
            return (f"SELECT receipt_date, vendor, currency, line_total FROM purchases{_where(what, p.sql)} "
                    "ORDER BY receipt_date")
        if what.startswith("category"):
            return (f"SELECT receipt_date, vendor, currency, amount FROM category_spending{_where(what, p.sql)} "
                    "ORDER BY receipt_date")
        return f"SELECT receipt_date, vendor, currency, total FROM receipts{_where(what, p.sql)} ORDER BY receipt_date"
    if kind == "receipts list":
        return f"SELECT receipt_date, vendor, currency, total FROM receipts{_where(p.sql)} ORDER BY receipt_date"
    if kind == "top month":
        return (f"SELECT date_trunc('month', receipt_date) AS month, SUM(total_usd) AS total_spent_usd FROM receipts"
                f"{_where(p.sql)} GROUP BY month ORDER BY total_spent_usd DESC LIMIT 1")
    if kind == "top day":
        return (f"SELECT receipt_date, SUM(total_usd) AS total_spent_usd, COUNT(*) AS receipts FROM receipts"
                f"{_where(p.sql)} GROUP BY receipt_date ORDER BY total_spent_usd DESC LIMIT 1")
    raise TalkBuildError(f"no SQL for the slot kind {kind!r}")


def jobs() -> list[dict]:
    """talk.py's plan, her 4 "simpler" chats left out, each SQL turn with its target."""
    out = []
    for job in json.loads(talk.PLAN_FILE.read_text(encoding="utf-8")):
        if job["situation"] in LEFT_OUT:
            continue
        job = json.loads(json.dumps(job))
        for turn in job["turns"]:
            if turn["who"] == "new" and turn["kind"] == "sql":
                turn["reply"] = target(turn["slot"], date.fromisoformat(job["today"]))
        out.append(job)
    return out


def prepare(jobs_file: Path = JOBS_FILE) -> list[dict]:
    planned = jobs()
    settings = build.load_settings()
    if not settings.readonly_database_url:
        raise ValueError("Prepare requires the configured read-only database role")
    guard, rules = build.SqlGlotGuard(), build.SqlGlotQueryRules()
    for number in sorted({j["user"] for j in planned}):
        user = batch5.user_data(number).user
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, build.ExpectedAnswersModel([]), user.today, Path(storage))
            user_id = seed_user(services, user)
            try:
                names = services.assistant.prompt_names(user_id)
                for job in (j for j in planned if j["user"] == number):
                    job["names"] = asdict(names)
                    for turn in job["turns"]:
                        sql = turn.get("reply") if turn["who"] == "stored" or turn["kind"] == "sql" else None
                        if sql and sql.startswith("SELECT"):
                            result = services.assistant.run_query(user_id, rules.prepare(guard.check(sql), names,
                                                                                         user.today))  # fmt: skip
                            turn["rows"] = sum(1 for row in result.rows if any(v not in (None, 0) for v in row))
            finally:
                remove_user(services, user_id)
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in planned), encoding="utf-8")
    return planned


def _answered(job: dict) -> bool:
    last = job["turns"][-1]
    return last["kind"] != "sql" or last.get("rows", 0) > 0


def _reply(turn: dict, key, language: str) -> str:
    english = language == "english"
    if turn["who"] == "stored" or turn["kind"] == "sql":
        return turn["reply"]
    if turn["kind"] == "reply":
        return talk.reply_of(key, language)
    if turn.get("reply"):  # a question back the plan holds (its man form and its English)
        return turn["english_reply"] if english and turn.get("english_reply") else turn["reply"]
    back = talk.CLARIFIES[turn.get("forms", "akel")]
    return back.english if english else back.forms.man


def examples(saved: list[dict], reviewed: dict) -> tuple[list[dict], list[str]]:
    out, empty = [], []
    for job in saved:
        if not _answered(job):
            empty.append(job["job_id"])
            continue
        v = reviewed[job["job_id"]]
        lines, keys = iter(v["lines"]), iter(v["replies"])
        questions, replies = [], []
        for turn in job["turns"]:
            if turn["who"] == "stored":
                questions.append(chat_gaps._stored_question(turn, 0, v["language"])[1])
                replies.append(turn["reply"])
            else:
                questions.append(next(lines))
                replies.append(_reply(turn, next(keys), v["language"]))
        history = tuple(Exchange(q, r) for q, r in zip(questions[:-1], replies[:-1]))
        prompt = build_prompt(questions[-1], UserNames(**job["names"]), date.fromisoformat(job["today"]), history,
                              gender=gender_of(job["user"]))  # fmt: skip
        last = job["turns"][-1]
        labels = {"template": f"TK-{job['situation']}", "kind": last["kind"], "language": v["language"],
                  "user": job["user"], "split": job["split"], "spec": job["job_id"], "part": "talk",
                  "situation": job["situation"], "result_rows": last.get("rows"), "history": len(history),
                  **({"history_role": "dependent"} if history else {}),
                  **({"slot": last["slot"]["kind"]} if last.get("slot") else {})}  # fmt: skip
        out.append({"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": replies[-1]}],
                    "labels": labels})
    return out, empty


def with_x(reviewed: dict, versions_file: Path = talk.VERSIONS_FILE) -> dict:
    """Her reviewed lines with the WRITER's "x" (the thing a memory line is about) where reviewed.json dropped it:
    talk's memory check needs it; taken only when the lines are the same ones."""
    versions = json.loads(versions_file.read_text(encoding="utf-8"))
    out = {}
    for job_id, v in reviewed.items():
        w = versions.get(job_id, {})
        out[job_id] = {**v, "x": w["x"]} if "x" not in v and w.get("x") and w.get("lines") == v["lines"] else v
    return out


def replay(reviewed_file: Path = talk.REVIEWED, jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR,
           held_out: tuple[str, ...] | None = None) -> dict:  # fmt: skip
    saved = [json.loads(line) for line in jobs_file.read_text(encoding="utf-8").splitlines()]
    planned = jobs()
    if [(j["job_id"], [x.get("reply") for x in j["turns"]]) for j in saved] != [
            (j["job_id"], [x.get("reply") for x in j["turns"]]) for j in planned]:  # fmt: skip
        raise TalkBuildError("the saved jobs are not the plan: prepare again")
    reviewed = with_x(json.loads(reviewed_file.read_text(encoding="utf-8")))
    talk.check_versions(json.loads(talk.PLAN_FILE.read_text(encoding="utf-8")), reviewed)
    held_out = test_copies.test_texts() if held_out is None else held_out
    found, empty = examples(saved, reviewed)
    out, near = {"train": [], "validation": []}, 0
    for example in found:
        if test_copies.copies(read_prompt(example["messages"][0]["content"]).question, held_out):
            near += 1
            continue
        out[example["labels"]["split"]].append(example)
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"talk_{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                     encoding="utf-8")  # fmt: skip
    return {split: dict(sorted(Counter(r["labels"]["kind"] for r in rows).items())) for split, rows in out.items()} | {
        "situations": {split: dict(sorted(Counter(r["labels"]["situation"] for r in rows).items()))
                       for split, rows in out.items()},
        "empty, left out": empty, "near test questions, dropped": near,
        "left out until she decides": sum(1 for j in json.loads(talk.PLAN_FILE.read_text(encoding="utf-8"))
                                          if j["situation"] in LEFT_OUT)}  # fmt: skip


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.prepare:
        saved = prepare()
        print(len(saved), "jobs; last turn empty:", [j["job_id"] for j in saved if not _answered(j)])
    else:
        print(json.dumps(replay(), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
