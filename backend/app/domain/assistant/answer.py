"""Reading the model's replies and checking its answers (assistant phase 3, approved by the user on 2026-11-03).

- The SQL step replies with one SELECT, `CLARIFY: <question>`, `UNSUPPORTED` or `REPLY: <text>`. Code fences and
  surrounding spaces are removed first; anything else cannot be used and the model is asked once more.
- The answer step writes the answer from the query's result. Every number in it must come from that result (a
  cell, a date in it, or the total of a column), from the number of source receipts, from today's date, or from
  the question or the SQL that ran ("per 100 g", "top 3"). A clarifying question or a short reply may only repeat
  numbers from the question, since the model saw no data for it.
- Only numbers standing on their own are checked. Digits inside a word are Arabizi letters ("sha3er", "ma7al"),
  not numbers. Numbers written as words ("three", "tleteh") are not checked (a known limitation).
- A few messages are fixed, in English only, because they must work when the model does not.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from app.domain.assistant.errors import UnusableReply

NO_MATCHES = "I couldn't find any confirmed receipts matching that."
UNSUPPORTED = (
    "I can answer questions about your confirmed receipts: what you spent, on what, where and when, "
    "and what you paid for items. For budgets, see the Budgets screen."
)
FAILURE = "Sorry, I couldn't answer that. Try asking it a different way."
NOT_AVAILABLE = "The assistant isn't available right now."
TABLE_INTRO = "Here are the results:"


def review_note(waiting: int) -> str:
    """Added to an answer while some receipts have not been confirmed yet (they are not counted)."""
    if waiting == 1:
        return "1 receipt is still waiting for your review and isn't included."
    return f"{waiting} receipts are still waiting for your review and aren't included."


class ReplyForm(StrEnum):
    SQL = "sql"
    CLARIFY = "clarify"
    UNSUPPORTED = "unsupported"
    REPLY = "reply"


@dataclass(frozen=True)
class ModelReply:
    form: ReplyForm
    text: str  # the SQL, or the text to show the user ("" for UNSUPPORTED)


_FENCE = re.compile(r"^```[A-Za-z]*\s*(.*?)\s*```$", re.DOTALL)
_FORMS_MESSAGE = "Reply with one SELECT query, CLARIFY: <question>, UNSUPPORTED or REPLY: <text>, and nothing else"


def read_reply(raw: str | None) -> ModelReply:
    """What the SQL step replied, or UnusableReply if it is none of the four forms."""
    text = (raw or "").strip()
    fenced = _FENCE.match(text)
    if fenced:
        text = fenced.group(1).strip()
    upper = text.upper()
    for prefix, form in (("CLARIFY:", ReplyForm.CLARIFY), ("REPLY:", ReplyForm.REPLY)):
        if upper.startswith(prefix):
            message = text[len(prefix) :].strip()
            if not message:
                raise UnusableReply(f"{prefix} must be followed by the text to show")
            return ModelReply(form, message)
    if upper.rstrip(".") == "UNSUPPORTED":
        return ModelReply(ReplyForm.UNSUPPORTED, "")
    first_word = upper.split(maxsplit=1)[0] if upper else ""
    if first_word in ("SELECT", "WITH"):
        return ModelReply(ReplyForm.SQL, text)
    raise UnusableReply(_FORMS_MESSAGE)


# A number standing on its own: not touching a letter or digit, and not part of a bigger number. "1,450,000",
# "16.20" and "$3.75" are numbers; the 3 in "3al" and in "dafa3et" is a letter.
_NUMBER = re.compile(r"(?<![\w.,])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(?!\w)")


def numbers_in(text: str) -> list[Decimal]:
    """The standalone numbers written in a text, as exact values (signs are ignored)."""
    return [Decimal(whole.replace(",", "") + (f".{fraction}" if fraction else "")) for whole, fraction in
            _NUMBER.findall(text)]  # fmt: skip


def result_numbers(rows: Sequence[Sequence[object]]) -> list[Decimal]:
    """Every number in a query result: numeric cells, the day, month and year of dates, and numbers inside text."""
    found: list[Decimal] = []
    for row in rows:
        for value in row:
            found.extend(_numbers_of(value))
    return found


PART_COLUMN = "part"  # two questions in one query: which question a row answers (2026-11-26)


# A price or an average receipt, or one figure for all the rows repeated on each ("receipts_in_all", 2026-12-10: the
# "why so much" lines with their receipts and total): rows of it never add up.
_NOT_ADDED = re.compile(r"price|cheapest|average_receipt|_in_all$")


def column_totals(columns: Sequence[str], rows: Sequence[Sequence[object]]) -> dict[str, Decimal]:
    """Every total that means something: prices (the shops' prices of a comparison, 2026-12-10: "$5.03 and $5.30"
    gave "average_price_usd = 10.33") and average receipts are not added up; amounts are."""
    return {name: total for name, total in _column_totals(columns, rows).items() if adds_up(name)}


def adds_up(name: str) -> bool:
    """Can a column's rows be added up into a total? Not prices, average receipts or figures for all the rows."""
    return not _NOT_ADDED.search(name.split(" (", 1)[0])


def _column_totals(columns: Sequence[str], rows: Sequence[Sequence[object]]) -> dict[str, Decimal]:
    """The total of each numeric column over two or more rows, exactly (rounded only when shown). With a `part`
    column, each part is totalled on its own ("amount_usd (Carrefour)"), never two questions' numbers together.

    Rows split by a period (a column of date_trunc timestamps, by month, week or year) are never added across periods (2026-12-08, her chat:
    "this month against last month" answered with both months added, $437.36): each period's USD total is given on
    its own, its currencies together ("total_spent_usd (November 2026)"), and for two periods the difference."""
    if PART_COLUMN not in columns:
        period = _period_index(columns, rows)
        return _totals(columns, rows) if period is None else _period_totals(columns, rows, *period)
    index = list(columns).index(PART_COLUMN)
    totals: dict[str, Decimal] = {}
    for part in dict.fromkeys(row[index] for row in rows):
        for name, total in _totals(columns, [row for row in rows if row[index] == part]).items():
            totals[f"{name} ({part})"] = total
    return totals


def is_usd_total(name: str) -> bool:
    """Is this column total in USD (the combined total the answer step is given)?"""
    return name.split(" (", 1)[0].endswith("_usd")


def _totals(columns: Sequence[str], rows: Sequence[Sequence[object]]) -> dict[str, Decimal]:
    totals: dict[str, Decimal] = {}
    if len(rows) < 2:
        return totals
    for index, name in enumerate(columns):
        values = [row[index] for row in rows if index < len(row)]
        numbers = [_as_decimal(value) for value in values if _as_decimal(value) is not None]
        if numbers:
            totals[name] = sum(numbers, Decimal(0))
    return totals


def splits_by_period(columns: Sequence[str], rows: Sequence[Sequence[object]]) -> bool:
    """Whether the rows are split by a month, week or year (date_trunc timestamps): their totals are per period."""
    return PART_COLUMN not in columns and _period_index(columns, rows) is not None


def _timestamp(value: object) -> datetime | None:
    """A timestamp (date_trunc's output), not a plain date: the views' own dates (receipt_date, next_payment) are
    dates, so a list's dates are never read as periods. The research rows hold them as ISO text."""
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and "T" in value:
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def _period_kind(name: str, days: Sequence[date]) -> str | None:
    """The unit the values were truncated to, from the values themselves; the column's name only breaks a tie (a
    week that starts on the 1st)."""
    kinds = []
    if all(day.month == 1 and day.day == 1 for day in days):
        kinds.append("year")
    if all(day.day == 1 for day in days):
        kinds.append("month")
    if all(day.weekday() == 0 for day in days):
        kinds.append("week")
    if name.lower() in kinds:
        return name.lower()
    return kinds[0] if kinds else None  # all on 1 January: years; else months; else weeks


def _period_index(columns: Sequence[str], rows: Sequence[Sequence[object]]) -> tuple[int, str] | None:
    """The column splitting the rows by period, and its unit: the first whose every value is a timestamp truncated to
    a month, week or year (whatever the query named it). None when there is no such column."""
    for index, name in enumerate(columns):
        stamps = [_timestamp(row[index]) if index < len(row) else None for row in rows]
        if rows and all(stamp is not None for stamp in stamps):
            kind = _period_kind(name, [stamp.date() for stamp in stamps])
            if kind is not None:
                return index, kind
    return None


def _period_label(kind: str, day: date) -> str:
    if kind == "month":
        return f"{day:%B} {day.year}"
    if kind == "year":
        return str(day.year)
    return f"the week of {day.day} {day:%B} {day.year}"


def _period_totals(columns: Sequence[str], rows: Sequence[Sequence[object]], index: int, kind: str
                   ) -> dict[str, Decimal]:  # fmt: skip
    """Each period's total of each USD column, and the difference of two periods; nothing across periods. A
    period with a single row needs no total (it is the row), so a month-by-month list gets none."""
    usd = [i for i, name in enumerate(columns) if name.endswith("_usd")]
    groups: dict[date, list[Sequence[object]]] = {}
    for row in rows:
        groups.setdefault(_timestamp(row[index]).date(), []).append(row)  # _period_index checked every value
    if len(groups) < 2:
        return _totals(columns, rows)
    totals: dict[str, Decimal] = {}
    for i in usd:
        name = columns[i]
        sums = {day: sum((_as_decimal(row[i]) or Decimal(0) for row in group), Decimal(0))
                for day, group in sorted(groups.items())}  # fmt: skip
        if any(len(group) > 1 for group in groups.values()):
            totals |= {f"{name} ({_period_label(kind, day)})": total for day, total in sums.items()}
        if len(sums) == 2:
            (first, a), (second, b) = sums.items()
            label = f"{name} (difference between {_period_label(kind, first)} and {_period_label(kind, second)})"
            totals[label] = abs(b - a)
    return totals


def date_numbers(day: date) -> list[Decimal]:
    return [Decimal(day.day), Decimal(day.month), Decimal(day.year)]


def check_numbers(text: str, allowed: Sequence[Decimal], source: str) -> None:
    """Raise UnusableReply if the text states a number that is not one of `allowed`.

    A written number matches an allowed value if it equals it, or equals it rounded to the places written:
    "$29.70" matches 29.7011, "1000 g" matches 1000.000, "about $16" matches 16.20."""
    allowed_values = [abs(value) for value in allowed]
    wrong = [number for number in numbers_in(text) if not any(_matches(number, value) for value in allowed_values)]
    if wrong:
        listed = ", ".join(_plain(number) for number in wrong)
        raise UnusableReply(f"It states numbers that are not in {source}: {listed}")


def is_empty_result(rows: Sequence[Sequence[object]]) -> bool:
    """No rows, or only empty values (SUM over nothing is NULL): nothing matched."""
    return all(value is None for row in rows for value in row)


def as_text(rows: Sequence[Sequence[object]]) -> tuple[tuple[str | None, ...], ...]:
    """A result as text, for a table answer saved with the message (amounts stay exact)."""
    return tuple(tuple(_cell_text(value) for value in row) for row in rows)


def _numbers_of(value: object) -> list[Decimal]:
    if isinstance(value, datetime):
        return date_numbers(value.date())
    if isinstance(value, date):
        return date_numbers(value)
    number = _as_decimal(value)
    if number is not None:
        return [number]
    if isinstance(value, str):
        return numbers_in(value)
    return []


def _as_decimal(value: object) -> Decimal | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    return None


def _matches(written: Decimal, value: Decimal) -> bool:
    if written == value:
        return True
    places = max(0, -written.as_tuple().exponent)
    try:
        return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP) == written
    except ArithmeticError:  # more places than a Decimal can hold: it cannot be a rounding of the value
        return False


def _plain(number: Decimal) -> str:
    return format(number, "f")


def _cell_text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)
