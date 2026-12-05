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
import sys
import tempfile
from collections import Counter
from pathlib import Path

from research.dataset import ft7_mix as m7
from research.dataset.mix import DATA_DIR

FILES = {"A": "held_out.json", "C": "held_out_c.json", "D": "held_out_d.json"}
OUT_DIR = DATA_DIR / "her"


def gold_of(question) -> str | None:
    """The first accepted answer as the model should write it, or None when a CLARIFY / REPLY has no text."""
    first = question.accept[0]
    if first.sql is not None:
        return first.sql
    if first.reply is not None and first.reply.value == "unsupported":
        return "UNSUPPORTED"
    return question.reply_text  # "CLARIFY: ..." / "REPLY: ..." as the set gives it, or None


def questions_of(path: Path) -> tuple[dict, list]:
    from research.evaluation.ft5_sets import load_behaviours, load_chats, load_users  # noqa: PLC0415

    data = json.loads(path.read_text(encoding="utf-8"))
    found = [turn for chat in load_chats(path) for turn in chat.turns] if data.get("chats") else []
    found += load_behaviours(path) if data.get("questions") else []
    return load_users(path), found


def build(blind: Path = m7.BLIND, out_dir: Path = OUT_DIR) -> dict:
    from app.domain.assistant.errors import QueryFailed, QueryRejected, UnsafeQuery  # noqa: PLC0415
    from app.infrastructure.sql.query_rules import SqlGlotQueryRules  # noqa: PLC0415
    from app.infrastructure.sql.sql_guard import SqlGlotGuard  # noqa: PLC0415
    from research.dataset.catalogue import BATCH3_EXTENSION, BATCH4_EXTENSION, load_catalogue  # noqa: PLC0415
    from research.evaluation.ft5_run import _gender_of, _prompt_of, _remove, seeded  # noqa: PLC0415
    from research.evaluation.expected_model import ExpectedAnswersModel  # noqa: PLC0415
    from research.evaluation.wiring import load_settings  # noqa: PLC0415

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
                try:
                    for question in mine:
                        gold = gold_of(question)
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
                        rows.append({"messages": [{"role": "user", "content": _prompt_of(run, question, question.history)},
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
