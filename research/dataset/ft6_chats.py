"""Fine-tune 6, review batch 3: the conversation failures from her own chat (plan
documentation/research_critique/PLAN_2026-11-25.md, sections A1 and A3; the six parts are on her plan, approved).

    python -m research.dataset.ft6_chats --prepare   # every turn of every chat through the app's SQL step -> jobs.jsonl
    python -m research.dataset.ft6_chats --review    # -> reports/ft6_batch3_review.md (flagged chats first)
    python -m research.dataset.ft6_chats --audit     # copies, the variant table, skew, leaks: drafts, and drafts + mix
    python -m research.dataset.ft6_chats --replay    # her reviewed chats -> data/ft6/chats_{train,validation}.jsonl

Each item is a CHAT: 1-6 earlier turns (questions with their gold replies) and the final turn, whose gold is the
example. The parts:
1. list: a follow-up after a list keeps the list (its kind, shop, item) and changes only what it names ("w el shaher
   li ata3?" after a shop's purchases lists that shop's purchases for last month, never an older total);
2. currency: "bel dollar" / "bel lira" kept on a follow-up that names no currency; and a follow-up that asks for it
   ("w bel lira?");
3. twoago: "mn shahrein" alone = that month (two months ago), "mn jem3ten" alone = the Monday-Sunday week two weeks
   ago (her rulings 2026-11-25/26); with "la hala2" each is a range (the last 2 months, the last 14 days);
4. trend: the monthly trend and an item's price history in everyday words, also as follow-ups ("w se3r el ruz?");
5. retry: after "la2 msh hek" / "ghalat" / "that's wrong", the reply keeps every filter of the FIRST question and
   fixes only what the user says; when the user does not say what is wrong, her approved question back (the C6 one);
6. plain: 4-5 normal turns where nothing goes wrong, the last a new question that states everything.

Decisions (the builder's; none needed her):
- "w ghayro / w shu kamen / what else" and "ma fhemet / shra7le aktar / sorry?" are answered by the app itself
  (follow_ups.is_what_else, is_explain_again), so the model never sees them after a query: no turn here may be one
  (a test). "w bel lira?" after a purchase list is left out (no training line lists purchases in one currency, and
  "the lira receipts" is another reading); currency follow-ups come after totals and per-shop / per-category totals.
- A bare "ghalat" / "la2 msh hek" is answered with the stored C6 question back (genders.FORMS: "shu baddak ta3ref bel
  zabt?" / "shu baddik ta3rfe bel zabt?" / "shu el ma2soud bel zabt?"; English "What exactly would you like to
  know?"): 106 stored C6 lines already answer "not what I meant" that way, so a new form would contradict them.
- In part 5 the earlier reply is sometimes a WRONG query ("!" in the drafts: a dropped filter, the wrong period, the
  wrong measure), as the app's own history can hold one (precedent: chat_turns CH1, a quarter wrong). Every earlier
  reply, wrong or right, must pass the app on the first try, as only those reach the history. The fix is built from
  the first question's words, never copied from the wrong query.
- "mn shahrein la hala2" = the last 2 months (prompt: "the last N months"), "mn jem3ten la hala2" = the last 14 days
  (prompt: "the last N weeks"), the readings the app's date check leaves for them.
- History: each earlier turn is saved as the app saves it and passed through the app's own recent_exchanges (6
  exchanges, 6,000 characters); a chat it would cut is refused, so the example's history is exactly what the app
  sends. An SQL turn's shown answer (Exchange.shown, which the checks read and the prompt never holds) is the app's
  own table text of its result. A CLARIFY reply is in the user's gender form (genders.for_gender); the app, which
  never knows the gender, is checked with the neutral form.
- Spec "ft6-ch-<id>", part "ft6_chats", history_role "dependent" (a follow-up) or "independent" (part 6, and any chat
  marked "indep": its final turn states everything), as the batch 5 chats (chat_gaps) label theirs.

The drafts (raw/ft6/batch3/drafts.txt) are hand-written:
    @ <id> | <part> | <user> | <language> [| indep] [| ⚠ why]   (indep: the final turn states everything it needs)
    > <question> | <gold> [| ⚠ why]       an earlier turn ("!<gold>": a wrong reply, part 5 only)
                                          ("~<gold>": the query returns nothing on purpose; any turn, ft7)
    = <question> | <gold> [| ⚠ why]       the final turn (exactly one, last)
- user: a batch 1-4 training or validation user (never a test user, 900-999); the split follows the user;
- language: ar (Arabizi), mix (mixed) or en (English), of the final turn;
- gold: as ft6_words ("unsupported", "clarify;<text>" in the man's form, "<builder>;<arg>;<period>;<shop>"), with this
  module's builders too; periods: ft6_words' keys and "mon:<1-12>" (a month named without a year: the latest one).
"""

import argparse
import json
import re
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_words as w
from research.dataset import templates as t

RAW_DIR = build.RAW_DIR / "ft6" / "batch3"
DRAFTS = RAW_DIR / "drafts.txt"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
DATA_DIR = build.DATA_DIR / "ft6"
REVIEW_FILE = Path(__file__).resolve().parents[2] / "reports" / "ft6_batch3_review.md"
SPEC = "ft6-ch-"
PARTS = ("list", "currency", "twoago", "trend", "retry", "plain")
PART_TITLES = {"list": "A follow-up after a list keeps the list", "currency": "Only USD / only LBP kept on a follow-up",
               "twoago": "mn shahrein / mn jem3ten in a chat", "trend": "The monthly trend and price history",
               "retry": "A retry after \"that's wrong\"", "plain": "Plain long chats"}  # fmt: skip
WANTED = {"list": 40, "currency": 20, "twoago": 15, "trend": 25, "retry": 20, "plain": 15}  # the plan's "about"
MAX_EARLIER = 6  # the app sends at most 6 earlier exchanges (ASSISTANT_HISTORY_EXCHANGES); 5 before ft14 (2026-12-12)
MAX_EXCHANGES, MAX_CHARACTERS = 6, 6000  # the app's DEFAULT_HISTORY_EXCHANGES / _CHARACTERS
MOST_SAME = 2  # copies of one final question with the same history


class DraftError(ValueError):
    """A draft chat that cannot be read or built."""


@dataclass(frozen=True)
class Turn:
    question: str
    gold: str
    flag: str = ""
    wrong: bool = False  # a wrong earlier reply, as the model could write it (part 5)
    empty: bool = False  # "~<gold>": the query returns nothing on purpose (ft7, 2026-12-02), shown as the app's no-match line

    @property
    def form(self) -> str:
        head = self.gold.split(";", 1)[0]
        return {"unsupported": "UNSUPPORTED", "clarify": "CLARIFY", "reply": "REPLY"}.get(head, "SQL")


@dataclass(frozen=True)
class Chat:
    id: str
    part: str
    user: int
    language: str
    turns: tuple[Turn, ...]
    flag: str = ""
    independent: bool = False  # the final turn states everything it needs (it ignores the history)

    @property
    def role(self) -> str:
        return "independent" if self.independent or self.part == "plain" else "dependent"

    @property
    def split(self) -> str:
        return "validation" if self.user in w.VALIDATION else "train"

    @property
    def final(self) -> Turn:
        return self.turns[-1]

    @property
    def earlier(self) -> tuple[Turn, ...]:
        return self.turns[:-1]

    @property
    def form(self) -> str:
        return self.final.form

    @property
    def spec(self) -> str:
        return SPEC + self.id


def _flag(text: str) -> str:
    return text.lstrip("⚠ ").strip()


def read_drafts(path: Path = DRAFTS, allowed: tuple[str, ...] = PARTS, alone: tuple[str, ...] = ()) -> list[Chat]:
    """The chats of a drafts file; `allowed` are the parts it may use, `alone` those whose lines may have no earlier
    turn (single questions)."""
    chats: list[Chat] = []
    head: list[str] | None = None
    turns: list[Turn] = []
    finals = 0

    def close(number: int) -> None:
        if head is None:
            return
        ident, part, user, language = head[:4]
        if finals != 1 or not turns or turns[-1] is not last[0]:
            raise DraftError(f"chat {ident} (before line {number}): one final turn ('='), and it comes last")
        if not (0 if part in alone else 1) <= len(turns) - 1 <= MAX_EARLIER:
            raise DraftError(f"chat {ident}: 1-{MAX_EARLIER} earlier turns, not {len(turns) - 1}")
        extra = head[4:]
        flag = next((_flag(x) for x in extra if x != "indep"), "")
        chats.append(Chat(ident, part, int(user), language, tuple(turns), flag, "indep" in extra))

    last: list[Turn | None] = [None]
    seen: set[str] = set()
    lines = path.read_text(encoding="utf-8").splitlines()
    for number, line in enumerate(lines, 1):
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        if text.startswith("@"):
            close(number)
            parts = [p.strip() for p in text[1:].split(" | ")]
            if len(parts) not in (4, 5, 6) or any(x != "indep" and not x.startswith("⚠") for x in parts[4:]):
                raise DraftError(f"line {number}: a chat line is id | part | user | language [| indep] [| ⚠ why]: {line}")
            ident, part, user, language = parts[:4]
            if ident in seen:
                raise DraftError(f"line {number}: chat {ident} twice")
            if part not in allowed:
                raise DraftError(f"line {number}: part {part!r}")
            if language not in w.LANGUAGES:
                raise DraftError(f"line {number}: language {language!r}")
            if not 1 <= int(user) <= 99:
                raise DraftError(f"line {number}: user {user} is not a training or validation user")
            seen.add(ident)
            head, turns, finals, last[0] = parts, [], 0, None
            continue
        if head is None or text[0] not in ">=":
            raise DraftError(f"line {number}: not a chat, an earlier turn ('>') or a final turn ('='): {line}")
        parts = [p.strip() for p in text[1:].split(" | ")]
        if len(parts) not in (2, 3):
            raise DraftError(f"line {number}: a turn has 2 or 3 fields: {line}")
        question, gold = parts[0], parts[1]
        wrong = gold.startswith("!")
        if wrong and (text[0] == "=" or head[1] != "retry"):
            raise DraftError(f"line {number}: a wrong reply ('!') only in an earlier turn of a retry chat")
        empty = gold.startswith("~")
        turn = Turn(question, gold.lstrip("!~"), _flag(parts[2]) if len(parts) == 3 else "", wrong, empty)
        turns.append(turn)
        if text[0] == "=":
            finals += 1
            last[0] = turn
    close(len(lines) + 1)
    return chats


# --- periods (prompt.py's date rules) ---

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December")  # fmt: skip


def _next_month(day: date) -> date:
    return date(day.year + day.month // 12, day.month % 12 + 1, 1)


def named_month(month: int, today: date) -> date:
    """The first day of a month named without a year: the most recent one up to today."""
    return date(today.year if month <= today.month else today.year - 1, month, 1)


def period_sql(key: str, today: date) -> str:
    if (found := re.fullmatch(r"mon:(\d{1,2})", key)) is not None:
        start = named_month(int(found.group(1)), today)
        return f"receipt_date >= '{start}' AND receipt_date < '{_next_month(start)}'"
    try:
        return w.period_sql(key)
    except w.DraftError as exc:
        raise DraftError(str(exc)) from exc


def period_words(key: str, today: date) -> str:
    if (found := re.fullmatch(r"mon:(\d{1,2})", key)) is not None:
        start = named_month(int(found.group(1)), today)
        return f"{MONTHS[start.month - 1]} {start.year}"
    return {**w.PERIOD_WORDS, "c3m": "the last 3 complete months", "trend": "the last 6 months and this one"}.get(
        key, key.replace("y:", ""))


# --- this module's builders (the shapes prompt.py teaches; ft6_words' own are used as they are) ---


def _w(*conditions: str) -> str:
    return t._where(*conditions)


def _shop_or_none(s, d) -> str:
    return w._shop(s, d) if s else ""


def _one_currency(view: str, amount: str, currency: str, conditions: tuple[str, ...], group: str = "") -> str:
    """Only the USD or only the LBP value ("bel dollar", "bel lira"): prompt.py's currency rule."""
    column, name = f"{amount}_{currency}", f"total_spent_{currency}"
    if group:
        return (f"SELECT {group}, SUM({column}) AS {name} FROM {view}{_w(*conditions)} GROUP BY {group} "
                f"ORDER BY {name} DESC")  # fmt: skip
    return f"SELECT SUM({column}) AS {name} FROM {view}{_w(*conditions)}"


def _currency_builders() -> dict:
    found = {}
    for currency in ("usd", "lbp"):
        found |= {
            f"total_{currency}": lambda a, p, s, d, c=currency: _one_currency("receipts", "total", c, (_shop_or_none(s, d), p)),
            f"shop_{currency}": lambda a, p, s, d, c=currency: _one_currency("receipts", "total", c, (w._shop(a, d), p)),
            f"item_{currency}": lambda a, p, s, d, c=currency: _one_currency(
                "purchases", "line_total", c, (w._item_filter(a, d), _shop_or_none(s, d), p)),
            f"cat_{currency}": lambda a, p, s, d, c=currency: _one_currency(
                "category_spending", "amount", c, (f"category = {t.quoted(a)}", p)),
            f"shops_{currency}": lambda a, p, s, d, c=currency: _one_currency("receipts", "total", c, (p,), "vendor"),
            f"shopscat_{currency}": lambda a, p, s, d, c=currency: _one_currency(
                "category_spending", "amount", c, (f"category = {t.quoted(a)}", p), "vendor"),
            f"bycat_{currency}": lambda a, p, s, d, c=currency: _one_currency(
                "category_spending", "amount", c, (p,), "category"),
        }  # fmt: skip
    return found


def b_listitems(a, p, s, d):
    """Every purchase of an item (at one shop, when one is named)."""
    return (f"SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases"
            f"{_w(w._item_filter(a, d), _shop_or_none(s, d), p)} ORDER BY receipt_date")  # fmt: skip


def b_history(a, p, s, d):
    """An item's price history (at one shop, when one is named), in the latest purchase's currency."""
    unit, where = w._unit(a, d), _w(w._item_filter(a, d), _shop_or_none(s, d))[len(" WHERE "):]
    latest = f"(SELECT currency FROM purchases WHERE {where} ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1)"
    if unit in ("g", "ml"):
        price = f"{w.PRICE} / size_amount * 1000 AS price_per_{'kilo' if unit == 'g' else 'litre'}"
        conditions = (where, f"size_unit = '{unit}'", f"currency = {latest}", p)
    else:
        price, conditions = f"{w.PRICE} AS price", (where, f"currency = {latest}", p)
    return f"SELECT receipt_date, vendor, currency, {price} FROM purchases{_w(*conditions)} ORDER BY receipt_date"


def b_visitscat(a, p, s, d):
    return f"SELECT COUNT(DISTINCT receipt_id) AS visits FROM category_spending{_w(f'category = {t.quoted(a)}', p)}"


def b_receiptlist(a, p, s, d):
    """The receipts (of one shop, when one is named): date, vendor, currency and total, by date (app_questions' shape)."""
    return f"SELECT receipt_date, vendor, currency, total FROM receipts{_w(w._shop(a, d) if a else '', p)} ORDER BY receipt_date"


BUILDERS = {**w.BUILDERS, **_currency_builders(), "listitems": b_listitems, "history": b_history,
            "visitscat": b_visitscat, "receiptlist": b_receiptlist}  # fmt: skip
WHAT = {**w.WHAT, "listitems": "every purchase of {a}", "history": "price of {a} every time",
        "visitscat": "visits to {a} places", "receiptlist": "the receipts {a}",
        **{f"{kind}_{c}": phrase + f" (only {c.upper()})" for c in ("usd", "lbp") for kind, phrase in (
            ("total", "total spent"), ("shop", "total at {a}"), ("item", "spent on {a}"),
            ("cat", "spent on the category {a}"), ("shops", "every shop with its total"),
            ("shopscat", "every {a} shop with its total"), ("bycat", "spending by category"))}}  # fmt: skip


# --- golds ---


def gold_parts(gold: str) -> tuple[str, str, str, str]:
    return w.gold_parts(gold)


# New replies with their forms (man, woman, not given), until the lead adds them to genders.py: ft6_ra2em's.
LOCAL_FORMS: list = []


def _local(text: str):
    return next((forms for forms in LOCAL_FORMS if text == forms.man), None)


def reply_for(text: str, user: int) -> str:
    """A CLARIFY / REPLY written in the man's form, in the user's own form (genders.for_gender)."""
    from research.dataset.genders import UnformedReply, for_gender  # noqa: PLC0415
    from research.dataset.users import gender_of  # noqa: PLC0415

    if (forms := _local(text)) is not None:
        return forms.of(gender_of(user))
    try:
        return for_gender(text, gender_of(user))
    except UnformedReply as exc:
        raise DraftError(str(exc)) from exc


def app_reply(text: str) -> str:
    """What the app itself is asked to take for a reply written in the man's form (the drafts' convention): the app
    never knows the user's gender, so the neutral form."""
    from app.domain.assistant.prompt import Gender  # noqa: PLC0415

    from research.dataset.genders import UnformedReply, for_gender  # noqa: PLC0415

    if not text.startswith(("CLARIFY:", "REPLY:")):
        return text
    if (forms := _local(text)) is not None:
        return forms.not_given
    try:
        return for_gender(text, Gender.NOT_GIVEN)
    except UnformedReply as exc:
        raise DraftError(str(exc)) from exc


def drafted(turn: Turn) -> str:
    """A CLARIFY / REPLY turn's text as drafted (the man's form), with its prefix; UNSUPPORTED or the builder for SQL."""
    if turn.form in ("CLARIFY", "REPLY"):
        return f"{turn.form}: {turn.gold.split(';', 1)[1].strip()}"
    return "UNSUPPORTED" if turn.form == "UNSUPPORTED" else turn.gold


def build_gold(turn: Turn, user: int, data: "w.UserData | None" = None) -> str:
    """The reply for a turn: its SQL (built from the user's own data), CLARIFY / REPLY text in the user's form, or
    UNSUPPORTED. `data` is the user's data when the user is not a training user (a test user, research.evaluation)."""
    if turn.form == "UNSUPPORTED":
        return "UNSUPPORTED"
    if turn.form in ("CLARIFY", "REPLY"):
        text = turn.gold.split(";", 1)[1].strip()
        if not text:
            raise DraftError(f"{turn.question!r}: empty {turn.form} text")
        return reply_for(f"{turn.form}: {text}", user)
    kind, arg, period, shop = gold_parts(turn.gold)
    if kind not in BUILDERS:
        raise DraftError(f"{turn.question!r}: unknown builder {kind!r}")
    data = w.user_data(user) if data is None else data
    try:
        sql = BUILDERS[kind](arg, period_sql(period, data.today), shop, data)
    except w.DraftError as exc:
        raise DraftError(f"{turn.question!r}: {exc}") from exc
    from research.dataset.audit_sql_fixes import as_budget, in_dollars, per_item  # noqa: PLC0415
    from research.dataset.budgets_subs import budget_categories  # noqa: PLC0415

    # a brand named alone in a price question shows each of its items; prices set side by side are in USD (2026-12-10);
    # a category's spending this month reads its budget when it has one (2026-12-11)
    return as_budget(in_dollars(per_item(sql, turn.question)), frozenset(budget_categories(user)))


def describe(turn: Turn, user: int) -> str:
    if turn.form != "SQL":
        return turn.form if turn.form == "UNSUPPORTED" else build_gold(turn, user)
    kind, arg, period, shop = gold_parts(turn.gold)
    words = WHAT[kind]  # a template, or a function of the argument when an empty one means something else
    shown = re.sub(r"^#([^>]*)", r"\1 (the brand)", arg)  # "#milka>A,B": a brand named alone
    shown = re.sub(r"^([^@#>]+)@([^>]+)", r"\1 \2", shown)  # "pasta@barilla": the item and its brand
    what = words(arg) if callable(words) else words.format(
        a=shown.replace(",", ", ").replace(">", " — ").lstrip("@") + (" items" if arg.startswith("@") else ""))
    what = "the top category" if (kind, arg) == ("topcats", "1") else what
    when = period_words(period, w.user_data(user).today) if period != "none" else ""
    return ("(wrong) " if turn.wrong else "") + "SQL: " + what + (f" at {shop}" if shop else "") + (
        f", {when}" if when else "")


# --- the chat as the app keeps it ---


def as_exchanges(turns: list[tuple[str, str, str]]):
    """(question, reply, shown) turns saved as the app saves its answers and passed through its own
    recent_exchanges (6 exchanges, 6,000 characters), so the history is exactly what the app sends."""
    from app.domain.assistant.conversation import AnswerDetails, AnswerKind, Message, MessageRole  # noqa: PLC0415
    from app.domain.assistant.prompt import recent_exchanges  # noqa: PLC0415

    when = datetime(2026, 1, 1, tzinfo=timezone.utc)
    messages = []
    for n, (question, reply, shown) in enumerate(turns):
        messages.append(Message(2 * n, MessageRole.USER, question, when))
        if reply.startswith(("CLARIFY: ", "REPLY: ")):
            prefix, text = reply.split(": ", 1)
            details = AnswerDetails(AnswerKind.CLARIFY if prefix == "CLARIFY" else AnswerKind.REPLY)
            content = text
        elif reply == "UNSUPPORTED":
            details, content = AnswerDetails(AnswerKind.UNSUPPORTED), shown or "I can't answer that from your receipts."
        else:
            details, content = AnswerDetails(AnswerKind.ANSWER, sql=reply), shown or "(the answer)"
        messages.append(Message(2 * n + 1, MessageRole.ASSISTANT, content, when, details))
    return recent_exchanges(messages, MAX_EXCHANGES, MAX_CHARACTERS)


def shown_text(question: str, columns, rows) -> str:
    """The answer the user would see for an SQL turn: the app's own table text of its result (Exchange.shown)."""
    from app.domain.assistant.answer import as_text  # noqa: PLC0415
    from app.domain.assistant.app_messages import for_question  # noqa: PLC0415

    cells = [" | ".join("" if v is None else v for v in row) for row in as_text(rows)[:30]]
    return " ".join([for_question(question).table_intro, " | ".join(columns) + ":", *[c + ";" for c in cells]])


# --- prepare: every turn of every chat through the app's SQL step ---


class StandIn:
    """The model: answers with the gold of the turn being asked (a repair prompt gets the same answer again)."""

    sql_model = answer_model = "ft6-gold"

    def __init__(self) -> None:
        self.answer = ""

    def write_sql(self, prompt: str) -> str:
        return self.answer

    def write_answer(self, prompt: str) -> str:
        raise AssertionError("only the SQL step is run")


def _outcome(outcome, turn: Turn, checked: str) -> dict:
    from app.domain.assistant.answer import ReplyForm  # noqa: PLC0415

    first = outcome.attempts[0] if outcome.attempts else None
    problems = [a.problem for a in outcome.attempts if a.problem]
    found = {"attempts": len(outcome.attempts), "problems": problems, "rows": None, "form": None, "text": None}
    if outcome.result is not None:
        found["form"] = "SQL"
        found["rows"] = sum(1 for row in outcome.result.rows if any(v not in (None, 0) for v in row))
    elif outcome.reply is not None:
        found["form"] = "UNSUPPORTED" if outcome.reply.form is ReplyForm.UNSUPPORTED else outcome.reply.form.value.upper()
        found["text"] = outcome.reply.text
    passed = first is not None and first.problem is None and len(outcome.attempts) == 1 and found["form"] == turn.form
    if turn.form == "SQL":
        passed = passed and (not found["rows"] if turn.empty else bool(found["rows"]))
    elif turn.form in ("CLARIFY", "REPLY"):
        passed = passed and f"{turn.form}: {found['text']}" == checked
    found["passed"] = passed
    return found


def _app_turn(services, user_id: int, standin: StandIn, turn: Turn, gold: str, earlier: list[tuple[str, str, str]]):
    """One turn through the app, with the chat so far as the app would send it; its job entry and shown text."""
    checked = app_reply(drafted(turn)) if turn.form in ("CLARIFY", "REPLY") else gold
    history = as_exchanges(earlier)
    standin.answer = checked
    outcome = services.assistant.run_question(user_id, turn.question, history)
    found = _outcome(outcome, turn, checked)
    found["history"] = len(history)
    shown = ""
    if outcome.result is not None:
        from app.domain.assistant.answer import is_empty_result
        from app.domain.assistant.app_messages import no_matches

        # an empty result is answered by the app itself with its no-match line (AssistantService._answer)
        shown = (no_matches(turn.question, outcome.result.sql) if is_empty_result(outcome.result.rows)
                 else shown_text(turn.question, outcome.result.columns, outcome.result.rows))  # fmt: skip
    elif outcome.reply is not None and found["form"] == "UNSUPPORTED":
        from app.domain.assistant import app_messages  # noqa: PLC0415

        shown = app_messages.unsupported(turn.question)
    elif outcome.reply is not None:
        shown = outcome.reply.text
    return found, shown, checked


def prepare(chats: list[Chat] | None = None, jobs_file: Path = JOBS_FILE, after_seed=None) -> list[dict]:
    """`after_seed(services, user_id, number)`: what a batch adds through the app once the user is seeded (ft13: the
    subscriptions entered by hand, which no receipt makes), before the prompt names are read."""
    chats = read_drafts() if chats is None else chats
    settings = build.load_settings()
    if not settings.readonly_database_url:
        raise ValueError("Prepare requires the configured read-only database role")
    from research.dataset.users import remove_user, seed_user  # noqa: PLC0415

    jobs = []
    by_user = defaultdict(list)
    for chat in chats:
        by_user[chat.user].append(chat)
    for number, mine in sorted(by_user.items()):
        data = w.user_data(number)
        standin = StandIn()
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, standin, data.today, Path(storage))
            user_id = seed_user(services, data.user)
            try:
                if after_seed is not None:
                    after_seed(services, user_id, number)
                names = services.assistant.prompt_names(user_id)
                for chat in mine:
                    jobs.append(_prepare_chat(services, user_id, standin, chat, names, data.today))
            finally:
                remove_user(services, user_id)
    order = {c.id: i for i, c in enumerate(chats)}
    jobs.sort(key=lambda j: order[j["id"]])
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False, default=str) + "\n" for j in jobs), encoding="utf-8")
    return jobs


def _prepare_chat(services, user_id: int, standin: StandIn, chat: Chat, names, today: date) -> dict:
    turns, earlier = [], []
    for turn in chat.turns:
        entry = {**asdict(turn), "gold_reply": None, "outcome": {"passed": False, "problems": []}}
        try:
            gold = build_gold(turn, chat.user)
        except DraftError as exc:
            entry["outcome"]["problems"] = [str(exc)]
            turns.append(entry)
            break  # the rest of the chat cannot be asked without this turn's reply
        found, shown, checked = _app_turn(services, user_id, standin, turn, gold, earlier)
        entry |= {"gold_reply": gold, "outcome": found, "shown": shown}
        if checked != gold:
            entry["checked_reply"] = checked
        if found["history"] != len(earlier):
            found["passed"] = False
            found["problems"].append(f"the app's history kept {found['history']} of {len(earlier)} earlier turns")
        turns.append(entry)
        earlier.append((turn.question, checked, shown))
    passed = len(turns) == len(chat.turns) and all(t_["outcome"]["passed"] for t_ in turns)
    job = {"id": chat.id, "part": chat.part, "user": chat.user, "language": chat.language, "flag": chat.flag,
           "role": chat.role, "names": asdict(names), "today": today.isoformat(), "turns": turns, "passed": passed}
    if passed and (wrong := shortcut(chat.final)) is not None:
        # The old shortcut (a total after a list; both currencies after "bel dollar"): does the app send it back?
        sent_back, _, _ = _app_turn(services, user_id, standin, Turn(chat.final.question, wrong),
                                    build_gold(Turn(chat.final.question, wrong), chat.user), earlier[:-1])
        job["shortcut"] = {"gold": wrong, "sent_back": bool(sent_back["problems"]), "problems": sent_back["problems"]}
    return job


# The shortcut a follow-up's gold guards against: the same filters as a total (after a list), or in both currencies
# (after "bel dollar / bel lira"). Check 4 should send it back wherever it applies.
SHORTCUTS = {"boughtat": "shop", "listitems": "item", "list": "total",
             **{f"{kind}_{c}": kind for kind in ("total", "shop", "item", "cat", "shops", "shopscat", "bycat")
                for c in ("usd", "lbp")}}  # fmt: skip


def shortcut(turn: Turn) -> str | None:
    if turn.form != "SQL":
        return None
    kind, arg, period, shop = gold_parts(turn.gold)
    if kind not in SHORTCUTS:
        return None
    if kind == "boughtat":
        return f"shop;{arg};{period}"
    return ";".join([SHORTCUTS[kind], arg, period, shop])


def read_jobs(path: Path = JOBS_FILE) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


# --- checks on the wording ---

# The user's own "I" words by gender (woman, man), beyond ft6_words' lists: her "I felt it" forms of 2026-11-27 (for
# genders.SPEAKER_WORDS, so the mix swaps them with the user's gender). "7asayto / hasayto" are for anyone.
SPEAKER_WORDS = (("7eseto", "7eso"), ("heseto", "heso"))
# Forms she ruled wrong beyond ft6_words.NEVER: "aya aan fatra" (2026-11-27: "ya3ne aya fatra" or "aan aya fatra").
NEVER = ("aya aan",)


# Turns the app answers itself before the model (follow_ups.py): never a turn here.
def app_answers_itself(question: str) -> bool:
    from app.domain.assistant import follow_ups  # noqa: PLC0415

    return follow_ups.is_what_else(question) or follow_ups.is_explain_again(question)


def _app_takes_it(before: tuple[Turn, ...], question: str) -> bool:
    """Whether the app answers this "what else" / "explain again" turn itself (follow_ups.py): "explain again" right
    after an answer, "what else" after any query. After a question back the model gets it (batch 6's part)."""
    from app.domain.assistant import follow_ups  # noqa: PLC0415

    if follow_ups.is_explain_again(question):
        return bool(before) and before[-1].form == "SQL"
    return any(turn.form == "SQL" for turn in before)


def wording_problems(chat: Chat) -> list[str]:
    from research.dataset.users import gender_of  # noqa: PLC0415

    # No question fixes here: ft6 rows keep her exact wording (rerender leaves specs starting "ft6-" as they are).
    found = []
    gender = gender_of(chat.user).value
    woman, man = w.WOMAN_SPEAKER + tuple(x for x, _ in SPEAKER_WORDS), w.MAN_SPEAKER + tuple(y for _, y in SPEAKER_WORDS)
    wrong = man if gender == "woman" else woman if gender == "man" else woman + man
    for n, turn in enumerate(chat.turns, 1):
        q = turn.question
        found += [f"turn {n}: rejected spelling {x}" for x in w.rejected(q)]
        found += [f"turn {n}: speaker form {x}" for x in wrong if w._has(q, x)]
        found += [f"turn {n}: a form she ruled wrong: {x}" for x in w.wrong_request_forms(q)]
        found += [f"turn {n}: {x} (her rulings: never)" for x in w.NEVER + NEVER if w._has(q, x)]
        if turn.form in ("CLARIFY", "REPLY"):
            found += [f"turn {n}: reply says {x} (her rulings: never)" for x in NEVER if w._has(turn.gold, x)]
        if app_answers_itself(q) and _app_takes_it(chat.turns[:n - 1], q):
            found.append(f"turn {n}: the app answers it itself (what else / explain again)")
    return found


def all_questions(chats: list[Chat]) -> list[str]:
    return list(dict.fromkeys(turn.question for chat in chats for turn in chat.turns))


def test_copies(questions: list[str]) -> dict[str, list[str]]:
    """ft6_words.test_copies (exact, 8 words in a row, spelling only, near-duplicate: the last also finds a short
    question copied exactly, as "w el shaher el madi?", one of her chat's turns), on every turn of every chat."""
    return w.test_copies(questions)


# --- audits ---

# The follow-up words this batch rotates on purpose (her approved forms, grammar notes), counted by --audit.
VARIANTS = {
    "last month": ("li ata3", "li mara2", "ekher shaher", "el shaher el madi", "li ablo", "last month"),
    "this month": ("hal shaher", "he el shaher", "hayda el shaher", "heda el shaher", "this month"),
    "this week / last week": ("hal jem3a", "hal jemaa", "hay el jem3a", "el jem3a li mar2it", "ekher jemaa",
                              "el jemaa el madye", "this week", "last week"),
    "this year": ("hal sene", "hay el sene", "mn awal el sene", "this year"),
    "two ago": ("mn shahrein", "mn shahrain", "mn shahren", "mn jem3ten", "mn jeme3tain", "mn jeme3ten"),
    "up to now": ("la hala2", "la halla2", "la hadit hala2", "la lyom"),
    "and / then": ("w ", "tayeb w", "tyb w", "tab w", "ok w", "eh w", "and ", "what about", "how about"),
    "shop": ("mn ", "men ", "3and ", "aand ", "honik", "3endon"),
    "currency": ("bel dollar", "bl dollar", "bel lira", "bl lira", "bel LBP", "in dollars", "in lira", "in usd"),
    "wrong": ("la2 msh hek", "msh hek", "ghalat", "msh hayda", "ma azde hek", "ken azde", "azdi", "azde", "2asde",
              "that's wrong", "not what i meant", "wrong"),
    "trend": ("kif tghayar", "kif ken", "shaher b shaher", "kel shaher bi shahro", "month by month", "se3r", "ha2"),
}  # fmt: skip


def variant_counts(chats: list[Chat], variants: dict | None = None) -> dict[str, dict[str, int]]:
    variants = VARIANTS if variants is None else variants
    finals = [c.final.question.lower() for c in chats] + [t_.question.lower() for c in chats for t_ in c.earlier]
    return {group: {v: sum(v.lower() in q for q in finals) for v in spellings} for group, spellings in variants.items()}


def same_history_copies(chats: list[Chat]) -> dict[str, int]:
    """Final questions that come more than MOST_SAME times with the same earlier questions."""
    from research.evaluation.ft5_leak import normal  # noqa: PLC0415

    counted = Counter((normal(c.final.question), tuple(normal(t_.question) for t_ in c.earlier)) for c in chats)
    return {f"{q} (after {len(h)} turns)": n for (q, h), n in counted.items() if n > MOST_SAME}


AUDIT_WORDS = ("ghalat", "msh hek", "la2 msh hek", "msh hayda", "azdi", "azde", "ken azde", "ma azde hek", "wrong",
               "mn shahrein", "mn jem3ten", "shahrein", "jem3ten", "kif tghayar", "shaher b shaher", "se3r", "ha2",
               "bel dollar", "bel lira", "bl lira", "li ata3", "li mara2", "ekher shaher", "hal sene")  # fmt: skip


def audit(chats: list[Chat] | None = None, mix: list[tuple[str, str]] | None = None, variants: dict | None = None,
          words: tuple[str, ...] | None = None) -> dict:
    chats = read_drafts() if chats is None else chats
    mine = [(c.final.question, c.form) for c in chats]
    mix = w.mix_questions() if mix is None else mix
    words = AUDIT_WORDS if words is None else words
    before, alone, after = w.skew(mix, words), w.skew(mine, words), w.skew(mix + mine, words)
    finals = [c.final.question for c in chats]
    mixed = {q.lower() for q in finals}
    return {
        "counts by part": dict(Counter(c.part for c in chats)),
        "counts by language": dict(Counter(c.language for c in chats)),
        "counts by answer form": dict(Counter(c.form for c in chats)),
        "counts by split": dict(Counter(c.split for c in chats)),
        "earlier turns": dict(Counter(len(c.earlier) for c in chats)),
        "copies of a final question in the drafts": w.copies(finals),
        "copies with the same history": same_history_copies(chats),
        "copies in drafts + mix (drafts' finals)": {q: n for q, n in w.copies([q for q, _ in mix] + finals).items()
                                                    if q in mixed},
        "skewed in the drafts": w.skewed(alone),
        "skewed in the mix + drafts": w.skewed(after),
        "skewed in the mix before": w.skewed(before),
        "counts": {x: {"mix": dict(before[x]), "drafts": dict(alone[x]), "after": dict(after[x])} for x in words},
        "variants": variant_counts(chats, variants),
        "test copies (every turn)": test_copies(all_questions(chats)),
        "wording problems": {c.id: p for c in chats if (p := wording_problems(c))},
    }


# --- her review file ---


def review(jobs: list[dict] | None = None, path: Path = REVIEW_FILE, chats: list[Chat] | None = None,
           titles: dict[str, str] | None = None, heading: str = "Fine-tune 6, batch 3: conversations (her chat's failures)",
           app_takes: frozenset[str] = frozenset()) -> str:
    """Her review file: the flagged chats first (with why), then the rest by part. Each chat: the earlier turns, then
    the final one in bold, each with what the assistant does. `app_takes`: chats whose last turn the app answers
    itself on purpose (their answer step is the example), so that turn is not flagged."""
    chats = read_drafts() if chats is None else chats
    jobs = {j["id"]: j for j in (read_jobs() if jobs is None else jobs)}
    copied = test_copies(all_questions(chats))
    flagged, rest = [], defaultdict(list)
    for chat in chats:
        why = [chat.flag] if chat.flag else []
        why += [f"turn {n}: {turn.flag}" for n, turn in enumerate(chat.turns, 1) if turn.flag]
        job = jobs.get(chat.id)
        if job is None:
            why.append("not run through the app")
        elif not job["passed"]:
            for n, entry in enumerate(job["turns"], 1):
                if not entry["outcome"]["passed"]:
                    why.append(f"turn {n}: the app sent the gold back: {'; '.join(entry['outcome']['problems']) or entry['outcome']}")
        last = f"turn {len(chat.turns)}: the app answers it itself"
        why += [x for x in wording_problems(chat) if not (chat.id in app_takes and x.startswith(last))]
        why += [f"{q!r}: {'; '.join(x)}" for q, x in copied.items() if q in {t_.question for t_ in chat.turns}]
        entry = _chat_entry(chat)
        if why:
            flagged.append(f"{entry}  \n  ⚠ {'; '.join(why)}")
        else:
            rest[chat.part].append(entry)
    titles = PART_TITLES if titles is None else titles
    lines = [f"# {heading}", "",
             "Each item is a chat: the earlier turns, then the **last one** (the example), each with what the assistant",
             "does there (for SQL, what the query gives). \"(wrong)\" marks an earlier reply that was a wrong query on",
             "purpose (a retry chat: the user says it's wrong). Name only the wrong lines (silence = approved).", "",
             f"## ⚠ Flagged ({len(flagged)})", "", *(flagged or ["(none)"])]
    for part, title in titles.items():
        if rest[part]:
            lines += ["", f"## {title} ({len(rest[part])})", "", *rest[part]]
    text = "\n".join(lines) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text


def _chat_entry(chat: Chat) -> str:
    said = [f"{turn.question} → {describe(turn, chat.user)}" for turn in chat.earlier]
    if not chat.earlier:
        return f"- `{chat.id}` ({chat.language}) **{chat.final.question}** → {describe(chat.final, chat.user)}"
    said.append(f"**{chat.final.question}** → {describe(chat.final, chat.user)}")
    return f"- `{chat.id}` ({chat.language}) " + "  /  ".join(said)


# --- replay: only her reviewed chats ---


def examples(jobs: list[dict], reviewed: dict[str, list[str] | None], part: str = "ft6_chats") -> list[dict]:
    """reviewed.json: chat id -> its questions as she approved them (every turn, in order), or null to drop it."""
    from app.domain.assistant.prompt import UserNames, build_prompt  # noqa: PLC0415

    from research.dataset.users import gender_of  # noqa: PLC0415

    by_id = {j["id"]: j for j in jobs}
    if set(reviewed) - set(by_id):
        raise DraftError(f"reviewed ids not in the jobs: {sorted(set(reviewed) - set(by_id))[:5]}")
    out = []
    for ident, questions in reviewed.items():
        if questions is None:
            continue
        job = by_id[ident]
        if not job["passed"]:
            raise DraftError(f"{ident}: a gold of this chat did not pass the app")
        if questions != [turn["question"] for turn in job["turns"]]:
            raise DraftError(f"{ident}: the questions changed after the app check: prepare again")
        for question in questions:
            if w.rejected(question):
                raise DraftError(f"{ident}: rejected spelling {w.rejected(question)}")
        turns = job["turns"]
        history = as_exchanges([(t_["question"], t_["gold_reply"], t_.get("shown", "")) for t_ in turns[:-1]])
        if len(history) != len(turns) - 1:
            raise DraftError(f"{ident}: the app's history would cut this chat")
        prompt = build_prompt(turns[-1]["question"], UserNames(**job["names"]), date.fromisoformat(job["today"]),
                              tuple(history), gender=gender_of(job["user"]))  # fmt: skip
        final = turns[-1]
        labels = {"template": f"CH6-{job['part']}", "kind": w.answer_form(final["gold_reply"]).lower(),
                  "language": w.LANGUAGES[job["language"]], "user": job["user"],
                  "split": "validation" if job["user"] in w.VALIDATION else "train", "spec": SPEC + ident,
                  "result_rows": final["outcome"]["rows"], "history": len(history),
                  **({"history_role": job["role"]} if history else {}),
                  "part": part, "chat_kind": job["part"], "period": gold_parts(final["gold"])[2]
                  if final["outcome"]["form"] == "SQL" else "none",
                  "earlier_wrong": any(t_["wrong"] for t_ in turns[:-1])}  # fmt: skip
        out.append({"messages": [{"role": "user", "content": prompt},
                                 {"role": "assistant", "content": final["gold_reply"]}], "labels": labels})
    return out


def replay(reviewed_file: Path = REVIEWED, jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR, name: str = "chats",
           part: str = "ft6_chats") -> dict:
    jobs = read_jobs(jobs_file)
    found = examples(jobs, json.loads(reviewed_file.read_text(encoding="utf-8")), part)
    by_id = {SPEC + j["id"]: j for j in jobs}
    copied = test_copies([t_["question"] for e in found for t_ in by_id[e["labels"]["spec"]]["turns"]])
    if copied:
        raise DraftError(f"test copies: {list(copied)[:3]}")
    out = {"train": [], "validation": []}
    for example in found:
        out[example["labels"]["split"]].append(example)
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"{name}_{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                      encoding="utf-8")  # fmt: skip
    return {split: len(rows) for split, rows in out.items()}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--review", "--audit", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.prepare:
        jobs = prepare()
        failed = [j for j in jobs if not j["passed"]]
        print(len(jobs), "chats;", len(failed), "not passed")
        for job in failed:
            for n, entry in enumerate(job["turns"], 1):
                if not entry["outcome"]["passed"]:
                    print(" ", job["id"], f"turn {n}", entry["question"], "->", entry["outcome"])
    elif args.review:
        review()
        print("written", REVIEW_FILE)
    elif args.audit:
        print(json.dumps(audit(), ensure_ascii=False, indent=1, default=str))
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
