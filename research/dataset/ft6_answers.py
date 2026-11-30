"""Fine-tune 6: the ANSWER step's examples (plan documentation/research_critique/PLAN_2026-11-25.md, section A1: a list
answered with "the top" or a summary; words copied from earlier turns; training answers named every row for 2-5 rows
(164/168) but 3/5 for 6-10 and 0/7 for 11-29).

    python -m research.dataset.ft6_answers --prepare   # seed each user, run each gold as the app would -> raw/ft6/answers/jobs.jsonl
    python -m research.dataset.ft6_answers --check     # the written answers (raw/ft6/answers/answers.json) through the checks
    python -m research.dataset.ft6_answers --review    # -> reports/ft6_answers_review.md (flagged lines first)
    python -m research.dataset.ft6_answers --replay    # her reviewed answers (reviewed.json) -> data/ft6/answers_{split}.jsonl

The kinds (PICKS, by the source line's spec):
- list: a list of 6-29 rows (shops, items, categories, months, receipts, prices): EVERY row named with its amount, in
  a natural list; no "aktar shi kenet ..." summary;
- long: 30 rows or more: her approved summary forms (chat_answers2's "Fi N fatoura; aktar shi kenet ..." /
  "There are N receipts; the biggest lines were ...");
- two: two questions in one message (ft6 batch 2's golds): both parts answered, in the question's order, each with its
  own total;
- followup: the last turn of a ft6 batch-3 chat: the answer says the shop, period and currency the QUERY used, never a
  word copied from an earlier turn ("Mbere7" for the weekend, "3al spinneys" for Bou Khalil);
- thin: batch 1's thin and two-meaning words: spending by category ("kel naw3 masrouf"), the top 2 categories, "mn
  shahrein" alone as that month (the month is named), pieces (kamiye / 3adad), the brand bought most;
- empty: a count of 0 (the only "nothing found" the model ever answers: an all-empty result gets the app's fixed
  message), in her approved forms. No ft6 gold returns 0 (a gold passes only with rows), so these are stored batch 1-4
  SQL questions whose count is 0 on their own user.
Every source is a line she approved: the locked ft6 data (data/ft6/words_*, chats_*, requests_*) or, for "empty", the
stored batches. A name-free list gold may run on another user of the SAME gender and split ("<spec>@<user>"): the
question stays as approved, the rows are that user's (to reach 21-29 rows).

Prepare seeds each user, runs each gold through the app's guard, rules.prepare and the read-only role exactly as the
app does (answers_build.prepare_jobs), builds the app's own answer prompt (the USD totals per part, the receipt count,
the chat's earlier questions, the speaker's gender) and always removes the user. The answers are written by hand in
raw/ft6/answers/answers.json ({job_id: answer} or {job_id: {"answer": ..., "flag": "<why I am unsure>"}}). The checks:
the app's own (the number check, check_answer: the name, the day, a list's items; fix_answer must change nothing),
answers_build.problems (gender words, rejected spellings, the cheapest / largest first), and this module's
kind_problems. Replay reads only her reviewed answers (reviewed.json: job_id -> the answer as approved, or null).
"""

import argparse
import difflib
import json
import re
import tempfile
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import cache
from pathlib import Path

from research.dataset import answers, answers_build, build
from research.dataset import ft6_words as w

RAW_DIR = build.RAW_DIR / "ft6" / "answers"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
ANSWERS_FILE = RAW_DIR / "answers.json"
REVIEWED = RAW_DIR / "reviewed.json"
DATA_DIR = build.DATA_DIR / "ft6"
REVIEW_FILE = Path(__file__).resolve().parents[2] / "reports" / "ft6_answers_review.md"
EVALUATION_DATA = w.EVALUATION_DATA
LOCKED = ("words", "chats", "requests", "ra2em")  # data/ft6/<name>_{train,validation}.jsonl
KINDS = ("list", "long", "two", "followup", "thin", "empty", "price", "tax")
LIST_ROWS = (6, 29)  # every row named; 30+ keep her summary forms
SHORT, LONG_LIMIT = 400, 1200  # characters: one line always; a list of many rows may be longer
MOST_FORMS = 2  # no sentence form in more than 2 answers
COPY_RATIO = 0.85  # an answer this close to a test-set reference answer is a copy
NEVER = (*w.NEVER, "em7e", "tfe7", "7otle", "ghili", "sraft", "sarfet", "li fet", "li fetou", "shaher shaher",
         "jem3at", "ba2it el jem3a", "estanna", "bel fwatirak", "bel fwatirik", "tyeb", "djeje", "el3ab", "ekhe",
         "kallefetne", "kallefoune", "ya allah shu ktir", "defe3t")  # fmt: skip  defe3t: it is defe3 (her, 2026-11-27)
# Not ruled out: farrouj (her correction, 2026-11-26: farouj and farrouj are both right, frarij the plural; she objects
# to double letters by default). Single letters at least as often as doubled ones: double_letter_problems.


class AnswersError(ValueError):
    """A pick, a job or a reviewed answer that breaks the set's rules."""


class SourceGone(AnswersError):
    """A pick whose source line is no longer in the locked data (its batch dropped it): the pick is left out."""


# --- the picks: (kind, source); source = a locked spec, "<spec>@<user>" (same gender and split), or
# "stored:<user>:<question>" (a stored batch 1-4 SQL question, for a count of 0) ---

def _picks(kind: str, sources: str) -> list[tuple[str, str]]:
    return [(kind, f"ft6-{source}") for source in sources.split()]


_EMPTY = ("stored:2:kam marra jebt ton el shaher li mara2?", "stored:7:How many times did I buy a notebook this month?",
          "stored:11:kam marra shtarayt 2amis hal shaher?", "stored:13:kam marra did I buy a frying pan last month?",
          "stored:20:kam marra shtarayt sneakers el shaher li mara2?", "stored:23:kam marra shtarayt fosto2 hal sene?",
          "stored:36:How many restaurant receipts do I have this month?", "stored:43:kam marra 3abbet benzin hal jem3a?",
          "stored:51:kam mara 3abayt fuel this week?", "stored:19:kam marra jebt iced coffee ekher jem3ten?",
          "stored:26:kam marra dafa3et 3al taxi hal weekend?", "stored:33:aday fwatir 3ande mbereh?",
          "stored:38:How many times have I gone to Abed Tahan since Monday?")  # fmt: skip
PICKS: tuple[tuple[str, str], ...] = tuple(
    # lists: 6-10 rows, 11-20, 21-29 (three on another user of the same gender and split)
    _picks("list", "j13 f15 ks10 f02 f03 f07 m10c t11 x06 m24 t05 t06 b03 t10 f05 ks04")
    + _picks("list", "m09 m23 m10b m01 m02 m12 m11 m10 t02f ks09 z04 j14 m07 b14 y20")
    + _picks("list", "t04 t03 t03b j14@10 t03d t02c")
    + _picks("long", "s10 b2-y05 s02 ch-t16")
    + _picks("two", "b2-t01 b2-t05 b2-t09 b2-t12 b2-t04 b2-t15 b2-t16 b2-t14 b2-v01 b2-v04 b2-v06 b2-s02 b2-s07 b2-s04 "
                    "b2-s10 b2-s08 b2-i02 b2-i04 b2-l01 b2-l03 b2-l04 b2-b03 b2-b04 b2-a01 b2-a03 b2-a02 b2-a04")
    + _picks("followup", "ch-l07 ch-l13 ch-l17 ch-l29 ch-l22 ch-l16 ch-l32 ch-l42 ch-l11 ch-l24 ch-l10 ch-l06 ch-l19 "
                         "ch-c03 ch-c08 ch-c14 ch-c09 ch-p05 ch-p12 ch-p16 ch-e01 ch-e16 ch-e19 ch-e18 "
                         "ch-r07 ch-r09 ch-r18 ch-r13 ch-t01 ch-t02 ch-t03 ch-t14")
    + _picks("thin", "ks22 ks11 ks13 ks20 ks14 ks12 ks17 ks19 ks21 g01 g02 g06 g07 g08 g12 g11 "
                     "s03 s04 s05 s01 m08 m08b a10 a11b a12b a13b a18 k14 d07b k16 k12 d10")
    + [("empty", source) for source in _EMPTY]
    # her round 1 (2026-11-26): the forms she gave with slashes and her "another variation", spread over 4 more
    # lists, each on a user of the gold's gender and split
    + _picks("list", "t11b t06c t06b x06b")
    # batch 2 part B (locked 2026-11-26): the first price against the latest, at one shop and anywhere; the cinema
    # line as printed (the latest ticket, every ticket)
    + _picks("price", "b2-f01 b2-f02 b2-f06 b2-f07 b2-f13 b2-f15 b2-pc03 b2-pc06 b2-pc08 b2-pc14 b2-pc11 b2-wk03 "
                      "b2-m01 b2-m03 b2-m06 b2-m02 b2-m24 b2-m28 b2-m29")
    # batch 5's tax / discount questions (option a: the 'Tax, discounts & rounding' category, 2026-11-27)
    + _picks("tax", "ch-x01 ch-x03 ch-x04 ch-x05 ch-x06 ch-x07 ch-x09 ch-x13"))  # fmt: skip

# Her round-1 review (raw/ft6/answers/review_round1_her_edits.md, 2026-11-26) rewrote 17 questions and gave slashed
# forms and one more variation: batch 1 (ft6_words) took them into its own lines (t02f, t02c, t03d, t11b, t06b, t06c,
# x06b and the edited ones), so every job's question is its batch-1 line's, word for word.


# --- sources ---


@cache
def locked_lines(data_dir: Path = DATA_DIR) -> dict[str, dict]:
    found = {}
    for name in LOCKED:
        for split in ("train", "validation"):
            path = data_dir / f"{name}_{split}.jsonl"
            for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else ():
                row = json.loads(line)
                found[row["labels"]["spec"]] = row | {"file": name}
    return found


@cache
def stored_candidates() -> dict[tuple[int, str], dict]:
    return {(c["labels"]["user"], c["question"]): c for c in answers_build.candidates()}


def split_of(user: int) -> str:
    return "validation" if user in w.VALIDATION else "train"


def source_job(kind: str, source: str, index: int) -> dict:
    """The job's source as approved: the question, its gold, the chat's earlier questions, and whose rows."""
    from research.dataset.rerender import read_prompt  # noqa: PLC0415
    from research.dataset.users import gender_of  # noqa: PLC0415

    if kind not in KINDS:
        raise AnswersError(f"unknown kind {kind!r}")
    job_id = f"fa-{kind}-{index:03d}"
    if source.startswith("stored:"):
        _, user, question = source.split(":", 2)
        found = stored_candidates().get((int(user), question))
        if found is None:
            raise AnswersError(f"{job_id}: no stored SQL question {question!r} of user {user}")
        labels = found["labels"]
        return {"job_id": job_id, "kind": kind, "source": source, "spec": labels["spec"], "file": "stored",
                "template": labels["template"], "user": int(user), "source_user": int(user), "split": labels["split"],
                "language": labels["language"], "gender": str(gender_of(int(user))), "question": question,
                "earlier": [], "sql": found["sql"]}  # fmt: skip
    spec, _, borrowed = source.partition("@")
    line = locked_lines().get(spec)
    if line is None:
        raise SourceGone(f"{job_id}: {spec} is not in the locked ft6 data")
    labels = line["labels"]
    if labels["kind"] != "sql":
        raise AnswersError(f"{job_id}: {spec} is not an SQL line")
    parts = read_prompt(line["messages"][0]["content"])
    user = int(borrowed) if borrowed else labels["user"]
    if borrowed:
        if gender_of(user) != gender_of(labels["user"]) or split_of(user) != labels["split"]:
            raise AnswersError(f"{job_id}: user {user} is not of {spec}'s gender and split")
        if parts.history or re.search(r"\b(vendor|item_name|brand) (=|IN)", line["messages"][-1]["content"]):
            raise AnswersError(f"{job_id}: only a name-free, standalone gold runs on another user")
    if not 1 <= user <= 51 or user == 31:
        raise AnswersError(f"{job_id}: user {user} is not a batch 1-4 training or validation user")
    return {"job_id": job_id, "kind": kind, "source": source, "spec": spec, "file": line["file"],
            "template": labels["template"], "user": user, "source_user": labels["user"], "split": labels["split"],
            "language": labels["language"], "gender": str(gender_of(user)), "question": parts.question,
            "earlier": [e.question for e in parts.history], "sql": line["messages"][-1]["content"]}  # fmt: skip


def plan(picks=None) -> list[dict]:
    picks = PICKS if picks is None else picks
    jobs = []
    for index, (kind, source) in enumerate(picks, 1):
        try:
            job = source_job(kind, source, index)
        except SourceGone:
            continue  # its batch dropped the line (left_out() names it); the other job ids stay as they were
        jobs.append(job)
    seen = Counter((j["user"], j["question"]) for j in jobs)
    if twice := [key for key, n in seen.items() if n > 1]:
        raise AnswersError(f"a question asked twice of one user: {twice[:3]}")
    return jobs


def left_out(picks=None) -> list[str]:
    """The picks whose source line is no longer locked."""
    gone = []
    for index, (kind, source) in enumerate(PICKS if picks is None else picks, 1):
        try:
            source_job(kind, source, index)
        except SourceGone as error:
            gone.append(str(error))
    return gone


# --- prepare: every gold through the app, on its seeded user ---


def _cell(value) -> object:
    return answers_build._cell(value)


def prepare(jobs: list[dict] | None = None, jobs_file: Path = JOBS_FILE) -> dict:
    from app.domain.assistant import answer as app_answers  # noqa: PLC0415
    from app.domain.assistant.prompt import build_answer_prompt  # noqa: PLC0415
    from app.infrastructure.sql.query_facts import read_facts  # noqa: PLC0415

    from research.dataset.users import gender_of, remove_user, seed_user  # noqa: PLC0415

    jobs = plan() if jobs is None else jobs
    settings = build.load_settings()
    if not settings.readonly_database_url:
        raise ValueError("Prepare requires the configured read-only database role")
    guard, rules = build.SqlGlotGuard(), build.SqlGlotQueryRules()
    kept, refused = [], {}
    for number in sorted({j["user"] for j in jobs}):
        data = w.user_data(number)
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, build.ExpectedAnswersModel([]), data.today, Path(storage))
            user_id = seed_user(services, data.user)
            try:
                names = services.assistant.prompt_names(user_id)
                for job in (j for j in jobs if j["user"] == number):
                    today = data.today
                    try:
                        result = services.assistant.run_query(user_id, rules.prepare(guard.check(job["sql"]), names, today))
                    except Exception as exc:  # noqa: BLE001 - recorded and listed, never kept
                        refused[job["job_id"]] = f"the app refused the gold: {exc}"
                        continue
                    if app_answers.is_empty_result(result.rows):
                        refused[job["job_id"]] = "empty result (the app answers it with its fixed message)"
                        continue
                    receipt_ids = services.assistant._sources(user_id, result.sql)  # as the app finds them
                    totals = app_answers.column_totals(result.columns, result.rows)
                    allowed = [*app_answers.result_numbers(result.rows), *totals.values(), *app_answers.date_numbers(today),
                               Decimal(len(result.rows)), *([Decimal(len(receipt_ids))] if receipt_ids is not None else []),
                               *app_answers.numbers_in(job["question"]), *app_answers.numbers_in(result.sql)]  # fmt: skip
                    prompt = build_answer_prompt(
                        job["question"], result.columns, result.rows,
                        {n: v for n, v in totals.items() if app_answers.is_usd_total(n)},
                        None if receipt_ids is None else len(receipt_ids), result.truncated, today,
                        gender=gender_of(number), earlier_questions=tuple(job["earlier"]))  # fmt: skip
                    facts = read_facts(result.sql, today)
                    period = [d.isoformat() if d else None for d in facts.period] if facts.period else None
                    kept.append({**job, "today": today.isoformat(), "ran_sql": result.sql, "columns": list(result.columns),
                                 "rows": [[_cell(v) for v in r] for r in result.rows], "truncated": result.truncated,
                                 "receipt_count": None if receipt_ids is None else len(receipt_ids),
                                 "totals": {n: str(v) for n, v in totals.items()}, "period": period,
                                 "allowed": sorted({str(n) for n in allowed}), "prompt": prompt})  # fmt: skip
            finally:
                remove_user(services, user_id)
    order = {j["job_id"]: i for i, j in enumerate(jobs)}
    kept.sort(key=lambda j: order[j["job_id"]])
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in kept), encoding="utf-8")
    return {"kept": len(kept), "refused": refused}


def read_jobs(path: Path = JOBS_FILE) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


# --- reading a job's rows ---

DATE_COLUMNS = ("receipt_date", "first_bought", "last_time", "latest_date", "previous_date", "month", "last_date",
                "first_date")  # fmt: skip
NAME_COLUMNS = ("vendor", "item_name", "item", "category", "brand", "month", "receipt_date")
AMOUNT_COLUMNS = ("total_spent", "line_total", "total", "amount", "price", "price_per_litre", "price_per_kilo",
                  "total_spent_usd", "line_total_usd", "amount_usd", "price_usd", "total_usd")  # fmt: skip
COUNT_COLUMNS = ("visits", "times", "quantity_bought", "receipt_count")
TAX = "Tax, discounts & rounding"


def _day(value: str) -> date:
    return date.fromisoformat(str(value)[:10])


def result_of(job: dict):
    """The job's result as the app's QueryResult (dates back as dates: the day check reads them)."""
    from app.application.assistant.dtos import QueryResult  # noqa: PLC0415

    dated = [i for i, c in enumerate(job["columns"]) if c in DATE_COLUMNS]
    rows = [tuple(_day(v) if i in dated and v is not None else v for i, v in enumerate(r)) for r in job["rows"]]
    return QueryResult(sql=job["ran_sql"], columns=list(job["columns"]), rows=rows, truncated=job["truncated"])


def _amount_index(columns: list[str]) -> int | None:
    """The amount a row is named with: the amount in its own currency (with a currency column), else the USD one."""
    if "currency" in columns:
        for name in ("total_spent", "line_total", "total", "amount", "price", "price_per_litre", "price_per_kilo"):
            if name in columns:
                return columns.index(name)
    for name in AMOUNT_COLUMNS:
        if name in columns:
            return columns.index(name)
    return None


def _shown_money(columns: list[str], row: list) -> str | None:
    """A row's amount as the app writes money ($12.50, 1,450,000 LBP)."""
    index = _amount_index(columns)
    if index is None:
        index = next((i for i, c in enumerate(columns) if c.endswith("_lbp")), None)
    if index is None or row[index] is None:
        return None
    if columns[index].endswith("_lbp"):
        currency = "LBP"
    elif columns[index].endswith("_usd") or "currency" not in columns:
        currency = "USD"
    else:
        currency = row[columns.index("currency")] or "USD"
    return answers.money(currency, row[index])


def _name_of(columns: list[str], row: list) -> tuple[str, str] | None:
    """(column, value) a row is named by: its shop, item, category or brand; a month or a day when it has none."""
    for column in ("item_name", "item", "category", "brand", "vendor", "month", "receipt_date"):
        if column in columns and row[columns.index(column)] is not None:
            return column, str(row[columns.index(column)])
    return None


def _count_said(n: int, text: str, arabizi: bool) -> bool:
    words = {1: r"marra wa7de|mara wa7de|marra w7de|once|1 marra|wa7de", 2: r"martain|martein|marten|twice|tnen|tnein"}
    pattern = rf"(?<![\w.,$]){n}(?!\w|[.,]\d)" + (f"|{words[n]}" if n in words else "")
    return re.search(pattern, text, re.IGNORECASE) is not None


@cache
def _table():
    from app.infrastructure.sql.word_table import load_word_table  # noqa: PLC0415

    return load_word_table()


def _said_name(column: str, value: str, text: str) -> bool:
    from app.domain.assistant.answer_checks import _says, _spellings  # noqa: PLC0415

    if column in ("month", "receipt_date"):
        when = _day(value)
        if column == "month":
            return said_month(when.month, text)
        days = rf"(?<![\d.,$]){when.day}(?:(?:,| w| and)\s*\d{{1,2}})*\s+"  # "2, 14 w 25 May"
        return re.search(days + month_words(when.month), text, re.IGNORECASE) is not None
    if column == "brand":
        return value.lower() in text.lower()
    return _says(text, _spellings("item_name" if column == "item" else column, value, _table()))


# Her month names (grammar notes and the approved answers: bi adar, bi ab, kanoun el tene ...) next to the English
MONTHS_AR = ("kanoun el tene|kanoun tene", "shbat|shobat", "adar", "nisan|nisen", "ayyar|ayar", "7zayran|hzayran|hzairan",
             "tammouz|tamouz", "ab|eb", "ayloul", "teshreen el awal|tishreen el awal", "teshreen el tene|tishreen el tene",
             "kanoun el awal|kanoun l awal")  # fmt: skip


def month_words(month: int) -> str:
    return rf"(?:{answers.MONTHS[month - 1]}|{MONTHS_AR[month - 1]})(?![a-z])"


def said_month(month: int, text: str) -> bool:
    return re.search(rf"(?<![a-z]){month_words(month)}", text, re.IGNORECASE) is not None


def row_problems(job: dict, text: str, rows: list | None = None) -> list[str]:
    """Every row named, with its amount (or its count)."""
    columns, found = job["columns"], []
    rows = job["rows"] if rows is None else rows
    missing_names, missing_amounts = [], []
    for row in rows:
        if TAX in row:  # her category answers leave the tax and rounding line out (answers.py)
            continue
        named = _name_of(columns, row)
        if named and not _said_name(*named, text):
            missing_names.append(named[1])
        money = _shown_money(columns, row)
        if money is not None and money not in text:
            missing_amounts.append(money)
        elif money is None:
            count = next((row[columns.index(c)] for c in COUNT_COLUMNS if c in columns), None)
            if count is not None and not _count_said(int(Decimal(str(count))), text, job["language"] != "english"):
                missing_amounts.append(str(count))
    if missing_names:
        found.append(f"every row is named: missing {sorted(set(missing_names))[:8]}")
    if missing_amounts:
        found.append(f"every row's amount is given: missing {missing_amounts[:8]}")
    return found


# --- the period words an answer says, against the query's own period ---

PERIOD_WORDS = {  # phrase -> how its first day is found from today
    "this_month": r"hal shaher|he el shaher|hayda el shaher|heda el shaher|this month",
    "last_month": r"el shaher el madi|ekher shaher|e5er shaher|el shaher li ata3|el shaher li mara2|last month",
    "this_year": r"hal sene|hay el sene|hay l sene|mn awal el sene|men awal el sene|this year",
    "last_year": r"el sene el madye|ekher sene|last year",
    "yesterday": r"mbere7|mberha|mbereh|yesterday",
    "this_week": r"hal jem3a|hay el jem3a|he el jem3a|hal jemaa|hay el jemaa|he el jemaa|this week",
    "last_week": r"el (?:jem3a|jemaa) li mar2it|el (?:jem3a|jemaa) el madye|last week",
}  # fmt: skip


def _starts(kind: str, today: date) -> date:
    first = today.replace(day=1)
    return {"this_month": first, "last_month": (first - timedelta(days=1)).replace(day=1),
            "this_year": today.replace(month=1, day=1), "last_year": today.replace(year=today.year - 1, month=1, day=1),
            "yesterday": today - timedelta(days=1), "this_week": today - timedelta(days=today.weekday()),
            "last_week": today - timedelta(days=today.weekday() + 7)}[kind]  # fmt: skip


def period_problems(job: dict, text: str) -> list[str]:
    """A period phrase in the answer that is not the query's period (a copied "Mbere7" or "hal shaher")."""
    if not job.get("period") or not job["period"][0]:
        return []
    start = date.fromisoformat(job["period"][0])
    today = date.fromisoformat(job["today"])
    end = date.fromisoformat(job["period"][1]) if len(job["period"]) > 1 and job["period"][1] else None
    # this month and the one before side by side (a rise between the two months, 2026-11-29): the answer names both
    two_months = start == _starts("last_month", today) and (end is None or end > _starts("this_month", today))
    lower = text.lower()
    wrong = []
    for kind, pattern in PERIOD_WORDS.items():
        for found in re.finditer(rf"(?<![a-z0-9])({pattern})(?![a-z0-9])", lower):
            if kind == "yesterday" and re.search(r"(abel|abl|awalt)\s+$", lower[: found.start()]):
                continue
            if two_months and kind in ("this_month", "last_month"):
                continue
            if _starts(kind, today) != start:
                wrong.append(found.group(1))
    return [f"the answer says {sorted(set(wrong))}, but the query's period starts {start.isoformat()}"] if wrong else []


# --- each kind's rules ---


TOTAL_PART, ITEMS_PART = "total", "items"  # batch 2's one-shop "total + items" gold (2026-11-28)


def part_labels(job: dict) -> list[str]:
    """A two-part UNION's labels in the question's order (the branches' order in the SQL)."""
    return [m.replace("''", "'") for m in re.findall(r"SELECT '((?:[^']|'')*)' AS part", job["ran_sql"])]


def _part_said(job: dict, label: str, rows: list, text: str) -> tuple[list[str], int | None]:
    """What a part must say, and where the answer first says it."""
    columns = job["columns"]
    found, at = [], []
    items = [r for r in rows if "item_name" in columns and r[columns.index("item_name")] is not None]
    if items:
        found += row_problems(job, text, items)
        at += [text.lower().find(str(r[columns.index("item_name")]).lower()) for r in items]
    for row in rows:
        if row in items:
            continue
        count = row[columns.index("times")] if "times" in columns else None
        money = _shown_money(columns, row)
        if money is not None:
            if money not in text:
                found.append(f"part {label!r}: its amount {money} is not given")
            at.append(text.find(money))
        elif count is not None:
            n = int(Decimal(str(count)))
            if not _count_said(n, text, job["language"] != "english"):
                found.append(f"part {label!r}: its count {n} is not given")
            match = re.search(rf"(?<![\w.,]){n}(?![\w.,])|marra wa7de|martain|martein|once|twice", text, re.IGNORECASE)
            at.append(match.start() if match else -1)
    usd = job["totals"].get(f"amount_usd ({label})")
    receipts_total = TOTAL_PART in part_labels(job) and label != TOTAL_PART  # the total is the receipts' (2026-11-28)
    if usd is not None and len(items) > 1 and not receipts_total and answers.usd(usd) not in text:
        found.append(f"part {label!r}: its own total {answers.usd(usd)} is not given")
    places = [a for a in at if a is not None and a >= 0]
    return found, min(places) if places else None


def two_problems(job: dict, text: str) -> list[str]:
    columns, found = job["columns"], []
    if "part" not in columns:  # one SELECT answers both: the items and their USD total
        found += row_problems(job, text)
        total = job["totals"].get("line_total_usd")
        if total is not None and answers.usd(total) not in text:
            found.append(f"the total {answers.usd(total)} is not given")
        return found
    index = columns.index("part")
    starts = []
    for label in part_labels(job):
        rows = [r for r in job["rows"] if r[index] == label and any(v is not None for i, v in enumerate(r) if i != index)]
        if not rows:
            continue
        said, at = _part_said(job, label, rows, text)
        found += said
        starts.append((label, at))
    labels = part_labels(job)
    if TOTAL_PART in labels and ITEMS_PART in labels:
        # one shop's total and its items: the total is the receipts' total ("total" part: tax, discounts and receipts
        # with no lines included), never the items' sum; the gold puts the total first whatever the question's order
        usd_index = columns.index("amount_usd")
        items = job["totals"].get(f"amount_usd ({ITEMS_PART})")
        total = sum(Decimal(str(r[usd_index])) for r in job["rows"] if r[index] == TOTAL_PART and r[usd_index] is not None)
        if items is not None and answers.usd(items) != answers.usd(total) and answers.usd(items) in text:
            found.append(f"the total is the receipts' total, not the items' sum {answers.usd(items)}")
        return found
    if len(starts) == 2 and None not in (starts[0][1], starts[1][1]) and starts[0][1] > starts[1][1]:
        found.append(f"the parts are answered in the question's order: {starts[0][0]} first")
    return found


def _thin_sub(job: dict) -> str:
    columns = job["columns"]
    if columns == ["category", "total_spent_usd"]:
        return "top categories"
    if "quantity_bought" in columns:
        return "pieces"
    if columns[:1] == ["brand"]:
        return "brand"
    if job["template"] == "W6-shahrein":
        return "shahrein"
    return "categories" if columns[:1] == ["category"] else "other"


def kind_problems(job: dict, text: str) -> list[str]:
    kind, rows, found = job["kind"], job["rows"], []
    n = len(rows)
    if kind == "list":
        if not LIST_ROWS[0] <= n <= LIST_ROWS[1]:
            found.append(f"a list job has 6-29 rows, not {n}")
        found += row_problems(job, text)
        if re.search(r"aktar shi kenet|the biggest lines|men benon|mn baynon|among them", text, re.IGNORECASE):
            found.append("a list of 6-29 rows names every row, never a summary")
    elif kind == "long":
        count = job.get("receipt_count")
        if n < 30 and not job["truncated"]:
            found.append(f"a long job has 30 rows or more, not {n}")
        if count is not None and not re.search(rf"(?<![\w.,]){count}(?![\w.,])", text):
            found.append(f"her summary form says the number of receipts ({count})")
    elif kind == "two":
        found += two_problems(job, text)
    elif kind in ("followup", "thin") and LIST_ROWS[0] <= n <= LIST_ROWS[1] and _thin_sub(job) != "top categories":
        found += row_problems(job, text)
    if kind == "followup":
        found += copied_names(job, text)
    if kind == "thin":
        sub = _thin_sub(job)
        if sub == "top categories":
            named = [r[0] for r in rows if r[0].lower() in text.lower()]
            if len(named) != len(rows):
                found.append(f"the top categories: every one named ({[r[0] for r in rows]})")
            found += row_problems(job, text)
        if sub == "pieces" and not _count_said(int(Decimal(str(rows[0][0]))), text, job["language"] != "english"):
            found.append(f"the number of pieces ({rows[0][0]}) is given")
        if sub == "shahrein" and job.get("period") and job["period"][0]:
            month = date.fromisoformat(job["period"][0]).month
            if not said_month(month, text):
                found.append(f'"mn shahrein" alone is that month: name it ({answers.MONTHS[month - 1]})')
        if sub == "brand" and rows and rows[0][0] and str(rows[0][0]).lower() not in text.lower():
            found.append(f"the brand bought most ({rows[0][0]}) is named")
    if kind == "empty" and not re.search(r"(?<![a-z])(ma|wala|la2|no|none|didn't|haven't|never|0)(?![a-z])", text, re.IGNORECASE):
        found.append("a count of 0 says so (her forms: ma jebte X, ma fi wala fatoura ..., wala marra)")
    if kind != "list" and kind != "followup" and kind != "thin" and kind != "two" and LIST_ROWS[0] <= n <= LIST_ROWS[1] \
            and kind not in ("long", "price"):  # fmt: skip
        found += row_problems(job, text)
    if kind == "price":
        found += price_problems(job, text)
    if kind == "tax":
        said = [word for word in ("tax", "discount", "rounding") if not re.search(rf"(?i){word}", text)]
        if said:
            found.append(f"the number holds tax, discounts and rounding together: say all three (missing {said})")
    return found


_FIRST = re.compile(r"(?i)awal (?:marra|mara)|first")
_LATEST = re.compile(r"(?i)ekher (?:marra|mara)|latest|last")
_QUOTES = re.compile("[\"«»“”]")


def price_problems(job: dict, text: str) -> list[str]:
    """Batch 2 part B. The first price against the latest (her ruling, 2026-11-26: "awal marra (date) ..., ekher marra
    (date) ..."): both dates and both prices, said as the first and the last time; a single purchase is said as one.
    The cinema line exactly as printed, with its cinema and date, never a film title (her decision, 2026-11-26)."""
    columns, found = job["columns"], []
    if "first_date" in columns:
        row = dict(zip(columns, job["rows"][0]))
        currency = row["currency"] or "USD"
        for column in ("first_date", "latest_date"):
            if not _said_name("receipt_date", row[column], text):
                found.append(f"the {column.split('_')[0]} purchase's date is given")
        for column in (c for c in columns if c.startswith(("first_price", "latest_price"))):
            if answers.money(currency, row[column]) not in text:
                found.append(f"the {column.split('_')[0]} price {answers.money(currency, row[column])} is given")
        if not (_FIRST.search(text) and _LATEST.search(text)):
            found.append('it says it is the first time against the last time ("awal marra ... ekher marra ...")')
        if str(row["first_date"])[:10] == str(row["latest_date"])[:10] and not re.search(
                r"(?i)marra wa7de|mara wa7de|once|nafs el|same", text):  # fmt: skip
            found.append("one purchase in the period: say it is the same one")
    elif columns == ["receipt_date", "vendor", "item"]:
        for row in job["rows"]:
            if str(row[2]) not in text:
                found.append(f"the line as printed ({row[2]!r}) is given")
            if not _said_name("vendor", str(row[1]), text) or not _said_name("receipt_date", row[0], text):
                found.append(f"the cinema and the date of {row[0]} are given")
        if _QUOTES.search(text):
            found.append("no film title: show the line as printed")
    return sorted(set(found))


# --- older approved answers that contradict "every row named up to 29 rows" (her decision, 2026-11-26) ---

_AMONG = re.compile(r"(?i)(?<![a-z])(?:men|mn) (?:benon|baynon)(?![a-z])|(?<![a-z])among them(?![a-z])")
_SHOWN_MONEY = re.compile(r"\$\s?[\d,]+(?:\.\d+)?|[\d,]+\s?LBP")


def contradicts_every_row(answer_row: dict) -> bool:
    """An answer example (as in ANSWER_SOURCES) for a result of 6-29 rows (not cut off) that names only some rows:
    new_kinds Q8's count with up to 5 names ("men benon", "mn baynon", "among them"), or a category breakdown that
    names a category without its amount ("el ba2e 3al Household, Health w Shopping", "w ba3don Dining, ...").
    mix.py leaves these out; the sources stay as she approved them."""
    prompt, text = answer_row["messages"][0]["content"], answer_row["messages"][-1]["content"]
    rows = [line[len("Row: "):].split(" | ") for line in prompt.splitlines() if line.startswith("Row: ")]
    if not LIST_ROWS[0] <= len(rows) <= LIST_ROWS[1] or "- The result was cut off" in prompt:
        return False
    if _AMONG.search(text):
        return True
    columns = next((line[len("Result columns: "):].split(" | ") for line in prompt.splitlines()
                    if line.startswith("Result columns: ")), [])  # fmt: skip
    if columns[:1] != ["category"] or not any(c.startswith("total_spent") for c in columns):
        return False  # her Q3 for shares (M4: the top 3 percents) stays
    names = {row[0] for row in rows if row[0] != TAX}
    spots = sorted((m.start(), m.end()) for name in names
                   for m in re.finditer(rf"(?<![A-Za-z]){re.escape(name)}(?![A-Za-z])", text))  # fmt: skip
    for index, (_, end) in enumerate(spots):
        following = spots[index + 1][0] if index + 1 < len(spots) else len(text)
        if not _SHOWN_MONEY.search(text[end:following]):
            return True  # named, with no amount before the next category
    return False


def copied_names(job: dict, text: str) -> list[str]:
    """Shop, item or category names from an earlier turn that this query does not use (A1: copied words)."""
    from app.domain.assistant.answer_checks import _says  # noqa: PLC0415

    used = (job["ran_sql"] + " " + json.dumps(job["rows"], ensure_ascii=False)).lower()
    table = _table()
    used_shops = [shop for shop in table.shops if shop.lower() in used]
    copied = []
    for earlier in job["earlier"]:
        for shop, entry in table.shops.items():
            spellings = [shop, *entry.words]
            if shop in used_shops or any(_says(other, spellings) for other in used_shops):
                continue  # "Le Charcutier" shares "charcutier" with the query's Charcutier Aoun
            if _says(earlier, spellings) and _says(text, spellings):
                copied.append(shop)
    return [f"names {sorted(set(copied))} from an earlier turn, not what the query used"] if copied else []


def _test_references() -> tuple[str, ...]:
    found = []
    for path in sorted(EVALUATION_DATA.glob("*answers*.json")):
        for item in json.loads(path.read_text(encoding="utf-8")).get("answers", []):
            if item.get("reference"):
                found.append(item["reference"])
    return tuple(found)


TEST_REFERENCES = _test_references()


def copies_test(text: str, references: tuple[str, ...] = TEST_REFERENCES) -> str | None:
    for reference in references:
        if difflib.SequenceMatcher(None, text.lower(), reference.lower()).ratio() >= COPY_RATIO:
            return reference
    return None


def answer_problems(job: dict, text: str) -> list[str]:
    """Why an answer cannot be kept ([] when it can): the app's own checks, the stored answers' and the kind's."""
    from app.domain.assistant import answer as app_answers  # noqa: PLC0415
    from app.domain.assistant.errors import UnusableReply  # noqa: PLC0415

    found = []
    limit = LONG_LIMIT if len(job["rows"]) >= LIST_ROWS[0] else SHORT
    if not text.strip() or "\n" in text.strip() or len(text) > limit:
        found.append(f"empty, several lines or longer than {limit} characters")
    stored = answers_build.problems({**job, "kind": answers.layout(job["columns"]) or ""}, text)
    found += [p for p in stored if not p.startswith("empty, several lines")]
    result, today = result_of(job), date.fromisoformat(job["today"])
    rules = _rules()
    try:
        app_answers.check_numbers(text, [Decimal(n) for n in job["allowed"]], "the result")
        rules.check_answer(text, job["question"], result, today)
    except UnusableReply as error:
        if str(error) not in " ".join(found):
            found.append(f"the app: {error}")
    try:  # the model sees only the prompt: a number the app allows (an LBP column total) but the prompt never shows
        app_answers.check_numbers(text, app_answers.numbers_in(job["prompt"]), "the prompt")  # would be computed
    except UnusableReply as error:
        found.append(str(error))
    if rules.fix_answer(text, result, today) != text:
        found.append('the app would change its place words ("3al / la <shop>" -> "3and <shop>")')
    if bad := [word for word in NEVER if w._has(text, word)]:
        found.append(f"a form she ruled out: {bad}")
    found += kind_problems(job, text) + period_problems(job, text)
    if reference := copies_test(text):
        found.append(f"copies a test-set answer: {reference!r}")
    return found


@cache
def _rules():
    return build.SqlGlotQueryRules()


# --- variety: her forms rotated on purpose (vary-phrasing-deliberately), no sentence form in more than 2 answers ---

VARIANTS = {  # concept -> the approved forms rotated (her grammar notes; counted in the review file)
    "spent (man)": ("sarafet", "dafa3et"), "spent (woman)": ("sarafte", "dafa3te"),
    "bought (man)": ("jebet",), "bought (woman)": ("jebte",),
    "went (man)": ("rehet",), "went (woman)": ("rehte",),
    "neutral lead": ("el masruf", "el masrouf", "masarif", "fi "),
    "this month": ("hal shaher", "he el shaher", "hayda el shaher", "heda el shaher"),
    "last month": ("el shaher el madi", "ekher shaher", "el shaher li ata3", "el shaher li mara2"),
    "this year": ("hal sene", "hay el sene", "mn awal el sene"),
    # weeks (her message, 2026-11-26): jemaa and jem3a about half each; jema3 / jme3; jem3ten / jeme3tein
    "week": ("jem3a", "jemaa"), "weeks": ("jema3", "jme3"),
    "two weeks": ("jem3ten", "jeme3tein", "jeme3ten", "jem3tein"),
    "then": ("ba3da", "ba3den", "w ba3don"),
    "in all": ("bel majmou3", "ya3ne ta2riban", "total"),
    "at a shop": ("3and", "aand", "mn 3and", "mn"),
    "times": ("marra wa7de", "martain", "martein", "marrat"),
}  # fmt: skip
_MONEY = re.compile(r"\$[\d,]+(?:\.\d+)?|[\d,]+ LBP|\d+(?:\.\d+)?%")
_NUMBER = re.compile(r"(?<![\w.,])\d+(?![\w])")


def sentence_form(job: dict, text: str) -> str:
    """The answer with its data taken out (amounts, names, months, numbers) and any list of them made one LIST: what
    is left is its sentence form ("hal shaher sarafet: LIST.")."""
    form = _MONEY.sub("$", text)
    names = sorted({str(v) for r in job["rows"] for v in r if isinstance(v, str) and len(v) > 2
                    and v not in ("USD", "LBP") and not v[:1].isdigit()}, key=len, reverse=True)  # fmt: skip
    for name in names:
        form = re.sub(rf"(?i)(?<![a-z0-9]){re.escape(name)}(?![a-z0-9])", "N", form)
    form = re.sub(rf"\b({'|'.join(answers.MONTHS)})\b", "M", form)
    form = _NUMBER.sub("0", form)
    form = re.sub(r"\((?:\$|0|M|N|,| |w|and)+\)", "($)", form)  # "($1.65 w $1.75)" -> "($)"
    item = r"(?:N|M|0|\$|[\w'&-]+ \(\$\))(?: \(\$\)| \$| M| 0)*"
    form = re.sub(rf"{item}(?:(?:,|;)? (?:w |and |ba3da |then )?{item})+", "LIST", form)
    return re.sub(r"\s+", " ", form).strip().lower()


def form_counts(jobs: list[dict], written: dict[str, str]) -> Counter:
    by_id = {j["job_id"]: j for j in jobs}
    return Counter(sentence_form(by_id[k], v) for k, v in written.items() if k in by_id)


def variant_counts(texts) -> dict[str, Counter]:
    out = {}
    for concept, forms in VARIANTS.items():
        out[concept] = Counter({f: sum(1 for t in texts if re.search(rf"(?<![a-z0-9]){re.escape(f.strip())}(?![a-z0-9])", t.lower()))
                                for f in forms})  # fmt: skip
    return out


# --- the written answers, her review, replay ---


def read_written(path: Path = ANSWERS_FILE) -> dict[str, dict]:
    """{job_id: {"answer": ..., "flag": ...}} (a bare string has no flag)."""
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {k: v if isinstance(v, dict) else {"answer": v, "flag": ""} for k, v in raw.items()}


def check_all(jobs: list[dict], written: dict[str, dict]) -> dict[str, list[str]]:
    """Every written answer's problems, the batch's ones (a sentence form in more than 2 answers) included."""
    by_id = {j["job_id"]: j for j in jobs}
    bad = {}
    for job_id, value in written.items():
        if job_id not in by_id:
            bad[job_id] = ["no such job"]
            continue
        if found := answer_problems(by_id[job_id], value["answer"]):
            bad[job_id] = found
    texts = {k: v["answer"] for k, v in written.items() if k in by_id}
    forms = form_counts(jobs, texts)
    for job_id, text in texts.items():
        form = sentence_form(by_id[job_id], text)
        if forms[form] > MOST_FORMS:
            bad.setdefault(job_id, []).append(f"its sentence form is in {forms[form]} answers (at most {MOST_FORMS}): {form!r}")
    doubled = doubled_by_default(jobs, written)
    for job_id, text in texts.items():
        if by_id[job_id]["language"] != "english" and (words := [w_ for w_ in doubled if _token(w_, text)]):
            bad.setdefault(job_id, []).append(f"doubled more often than single across the answers: {words}")
    return bad


_DOUBLE = re.compile(r"([b-df-hj-np-tv-z])\1")  # consonants: "aa", "ee", "oo" are how vowels and 3 are typed
LOANWORDS = ("dollar", "dollars", "week")  # said as in English


def _token(word: str, text: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", text.lower()) is not None


def _tokens(job: dict, text: str) -> list[str]:
    """The Arabizi words of an answer: not money, not a name or item from its rows."""
    data = " ".join([job["question"], job["ran_sql"], *(str(v) for r in job["rows"] for v in r if isinstance(v, str))])
    named = set(re.findall(r"[a-z0-9]+", data.lower())) | set(LOANWORDS)
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in named and not t.isdigit()]


def doubled_by_default(jobs: list[dict], written: dict[str, dict]) -> list[str]:
    """Her rule (2026-11-26, after "farrouj"): single letters at least as often as doubled ones, never doubled by
    default. A doubled word (marra, tammouz) used more often in the Arabizi answers than its single-letter form
    (mara, tamouz) is returned."""
    by_id = {j["job_id"]: j for j in jobs}
    counts = Counter()
    for job_id, value in written.items():
        if job_id in by_id and by_id[job_id]["language"] != "english":
            counts.update(_tokens(by_id[job_id], value["answer"]))
    found = []
    for word, n in counts.items():
        if _DOUBLE.search(word):
            single = _DOUBLE.sub(r"\1", word)
            if single != word and n > counts[single] and n >= 2:
                found.append(word)
    return sorted(found)


def _rows_shown(job: dict, most: int = 6) -> str:
    shown = " / ".join(" | ".join("null" if c is None else str(c) for c in r) for r in job["rows"][:most])
    return shown + (f" ... ({len(job['rows'])} rows)" if len(job["rows"]) > most else "")


def review(jobs: list[dict], written: dict[str, dict]) -> str:
    bad = check_all(jobs, written)
    flagged, rest = [], defaultdict(list)
    for job in jobs:
        value = written.get(job["job_id"])
        if value is None:
            flagged.append(f"- `{job['job_id']}` ⚠ no answer written: {job['question']}")
            continue
        earlier = f" (after: {' / '.join(job['earlier'])})" if job["earlier"] else ""
        line = (f"- `{job['job_id']}` ({job['language']}, {job['gender']}, {len(job['rows'])} rows) Q: {job['question']}"
                f"{earlier} -> **{value['answer']}**")  # fmt: skip
        why = ([value["flag"]] if value.get("flag") else []) + bad.get(job["job_id"], [])
        if why:
            flagged.append(f"{line}  [{_rows_shown(job)}]  ⚠ {'; '.join(why)}")
        else:
            rest[job["kind"]].append(line)
    texts = [v["answer"] for k, v in written.items()]
    counts = Counter(j["kind"] for j in jobs if j["job_id"] in written)
    languages = Counter((j["kind"], j["language"]) for j in jobs if j["job_id"] in written)
    out = ["# Fine-tune 6: answers to review (name only the wrong lines; silence = approved)", "",
           f"{len(written)} answers: " + ", ".join(f"{k} {counts[k]}" for k in KINDS if counts[k]) + ".",
           "Languages: " + ", ".join(f"{k}/{lang} {n}" for (k, lang), n in sorted(languages.items())) + ".", "",
           f"## Flagged ({len(flagged)}): my ⚠ (Arabizi I am not sure of) first, with why", "", *flagged, ""]  # fmt: skip
    for kind in KINDS:
        if rest[kind]:
            out += [f"## {kind} ({len(rest[kind])})", "", *rest[kind], ""]
    out += ["## The variant table (uses per form)", ""]
    out += [f"- {concept}: " + ", ".join(f"{f.strip()} {n}" for f, n in c.items()) for concept, c in variant_counts(texts).items()]
    out += ["", "Week spellings by kind (her message of 2026-11-26: jemaa and jem3a about half each, no spelling mostly in "
            "one kind):", ""]  # fmt: skip
    out += [f"- {spelling}: " + (", ".join(f"{k} {n}" for k, n in sorted(kinds.items())) or "0")
            for spelling, kinds in week_spellings(jobs, written).items()]  # fmt: skip
    return "\n".join(out) + "\n"


WEEK_SPELLINGS = ("jem3a", "jemaa", "jema3", "jme3", "jem3ten", "jeme3tein", "jeme3ten", "jem3tein")


def week_spellings(jobs: list[dict], written: dict[str, dict]) -> dict[str, Counter]:
    """Each week spelling's uses in the answers, by kind."""
    kinds = {j["job_id"]: j["kind"] for j in jobs}
    return {spelling: Counter(kinds[k] for k, v in written.items() if k in kinds and w._has(v["answer"], spelling))
            for spelling in WEEK_SPELLINGS}  # fmt: skip


def replay(reviewed_file: Path = REVIEWED, jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR) -> dict:
    jobs = read_jobs(jobs_file)
    planned = {j["job_id"]: j for j in plan()}
    by_id = {j["job_id"]: j for j in jobs}
    for job in jobs:
        if job["job_id"] not in planned or any(job[k] != planned[job["job_id"]][k] for k in planned[job["job_id"]]):
            raise AnswersError(f"{job['job_id']}: the saved jobs are not the plan: prepare again")
    reviewed = json.loads(reviewed_file.read_text(encoding="utf-8"))
    gone = left_out()
    out, left = {"train": [], "validation": []}, Counter()
    for job_id, text in reviewed.items():
        if text is None:
            left["dropped"] += 1
            continue
        if job_id not in by_id and any(e.startswith(f"{job_id}:") for e in gone):
            left["source no longer locked"] += 1
            continue
        if job_id not in by_id:
            raise AnswersError(f"{job_id}: reviewed but not prepared")
        job = by_id[job_id]
        if found := answer_problems(job, text):
            raise AnswersError(f"{job_id}: {text!r}: {'; '.join(found)}")
        out[job["split"]].append({
            "messages": [{"role": "user", "content": job["prompt"]}, {"role": "assistant", "content": text}],
            "labels": {"template": "ANSWER", "kind": "answer", "result": f"ft6 {job['kind']}", "language": job["language"],
                       "user": job["user"], "split": job["split"], "spec": f"ft6-answer-{job_id}",
                       "source_spec": job["spec"], "source_template": job["template"], "gender": job["gender"],
                       "job_id": job_id, "part": "ft6_answers", "rows": len(job["rows"])}})  # fmt: skip
    left["not reviewed"] = len(set(by_id) - set(reviewed))
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"answers_{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                        encoding="utf-8")  # fmt: skip
    return {split: len(rows) for split, rows in out.items()} | {"left out": dict(left)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--check", "--review", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.prepare:
        print(json.dumps(prepare(), indent=1, ensure_ascii=False))
    elif args.check:
        jobs, written = read_jobs(), read_written()
        gone = left_out()
        written = {k: v for k, v in written.items() if not any(e.startswith(f"{k}:") for e in gone)}
        bad = check_all(jobs, written)
        print(json.dumps({"jobs": len(jobs), "written": len(written), "left out": gone, "failing": bad}, indent=1,
                         ensure_ascii=False))  # fmt: skip
    elif args.review:
        REVIEW_FILE.parent.mkdir(parents=True, exist_ok=True)
        REVIEW_FILE.write_text(review(read_jobs(), read_written()), encoding="utf-8")
        print("written", REVIEW_FILE)
    else:
        print(json.dumps(replay(), indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
