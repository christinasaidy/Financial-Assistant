"""Her own sentences as training lines (her decision of 2026-12-05).

    "the actual test is me chatting with it not u witholding words from it in training it sucks at arabic it needs
    all the help it can get" / "my sentences are the closest to how people talk in lebanon"

Until then her sentences (fyp_blind: held-out A, C and her ft7 chat D) were kept out of training as blind tests, so
the model never learned her constructions ("aktar shi def3a ha2o" had 0 lines). Each question and chat turn becomes a
line on the user it was written for (seeded as the evaluation seeds it, the same names and "today"), exactly as she
wrote it, its earlier turns as the history the test gives, and its first accepted answer as the gold: the SQL as
written (CURRENT_DATE kept), "UNSUPPORTED", or the turn's own CLARIFY / REPLY text. Every SQL gold is run on the
seeded user through the app's guard and rules before it is kept. Held-out B (tweets, licence unknown) stays out.

    python -m research.dataset.her_lines   # -> data/her/lines_train.jsonl, and the turns that still need a text
"""

import json
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

from research.dataset import ft7_mix as m7
from research.dataset.mix import DATA_DIR

FILES = {"A": "held_out.json", "C": "held_out_c.json", "D": "held_out_d.json"}
OUT_DIR = DATA_DIR / "her"


_USD = ((re.compile(r"SUM\(total\) AS total_spent(?!, SUM)"), "SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd"),
        (re.compile(r"SUM\(line_total\) AS total_spent(?!, SUM)"),
         "SUM(line_total) AS total_spent, SUM(line_total_usd) AS total_spent_usd"),
        (re.compile(r"SUM\(amount\) AS total_spent(?!, SUM)"), "SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd"))
_DATES = re.compile(r"receipt_date [<>]=? '\d{4}-\d{2}-\d{2}'")
LAST_RECEIPT = "(SELECT receipt_id FROM receipts{} ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1)"
# The tests' answers are checked by their results, so some leave out what every training line has (the USD column,
# the date and shop of a price): these are written the way the training lines write them (the dataset's builders, or
# their one fixed form), with the question's own dates. (builder, argument, period, shop); a period "dates" is the
# accepted answer's explicit dates.
TRAINING_FORM = {
    "C11.1": ("howoften", "potatoes", "", ""), "C11.4": ("latest", "parsley", "", ""),
    "C24.1": ("latest", "espresso", "", ""), "B23": ("latest", "cake", "", ""),
    "C28.3": ("list", "", "dates", ""), "C34.3": ("item_usd", "taxi ride", "l2w", ""),
    "B31": ("shopoften", "Medco", "", ""), "B46": ("nshops", "", "dates", ""), "B48": ("places", "", "dates", ""),
    "D04.7": ("whyspent", "sparkling water", "", ""), "D05.2": ("whyspent", "sparkling water", "", ""),
    "B20": "SELECT MAX(receipt_date) AS last_time FROM receipts WHERE vendor = 'Sushi Co'",
    "B21": ("SELECT receipt_date, vendor, currency, total, total_usd FROM receipts WHERE vendor = 'Kababji' "
            "ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1"),
    "B22": ("SELECT receipt_date, item_name, currency, line_total FROM purchases WHERE receipt_id = "
            + LAST_RECEIPT.format(" WHERE vendor = 'Hibou'")),
    "K07": "SELECT receipt_date, item_name, currency, line_total FROM purchases WHERE receipt_id = " + LAST_RECEIPT.format(""),
    "K29": ("SELECT item_name, MIN(receipt_date) AS first_date FROM purchases GROUP BY item_name HAVING MIN(receipt_date) "
            ">= date_trunc('year', CURRENT_DATE) ORDER BY first_date"),
}  # fmt: skip


def gold_of(question, data=None) -> str | None:
    """Her question's gold as the training lines write it, or None when a CLARIFY / REPLY has no text."""
    first = question.accept[0]
    if first.sql is not None:
        form = TRAINING_FORM.get(question.id)
        if isinstance(form, str):
            return form
        if form is not None:
            from research.dataset import ft6_chats as c  # noqa: PLC0415
            from research.dataset import ft8_chats  # noqa: F401, PLC0415  (whyspent)

            builder, arg, period, shop = form
            condition = (" AND ".join(_DATES.findall(first.sql)) if period == "dates"
                         else c.period_sql(period, data.today) if period else "")  # fmt: skip
            return c.BUILDERS[builder](arg, condition, shop, data)
        sql = first.sql
        for pattern, new in _USD:
            sql = pattern.sub(new, sql)
        return sql
    if first.reply is not None and first.reply.value == "unsupported":
        return "UNSUPPORTED"
    # "CLARIFY: ..." / "REPLY: ..." as the set gives it, or one of her approved replies, or None
    return question.reply_text or TEXTS.get(question.id)


# The turns whose test gives only the kind of reply: her approved texts, in the user's form (H1 is a woman, T2 a man).
# Thanks: her ft7 / ft8 replies to a woman; the end of the month alone: batch 5's e-ask-37 (a man).
TEXTS = {"S14a": "REPLY: Wala yhemmik! Ana hon eza fi shi tene.", "S14b": "REPLY: Wala yhemmik, nhar sa3id!",
         "S14c": "REPLY: Wala yhemmik! Eza fi shi tene ana hon.", "S14d": "REPLY: Wala yhemmik! Ana hon eza fi shi tene.",
         "S14e": "REPLY: Wala yhemmik, nhar sa3id!", "B37": "CLARIFY: azdak ekher 10 iyem mn hal shaher?"}  # fmt: skip


# Her typos that are not words (her review of 2026-12-05: "shopera is not a word, I misspelled shopping")
TYPOS = {"aal shopera": "aal shopping"}


def her_typos(prompt: str) -> str:
    for typo, word in TYPOS.items():
        prompt = prompt.replace(typo, word)
    return prompt


def questions_of(path: Path) -> tuple[dict, list]:
    from research.evaluation.ft5_sets import load_behaviours, load_chats, load_users  # noqa: PLC0415

    data = json.loads(path.read_text(encoding="utf-8"))
    found = [turn for chat in load_chats(path) for turn in chat.turns] if data.get("chats") else []
    found += load_behaviours(path) if data.get("questions") else []
    return load_users(path), found


def test_users(blind: Path = m7.BLIND) -> dict[int, object]:
    """user number -> the user her lines were written on, as build() seeds it (history_results seeds them again to put
    each earlier query's result in the history)."""
    from research.dataset.catalogue import BATCH3_EXTENSION, BATCH4_EXTENSION, load_catalogue  # noqa: PLC0415
    from research.evaluation.ft5_sets import make_test_user  # noqa: PLC0415

    catalogue = load_catalogue(extension=(BATCH3_EXTENSION, BATCH4_EXTENSION))
    found = {}
    for file in FILES.values():
        users, _ = questions_of(blind / file)
        for user in users.values():
            found[user.number] = make_test_user(user, catalogue)
    return found


def build(blind: Path = m7.BLIND, out_dir: Path = OUT_DIR) -> dict:
    from app.domain.assistant.errors import QueryFailed, QueryRejected, UnsafeQuery  # noqa: PLC0415
    from app.infrastructure.sql.query_rules import SqlGlotQueryRules  # noqa: PLC0415
    from app.infrastructure.sql.sql_guard import SqlGlotGuard  # noqa: PLC0415
    from research.dataset.catalogue import BATCH3_EXTENSION, BATCH4_EXTENSION, load_catalogue  # noqa: PLC0415
    from research.evaluation.ft5_run import _gender_of, _prompt_of, _remove, seeded  # noqa: PLC0415
    from research.evaluation.expected_model import ExpectedAnswersModel  # noqa: PLC0415
    from research.evaluation.ft5_sets import make_test_user  # noqa: PLC0415
    from research.evaluation.wiring import load_settings  # noqa: PLC0415
    from research.dataset.templates import UserData  # noqa: PLC0415

    settings, guard, rules = load_settings(), SqlGlotGuard(), SqlGlotQueryRules()
    catalogue = load_catalogue(extension=(BATCH3_EXTENSION, BATCH4_EXTENSION))
    rows, report, needs_text, refused = [], Counter(), [], []
    for name, file in FILES.items():
        users, questions = questions_of(blind / file)
        by_user: dict[str, list] = {}
        for question in questions:
            by_user.setdefault(question.user, []).append(question)
        for key, mine in by_user.items():
            with tempfile.TemporaryDirectory() as storage:
                run = seeded(settings, ExpectedAnswersModel([]), users[key], Path(storage), catalogue)
                data = UserData(make_test_user(users[key], catalogue), catalogue)
                try:
                    for question in mine:
                        gold = gold_of(question, data)
                        if gold is None:
                            needs_text.append({"set": name, "id": question.id, "question": question.question,
                                               "form": question.accept[0].reply.value})  # fmt: skip
                            continue
                        if gold.lstrip().upper().startswith(("SELECT", "WITH")):
                            try:
                                run.evaluation.assistant.run_query(run.user_id, rules.prepare(guard.check(gold),
                                                                                              run.names, run.user.today))  # fmt: skip
                            except (UnsafeQuery, QueryRejected, QueryFailed) as exc:
                                refused.append({"set": name, "id": question.id, "problem": str(exc)[:200]})
                                continue
                        rows.append({"messages": [{"role": "user", "content": her_typos(_prompt_of(run, question, question.history))},
                                                  {"role": "assistant", "content": gold}],
                                     "labels": {"spec": f"her-{name}-{question.id}", "source": f"her/{name}",
                                                "kind": gold.split(":")[0].lower() if gold[:1] in "CRU" else "sql",
                                                "template": "her", "language": question.language,
                                                "user": users[key].number, "gender": _gender_of(run).value,
                                                "history": len(question.history)}})  # fmt: skip
                        report[name] += 1
                finally:
                    _remove(run.evaluation, run.user_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "lines_train.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                               encoding="utf-8")  # fmt: skip
    (out_dir / "needs_text.json").write_text(json.dumps(needs_text, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"lines": dict(report), "need a CLARIFY / REPLY text": len(needs_text), "refused by the app": refused}


def main() -> int:
    print(json.dumps(build(), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
