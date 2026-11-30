"""Fine-tune 6: the app's checks on a gold with no database (2026-11-30, while the test database did not exist).

A line checked here ran the same checks the app's SQL step runs before it touches the database, and nothing after them:
  SQL      guard.check, rules.prepare, rules.check_dates, rules.check_meaning (the SQL is not executed: no rows seen);
  CLARIFY  check_numbers, rules.check_question_back, rules.check_reply;
  REPLY    check_numbers, rules.check_reply;
the user's names are the ones in a stored row of that user (items, shops, categories) with the user's brands, and today
is the user's own. A job written this way says `"checked": "offline"` in its outcome; `ft6_judgement --prepare` (the
database) writes the full job in its place, nothing else changes.
"""

import json
from collections import Counter
from dataclasses import asdict
from functools import cache
from pathlib import Path

from research.dataset import brand_golds, build
from research.dataset import ft6_requests as r
from research.dataset import ft6_words as w
from research.dataset.rerender import read_prompt
from research.dataset.user_brands import brands_of
from research.dataset.users import gender_of

OFFLINE = "offline"


@cache
def _stored_names() -> dict[int, object]:
    """The first stored prompt of every user: its item, shop and category lines (what the app lists for that user)."""
    found: dict[int, object] = {}
    for path in brand_golds.stored_files():
        with Path(path).open(encoding="utf-8") as handle:
            for line in handle:
                if '"user"' not in line:
                    continue
                row = json.loads(line)
                user = row.get("labels", {}).get("user")
                if not isinstance(user, int) or user in found:
                    continue
                try:
                    found[user] = read_prompt(row["messages"][0]["content"]).names
                except Exception:  # noqa: BLE001  (a row whose prompt is not in today's form)
                    continue
    return found


def names_of(user: int):
    """The user's UserNames as a stored row lists them, with the user's brands (the brands line)."""
    from app.domain.assistant.prompt import UserNames  # noqa: PLC0415

    stored = _stored_names().get(user)
    if stored is None:
        raise r.DraftError(f"user {user} has no stored row to read the names from")
    return UserNames(list(stored.items), list(stored.vendors), list(stored.categories), list(brands_of(user)))


@cache
def item_categories(user: int) -> dict[str, str]:
    """The category the user's own lines give each item (the one on most of its lines): the meaning check's source."""
    count: dict[str, Counter] = {}
    for _, line in w.user_data(user).lines:
        count.setdefault(line.item, Counter())[line.category] += 1
    return {item: c.most_common(1)[0][0] for item, c in count.items()}


@cache
def _tools():
    return build.SqlGlotGuard(), build.SqlGlotQueryRules()


def problems(user: int, question: str, history: list[tuple[str, str]], gold: str) -> list[str]:
    """What the app's checks say about this gold (an empty list: it passes). `history` is (question, reply) turns."""
    from app.application.assistant.assistant_service import CLARIFY_COUNTS  # noqa: PLC0415
    from app.domain.assistant import answer as answers  # noqa: PLC0415
    from app.domain.assistant.prompt import Exchange  # noqa: PLC0415

    guard, rules = _tools()
    names, today, gender = names_of(user), w.user_data(user).today, gender_of(user)
    earlier = [Exchange(q, text) for q, text in history]
    try:
        if gold == "UNSUPPORTED":
            return []
        if gold.startswith(("CLARIFY: ", "REPLY: ")):
            form, text = gold.split(": ", 1)
            allowed = answers.numbers_in(question)
            if form == "CLARIFY":
                allowed = [*allowed, *CLARIFY_COUNTS]
            answers.check_numbers(text, allowed, "the question")
            if form == "CLARIFY":
                rules.check_question_back(text, question, earlier, names)
            checked = rules.check_reply(form.lower(), text, question, earlier, gender)
            return [] if checked == text else [f"check_reply would change it to: {checked}"]
        written = guard.check(gold)
        sql = rules.prepare(written, names, today)
        asked = "\n".join([*(q for q, _ in history), question])
        rules.check_dates(sql, asked, today)
        rules.check_meaning(written, question, earlier, names, today, item_categories(user))
        return []
    except Exception as exc:  # noqa: BLE001  (every refusal of the app's is an exception)
        return [f"{type(exc).__name__}: {exc}"]


def offline_job(draft: r.Draft, gold: str, history: list[tuple[str, str]]) -> dict:
    """The job r.prepare would write, with the checks above in place of the model run and the database."""
    problem = problems(draft.user, draft.question, history, gold)
    names = names_of(draft.user)
    form = draft.form
    outcome = {"attempts": 1, "problems": problem, "rows": None, "form": form,
               "text": gold.split(": ", 1)[1] if form in ("CLARIFY", "REPLY") else None,
               "passed": not problem, "checked": OFFLINE}  # fmt: skip
    return {**asdict(draft), "gold_reply": gold, "names": asdict(names), "today": w.user_data(draft.user).today.isoformat(),
            "screen_found": r.screen_of(draft.question), "shown": None, "outcome": outcome,
            **({"history": [[q, text, "(the answer)"] for q, text in history]} if draft.after else {})}  # fmt: skip
