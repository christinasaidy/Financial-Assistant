"""Fine-tune 5's frozen test sets (design approved by the user on 2026-11-23: data/ft5_design.md).

Four sets, all asked as synthetic test users that no training split uses (900-999):
- chats (data/ft5_chats.json): multi-turn chats; every turn is asked with the earlier turns' GOLD replies as history;
- names (data/ft5_names.json): 30 questions asked twice on the same receipts, once with the catalogue's shop names
  (control) and once with every printed shop renamed to a held-out made-up name (`shop_names.HELD_OUT`);
- behaviours (data/ft5_behaviours.json): single questions, one behaviour each;
- answers (data/ft5_answers.json): the answer step only (rows -> reply text).
The sets were written without seeing any training data, so they test what was learned, not what was remembered.

A test user is a `research.dataset.users` user made with the batch-3 + batch-4 catalogue on a fixed today, so its
receipts are the same on every run. Gold SQL is compared by its RESULT (scoring.py); `checks` add ft5's stricter
checks (ft5_scoring.py).
"""

import hashlib
import json
import re
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

from app.domain.assistant.prompt import Exchange, Gender

from research.dataset.periods import THIS_WEEK, THIS_YEAR
from research.dataset.users import TEST_USERS
from research.evaluation.questions import DATA_DIR, Accepted, PilotQuestion, _accepted, expand

USERS_FILE = DATA_DIR / "ft5_users.json"
CHATS_FILE = DATA_DIR / "ft5_chats.json"
NAMES_FILE = DATA_DIR / "ft5_names.json"
BEHAVIOURS_FILE = DATA_DIR / "ft5_behaviours.json"
ANSWERS_FILE = DATA_DIR / "ft5_answers.json"
FREEZE_FILE = DATA_DIR / "ft5_freeze.json"
SET_FILES = (USERS_FILE, CHATS_FILE, NAMES_FILE, BEHAVIOURS_FILE, ANSWERS_FILE)

TEST_USER_NUMBERS = TEST_USERS  # 900-999, reserved for tests in research/dataset/users.py
LANGUAGES = ("en", "arabizi", "mixed")
GENDERS = {"woman": Gender.WOMAN, "man": Gender.MAN, "not given": Gender.NOT_GIVEN}
# Never in a test line (her rejected spellings, 2026-11-14 to 2026-11-23).
REJECTED = ("li fet", "fetou", "jem3at", "defe3t", "ekhirin", "sarle spent", "baskawit", "li mar2o", "sakin", "3alla2at",
            "el 3afu", "shtret", "3elka", "kallefetne", "kallefoune", "sarfet", "man2ish", "b2otlob", "sraft",
            "ba2it el jem3a", "trimestre", "quarter el tene", "shaher shaher")  # fmt: skip
EXTRA_PLACEHOLDERS = {"{THIS_YEAR}": THIS_YEAR, "{THIS_WEEK}": THIS_WEEK}


class SetError(ValueError):
    pass


@dataclass(frozen=True)
class Checks:
    exact_columns: bool = False  # the result must have exactly the gold's columns ("bel dollar", "bel lira")
    clarify_names: tuple[str, ...] = ()  # a CLARIFY must name each of these (the pharmacy ruling)
    reply_not: tuple[str, ...] = ()  # a REPLY / CLARIFY must hold none of these (her ft7 chat: the stock replies)
    reply_any: tuple[str, ...] = ()  # a REPLY must hold at least one of these (a birthday gets "yen3ad" or ...)
    not_repeat: bool = False  # a REPLY must not repeat a reply already in the history (ft13 copied its own)


@dataclass(frozen=True)
class TestUser:
    key: str
    number: int
    today: date
    speaker: str  # woman, man or not given: how the user's own questions are worded
    rename: dict[str, str] = field(default_factory=dict)  # catalogue shop -> held-out name (names set only)
    base: str | None = None  # the user this one renames
    extra: tuple = ()  # receipts the user is given on top of the generated ones (the held-out test, 2026-11-28)


@dataclass(frozen=True)
class Ft5Question(PilotQuestion):
    user: str = ""
    behaviour: str = ""
    checks: Checks = Checks()
    expect_empty: bool = False  # the only way a gold may return nothing
    chat: str | None = None
    turn: int = 0
    pair: str | None = None  # names set: the pair id, the same for both sides
    side: str | None = None  # names set: "control" or "held_out"
    tags: tuple[str, ...] = ()  # e.g. "lower_case", "no_accent"
    reply_text: str | None = None  # a CLARIFY / REPLY turn's own text, as later turns see it


@dataclass(frozen=True)
class Chat:
    id: str
    user: str
    language: str
    behaviours: tuple[str, ...]
    turns: tuple[Ft5Question, ...]


@dataclass(frozen=True)
class AnswerItem:
    id: str
    user: str
    question: str
    language: str
    gender: Gender
    sql: str
    must: tuple[str, ...]  # facts the answer must state, as written ("$23.95", "Carrefour"); "a|b" = either
    reference: str  # an answer that passes every check (the expected stand-in replies with it)
    behaviour: str = ""


# --- users ---


def load_users(path: Path = USERS_FILE) -> dict[str, TestUser]:
    data = json.loads(path.read_text(encoding="utf-8"))
    users = {}
    for key, entry in data["users"].items():
        base = entry.get("base")
        if base is not None:
            origin = data["users"][base]
            entry = {**origin, **entry}
        number = int(entry["number"])
        if number not in TEST_USER_NUMBERS:
            raise SetError(f"{key}: test users are numbered 900-999, not {number}")
        if entry["speaker"] not in GENDERS:
            raise SetError(f"{key}: unknown speaker {entry['speaker']}")
        today = date.fromisoformat(entry["today"])
        users[key] = TestUser(key, number, today, entry["speaker"], dict(entry.get("rename", {})), base,
                              tuple(_extra_receipt(item, today, key) for item in entry.get("extra", ())))  # fmt: skip
    return users


def _extra_receipt(item: dict, today: date, key: str):
    """A receipt written into the users file: {"days_ago", "shop", "category", "lines": [{"item", "price", ...}]}.
    A test whose situations name a shop, a thing and a day needs a user who has exactly those receipts."""
    from datetime import timedelta
    from decimal import Decimal

    from research.dataset.users import PlannedLine, PlannedReceipt

    if not item.get("lines") or int(item["days_ago"]) < 0:
        raise SetError(f"{key}: an extra receipt needs lines and a day that has come")
    lines = []
    for line in item["lines"]:
        quantity, price = Decimal(str(line.get("quantity", 1))), Decimal(str(line["price"]))
        size = line.get("size_amount")
        lines.append(PlannedLine(line["item"], line.get("brand"), Decimal(str(size)) if size is not None else None,
                                 line.get("size_unit"), quantity, price, quantity * price, line.get("category")))
    return PlannedReceipt(today - timedelta(days=int(item["days_ago"])), item["shop"], item.get("currency", "USD"),
                          sum((line.line_total for line in lines), Decimal(0)), item["category"], tuple(lines))


def make_test_user(user: TestUser, catalogue):
    """The synthetic user with its fixed today, and its shops renamed when it is a held-out-names user."""
    from research.dataset.users import make_user

    planned = make_user(catalogue, user.number, user.today)
    if user.extra:
        receipts = tuple(sorted(planned.receipts + user.extra, key=lambda r: r.day))
        planned = replace(planned, receipts=receipts, shops=tuple(sorted({r.shop for r in receipts})),
                          items=tuple(sorted({line.item for r in receipts for line in r.lines})))
    if not user.rename:
        return planned
    unknown = set(user.rename) - set(planned.shops)
    if unknown:
        raise SetError(f"{user.key}: renames shops the user does not have: {sorted(unknown)}")
    receipts = tuple(replace(r, shop=user.rename.get(r.shop, r.shop)) for r in planned.receipts)
    return replace(planned, shops=tuple(sorted(user.rename.get(s, s) for s in planned.shops)), receipts=receipts)


def renamed(text: str, rename: dict[str, str]) -> str:
    """A gold SQL or reply with each renamed shop's quoted name swapped (longest names first)."""
    for old in sorted(rename, key=len, reverse=True):
        text = text.replace(_quoted(old), _quoted(rename[old]))
    return text


# --- placeholders ---


def expand_sql(sql: str) -> str:
    for placeholder, condition in EXTRA_PLACEHOLDERS.items():
        sql = sql.replace(placeholder, condition)
    return expand(sql)


# --- the sets ---


MAX_CHAT_TURNS = 7  # 6 earlier turns, the app's history (DEFAULT_HISTORY_EXCHANGES); was 5 before her ft7 chat test


def load_chats(path: Path = CHATS_FILE) -> list[Chat]:
    data = json.loads(path.read_text(encoding="utf-8"))
    chats = []
    for entry in data["chats"]:
        language = _language(entry["language"], entry["id"])
        history: list[Exchange] = []
        turns = []
        for number, turn in enumerate(entry["turns"], 1):
            ident = f"{entry['id']}.{number}"
            question = _question(turn, ident, entry["user"], turn.get("language", language), tuple(history))
            turns.append(replace(question, chat=entry["id"], turn=number))
            history.append(Exchange(turn["question"], _history_reply(turn, question, ident)))
        if not 2 <= len(turns) <= MAX_CHAT_TURNS:
            raise SetError(f"{entry['id']}: a chat has 2 to {MAX_CHAT_TURNS} turns, not {len(turns)}")
        chats.append(Chat(entry["id"], entry["user"], language, tuple(entry.get("behaviours", ())), tuple(turns)))
    _unique([c.id for c in chats], "chat")
    return chats


def load_behaviours(path: Path = BEHAVIOURS_FILE) -> list[Ft5Question]:
    data = json.loads(path.read_text(encoding="utf-8"))
    questions = [_question(entry, entry["id"], entry["user"], entry["language"]) for entry in data["questions"]]
    _unique([q.id for q in questions], "question")
    return questions


def load_names(path: Path = NAMES_FILE, users: dict[str, TestUser] | None = None) -> list[Ft5Question]:
    """Each pair as two questions: the control side on `control_user`, the held-out side on `held_out_user`, whose
    gold is the control gold with the shops renamed."""
    data = json.loads(path.read_text(encoding="utf-8"))
    users = users if users is not None else load_users()
    control, held = data["control_user"], data["held_out_user"]
    rename = users[held].rename
    if not rename or users[held].base != control:
        raise SetError("The held-out user must rename the control user's shops")
    questions = []
    for entry in data["pairs"]:
        checks = dict(entry.get("checks", {}))
        held_names = checks.pop("clarify_names_held_out", None)  # the held-out shops' names, as a CLARIFY says them
        entry = {**entry, "checks": checks}
        base = _question(entry, f"{entry['id']}c", control, entry["language"], question=entry["control"])
        questions.append(replace(base, pair=entry["id"], side="control"))
        held_entry = {**entry, "accept": [_renamed_accept(a, rename) for a in entry["accept"]]}
        if "clarify_names" in checks:
            if held_names is None:
                raise SetError(f"{entry['id']}: a names CLARIFY needs clarify_names_held_out")
            held_entry["checks"] = {**checks, "clarify_names": held_names}
        if entry.get("reply_text"):
            text = entry["reply_text"]
            for old in sorted(rename, key=len, reverse=True):
                text = text.replace(old, rename[old])
            held_entry["reply_text"] = text
        other = _question(held_entry, f"{entry['id']}h", held, entry["language"], question=entry["held_out"])
        questions.append(replace(other, pair=entry["id"], side="held_out", tags=tuple(entry.get("tags", ()))))
    _unique([q.id for q in questions], "question")
    return questions


def load_answers(path: Path = ANSWERS_FILE) -> list[AnswerItem]:
    data = json.loads(path.read_text(encoding="utf-8"))
    items = []
    for entry in data["answers"]:
        if entry["gender"] not in GENDERS:
            raise SetError(f"{entry['id']}: unknown gender {entry['gender']}")
        if not entry.get("must"):
            raise SetError(f"{entry['id']}: an answer item needs the facts it must state")
        items.append(AnswerItem(entry["id"], entry["user"], " ".join(entry["question"].split()),
                                _language(entry["language"], entry["id"]), GENDERS[entry["gender"]],
                                expand_sql(entry["sql"]), tuple(entry["must"]), entry["reference"],
                                entry.get("behaviour", "")))  # fmt: skip
    _unique([i.id for i in items], "answer")
    return items


def all_questions(chats: list[Chat], names: list[Ft5Question], behaviours: list[Ft5Question]) -> list[Ft5Question]:
    return [turn for chat in chats for turn in chat.turns] + names + behaviours


def question_texts() -> list[str]:
    """Every question the sets ask (chat turns, both sides of each name pair, behaviours, answer items)."""
    found = [q.question for q in all_questions(load_chats(), load_names(), load_behaviours())]
    return found + [item.question for item in load_answers()]


def rejected_in(text: str) -> list[str]:
    lowered = text.lower()
    return [word for word in REJECTED if re.search(rf"(?<!\w){re.escape(word)}(?!\w)", lowered)]


# --- key fixes (never part of the freeze) ---

KEY_FIXES_FILE = DATA_DIR / "ft5_key_fixes.json"
KEY_FIX_SETS = ("chats", "names", "behaviours", "old155")  # "chats" covers the free-running pass too


def load_key_fixes(path: Path = KEY_FIXES_FILE) -> dict[tuple[str, str], tuple[Accepted, ...]]:
    """(set, question id) -> the extra answers her key fixes accept (approved 2026-11-26)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    fixes: dict[tuple[str, str], tuple[Accepted, ...]] = {}
    for entry in data["fixes"]:
        key = (entry["set"], entry["id"])
        if entry["set"] not in KEY_FIX_SETS:
            raise SetError(f"{entry['id']}: unknown set {entry['set']}")
        if key in fixes:
            raise SetError(f"{entry['id']}: fixed twice")
        if not entry.get("why") or not entry.get("also"):
            raise SetError(f"{entry['id']}: a key fix needs its reason and at least one accepted answer")
        fixes[key] = tuple(_accepted_ft5(item) for item in entry["also"])
    return fixes


def with_key_fixes(question: PilotQuestion, set_name: str, fixes: dict[tuple[str, str], tuple[Accepted, ...]]):
    """The question with its fixes accepted too, after its own accepts (so the expected stand-in is unchanged)."""
    extra = fixes.get((set_name, question.id), ())
    return replace(question, accept=question.accept + extra) if extra else question


def load_answer_key_fixes(path: Path = KEY_FIXES_FILE) -> dict[str, dict[str, tuple[str, ...]]]:
    """Answer item id -> {a `must` fact as frozen: the other spellings her key fixes accept for it} (2026-12-13)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    known = {item.id: item for item in load_answers()}
    fixes: dict[str, dict[str, tuple[str, ...]]] = {}
    for entry in data.get("answer_fixes", []):
        ident = entry["id"]
        if ident in fixes:
            raise SetError(f"{ident}: fixed twice")
        if ident not in known:
            raise SetError(f"{ident}: no such answer item")
        if not entry.get("why") or not entry.get("must_also"):
            raise SetError(f"{ident}: an answer key fix needs its reason and the spellings it adds")
        for fact in entry["must_also"]:
            if fact not in known[ident].must:
                raise SetError(f"{ident}: {fact!r} is not one of its must facts")
        fixes[ident] = {fact: tuple(spellings) for fact, spellings in entry["must_also"].items()}
    return fixes


# --- freezing ---


def hashes() -> dict[str, str]:
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in SET_FILES}


def freeze() -> None:
    """Record each set file's hash; a test then fails if a frozen file changes. Run once, after her review."""
    FREEZE_FILE.write_text(json.dumps(hashes(), indent=1) + "\n", encoding="utf-8")


# --- helpers ---


def _question(entry: dict, ident: str, user: str, language: str, history: tuple[Exchange, ...] = (),
              question: str | None = None) -> Ft5Question:  # fmt: skip
    accept = tuple(_accepted_ft5(item) for item in entry["accept"])
    if not accept:
        raise SetError(f"{ident}: no accepted answer")
    checks = entry.get("checks", {})
    if checks.get("clarify_names") and not (entry.get("history_reply") or entry.get("reply_text")):
        raise SetError(f"{ident}: a CLARIFY that must name shops needs its reply_text")
    unknown = set(checks) - {"exact_columns", "clarify_names", "reply_not", "reply_any", "not_repeat"}
    if unknown:
        raise SetError(f"{ident}: unknown checks {sorted(unknown)}")
    text = " ".join((question if question is not None else entry["question"]).split())
    if not text:
        raise SetError(f"{ident}: empty question")
    return Ft5Question(
        id=ident, question=text, language=_language(language, ident), type=entry.get("behaviour", ""),
        accept=accept, history=history, group=entry.get("group"), user=user, behaviour=entry.get("behaviour", ""),
        checks=Checks(bool(checks.get("exact_columns", False)), tuple(checks.get("clarify_names", ())),
                      tuple(checks.get("reply_not", ())), tuple(checks.get("reply_any", ())),
                      bool(checks.get("not_repeat", False))),
        expect_empty=bool(entry.get("expect_empty", False)), tags=tuple(entry.get("tags", ())),
        reply_text=entry.get("history_reply") or entry.get("reply_text"),
    )  # fmt: skip


def _accepted_ft5(item: dict) -> Accepted:
    if "sql" in item:
        return Accepted(sql=expand_sql(item["sql"]))
    return _accepted(item)


def _renamed_accept(item: dict, rename: dict[str, str]) -> dict:
    return {**item, "sql": renamed(item["sql"], rename)} if "sql" in item else item


def _history_reply(turn: dict, question: Ft5Question, ident: str) -> str:
    """What later turns see: the first accepted SQL as written (with CURRENT_DATE), or the turn's own reply text."""
    reply = turn.get("history_reply")
    first = question.accept[0]
    if reply is None:
        if first.sql is not None:
            return first.sql
        if first.reply is not None and first.reply.value == "unsupported":
            return "UNSUPPORTED"
        raise SetError(f"{ident}: a CLARIFY or REPLY turn needs its history_reply text")
    if first.reply is not None and not reply.startswith(f"{first.reply.value.upper()}:"):
        raise SetError(f"{ident}: history_reply must start with {first.reply.value.upper()}:")
    return reply


def _language(language: str, ident: str) -> str:
    if language not in LANGUAGES:
        raise SetError(f"{ident}: language must be one of {LANGUAGES}, not {language}")
    return language


def _unique(ids: list[str], what: str) -> None:
    if len(ids) != len(set(ids)):
        raise SetError(f"{what} ids must be unique")


def _quoted(name: str) -> str:
    return "'" + name.replace("'", "''") + "'"


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["--freeze"]:
        freeze()
        print(f"Frozen: {FREEZE_FILE}")
