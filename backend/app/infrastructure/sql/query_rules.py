"""The answering rules for generated SQL (assistant phase 3, approved by the user on 2026-11-03).

The guard (sql_guard.py) decides whether SQL is safe to run. These rules decide whether safe SQL answers the
question the way it must, and are kept apart so the guard's own job and tests stay as they were:
- names match exactly: no LIKE, ILIKE, SIMILAR TO or regular expressions on item, item_name, vendor or category
  ("water" must not find "water heater"), and a name compared with item_name, vendor or category must be one of
  the user's names given in the prompt. The second rule turns a made-up name into a clarifying question instead of
  an empty answer. Known limitation: only the names in the prompt count (at most 200 items, 100 vendors), so a
  very old item of a user with many items is refused;
- the date: the model writes CURRENT_DATE, which is replaced here by a fixed date (Beirut's today in the app, a set
  date in evaluation), so the saved SQL shows the date it used and can be run again with the same result. Reading
  the clock any other way (now(), CURRENT_TIMESTAMP, 'today'::date, ...) is refused, since receipts only have dates.

It also builds the query for the receipts an answer is based on ("based on N receipts").

And it checks the dates against what was asked (approved 2026-11-14, after the fine-tuned model invented periods):
- only yesterday, when neither the question nor an earlier one names it (a yesterday word, its weekday or its day);
- last year's month, when this year's has already come and no year was mentioned ("October" is the most recent one).

And, for a price comparison between named shops whose result misses one of them, it finds the size kinds the item has
at every one of those shops, so the comparison can be repaired with one the SQL left out (approved 2026-11-14: the
fine-tuned model compared "without a size" items that every shop sells by weight, and found nothing).

And it runs the checks on what the SQL step meant (approved 2026-11-25, domain/assistant/checks.py): names the user
mentioned, the category of a word, pharmacies, and the filters a chat's follow-up keeps. A name the user does not
have also gets the category to use instead when the word table knows one ("fuel" -> Transport).
"""

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.application.assistant.dtos import QueryResult
from app.domain.assistant import answer_checks, checks, reply_checks
from app.domain.assistant.errors import QueryRejected, UnusableReply
from app.domain.assistant.mentions import Mentions, WordTable
from app.domain.assistant.prompt import Exchange, Gender, UserNames
from app.infrastructure.sql.word_table import load_word_table

# Her reply forms and masculine words (exported from research/dataset/genders.py), for the reply checks (C1).
REPLY_FORMS_FILE = Path(__file__).resolve().parents[2] / "assistant_assets" / "arabizi" / "forms.json"


@lru_cache(maxsize=2)
def load_reply_forms(path: Path = REPLY_FORMS_FILE) -> reply_checks.ReplyForms:
    return reply_checks.ReplyForms.from_dict(json.loads(path.read_text(encoding="utf-8")))


_LOOSE_MATCHES = (exp.Like, exp.ILike, exp.SimilarTo, exp.RegexpLike, exp.RegexpILike)
_CLOCK = (exp.CurrentTimestamp, exp.CurrentTime, exp.CurrentDatetime, exp.Localtime, exp.Localtimestamp)
_CLOCK_WORDS = frozenset({"now", "today", "tomorrow", "yesterday"})  # PostgreSQL reads these as the server's clock
# The name columns, the list of the user's names each must come from, and how they are called in messages.
_NAME_COLUMNS = {"item_name": "items", "vendor": "vendors", "category": "categories"}
_LABELS = {"item": "Item", "item_name": "Item", "vendor": "Vendor", "category": "Category"}
_EXACT_COLUMN = {"item": "item_name", "item_name": "item_name", "vendor": "vendor", "category": "category"}
# The brand column is checked the same way (2026-11-30: the prompt lists the user's brands and says to use one exactly as
# listed), but it is kept apart from _NAME_COLUMNS, which also decides what a query "names" for the meaning checks.
_BRAND_COLUMN = {"brand": "brands"}
# Queries that list rows keep their order and limit, so the sources are exactly the rows shown.
_SOURCE_ALIAS = "source_receipt_id"
# The words for yesterday, the weekdays and a year, as the research dataset spells them (research/dataset/periods.py).
_YESTERDAY_WORDS = ("yesterday", "yday", "mbere7", "mberi7", "mbereh", "embere7", "mberha", "mberh")  # yday: texting
_WEEKDAY_WORDS = (
    ("monday", "tanayn", "tanain", "tnen", "tnein", "etnen"), ("tuesday", "taleta", "tleeta", "tleta"),
    ("wednesday", "erb3a", "orb3a", "erbaa", "arbi3a"), ("thursday", "khamis", "5amis", "khamees"),
    ("friday", "nhar el jem3a", "yom el jem3a", "jom3a"), ("saturday", "sabet", "sebet", "sabt"),
    ("sunday", "a7ad", "ahad"),
)  # fmt: skip
_YEAR_WORDS = ("year", "years", "sene", "sana")
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December")  # fmt: skip
# The size kinds a price comparison can use, in the order a repair suggests them, and what it says for each.
_SIZE_COLUMNS = frozenset({"size_unit", "size_amount"})
_SIZE_KIND = ("CASE WHEN size_unit IN ('g', 'ml') THEN 'g/ml' WHEN size_unit = 'pcs' THEN 'pcs' "
              "WHEN size_amount IS NULL THEN 'none' END")  # fmt: skip
_SIZE_HINTS = {
    "g/ml": ("has sizes in g or ml", "compare per 100 g or ml, with size_unit IN ('g', 'ml') and the price / "
                                     "size_amount * 100"),
    "pcs": ("has sizes in pieces", "compare per piece, with size_unit = 'pcs' and the price / size_amount"),
    "none": ("has no sizes", "compare per unit, with size_amount IS NULL"),
}  # fmt: skip


# The views' columns, as the prompt lists them (prompt.INSTRUCTIONS), in the order a repair suggests them: for a
# category, category_spending before purchases, as the prompt's rules say.
_VIEW_COLUMNS = {
    "receipts": frozenset({"receipt_id", "receipt_date", "vendor", "currency", "total", "total_usd", "total_lbp"}),
    "category_spending": frozenset({"receipt_id", "receipt_date", "vendor", "category", "currency", "amount",
                                    "amount_usd", "amount_lbp"}),
    "purchases": frozenset({"receipt_id", "receipt_date", "vendor", "item", "item_name", "category", "quantity",
                            "unit_price", "line_total", "size_amount", "size_unit", "currency", "line_total_usd",
                            "brand", "line_total_lbp"}),
}  # fmt: skip

# What the line under an answer says (approved 2026-11-14): only what the query filtered, never a guess.
_VIEWS = frozenset({"receipts", "purchases", "category_spending"})
_NAMED = ("item_name", "brand", "vendor", "category")
_SIZE_LABELS = {
    frozenset({"g/ml"}): "per 100 g or ml", frozenset({"pcs"}): "per piece",
    frozenset({"none"}): "items without a size", frozenset({"g/ml", "pcs"}): "items with a size",
}  # fmt: skip
_TRUNCATED = {"WEEK", "MONTH", "YEAR"}


@dataclass(frozen=True)
class _Comparison:
    item: str
    vendors: tuple[str, ...]
    used: frozenset[str]  # the size kinds its size conditions let through
    others: tuple[exp.Expression, ...]  # its other conditions (the item, the shops, the period)


class SqlGlotQueryRules:
    def __init__(self, table: WordTable | None = None) -> None:
        self._table = table if table is not None else load_word_table()
        self._mentions = Mentions(self._table)

    def prepare(self, sql: str, names: UserNames, today: date) -> str:
        tree = _parse(sql)
        _check_exact_names(tree, names, self._table)
        _check_no_clock(tree)
        dated = tree.transform(
            lambda node: exp.cast(exp.Literal.string(today.isoformat()), exp.DataType.Type.DATE)
            if isinstance(node, exp.CurrentDate)
            else node
        )
        return dated.sql(dialect="postgres")

    def check_dates(self, sql: str, asked: str, today: date) -> None:
        tree = _parse(sql)
        yesterday = today - timedelta(days=1)
        days = {_date_of(node.expression, today) for node in tree.find_all(exp.EQ) if _is_receipt_date(node.this)}
        if yesterday in days and not _names_the_day(asked, yesterday):
            raise QueryRejected(
                "The question does not mention yesterday: use the period it names, or no date filter if it names none"
            )
        if today in days and not _names_today(asked, today):
            raise QueryRejected(
                "The question does not mention today: use the period it names, or reply CLARIFY asking which period "
                "if it needs one"
            )
        _check_months_ago(sql, asked.rsplit("\n", 1)[-1], today)
        starts = {_date_of(node.expression, today) for node in tree.find_all(exp.GTE) if _is_receipt_date(node.this)}
        ends = {_date_of(node.expression, today) for node in tree.find_all(exp.LT) if _is_receipt_date(node.this)}
        for start in starts:
            if (start and start.day == 1 and _next_month(start) in ends and start.year == today.year - 1
                    and start.month <= today.month and not _mentions_a_year(asked)):  # fmt: skip
                latest = start.replace(year=today.year)
                raise QueryRejected(
                    f"A month named without a year is the most recent one: {_MONTHS[start.month - 1]} is "
                    f"receipt_date >= '{latest}' AND receipt_date < '{_next_month(latest)}'"
                )

    def check_reply(self, form: str, text: str, question: str, history: Sequence[Exchange],
                    gender: Gender = Gender.NOT_GIVEN) -> str:  # fmt: skip
        """The text of a question back or a short reply (domain/assistant/reply_checks.py), for the user's gender
        (sign-up asks it, 2026-11-27). A man's form is right for a man. For a woman, a masculine line her forms know
        becomes her woman's form; for a user who did not say, her neutral one. Any other masculine text for a woman or
        a user who did not say, or a reply the same as an earlier one, is sent back (AppReplies / AppAsks: after the
        repair, the app shows her approved neutral line)."""
        forms = load_reply_forms()
        if gender is not Gender.MAN:
            line = f"{form.upper()}: {text}"
            other = reply_checks.woman_form(line, forms) if gender is Gender.WOMAN else None
            other = other or reply_checks.neutral_form(line, forms)
            if other is not None:
                text = other.split(":", 1)[1].strip()
        fallback = checks.AppReplies if form == "reply" else checks.AppAsks
        arabizi = checks.is_arabizi(question) or checks.is_arabizi(text)
        line = (reply_checks.FALLBACK_REPLY if arabizi else reply_checks.ENGLISH_FALLBACK_REPLY) if form == "reply"             else (reply_checks.FALLBACK_CLARIFY if arabizi else reply_checks.ENGLISH_FALLBACK_CLARIFY)
        claimed = reply_checks.claimed_actions(text) if form == "reply" else []
        if claimed:  # 2026-11-26: after the repair, the app refuses (pointing to the Scan or Receipts screen)
            raise checks.AppRefuses(f"The assistant cannot add, scan, change or delete receipts, so never say it did "
                                    f"(not {', '.join(claimed)}): reply UNSUPPORTED")  # fmt: skip
        words = reply_checks.masculine_words(text, forms) if gender is not Gender.MAN else []
        if words and gender is Gender.WOMAN:
            raise fallback(f"The user is a woman: write it in the woman's form (not {', '.join(words)})", line)
        if words:
            raise fallback(f"The user's gender is not given: write it with no 'you' forms (not {', '.join(words)}), "
                           "as the neutral examples do", line)  # fmt: skip
        if form == "reply" and reply_checks.repeats(text, history):
            raise fallback("This reply is the same as an earlier one in this chat: answer the new message with a "
                           "different reply", line)  # fmt: skip
        return text

    def check_answer(self, text: str, question: str, result: QueryResult, today: date, name_known: bool = False
                     ) -> None:  # fmt: skip
        """The answer checks (domain/assistant/answer_checks.py): the name (not for a "w ghayro?" continuing an
        answer that named it: `name_known`), the day, then a list's items."""
        from app.infrastructure.sql.query_facts import read_facts

        try:
            facts = read_facts(result.sql, today)
        except QueryRejected:
            return
        named = None if name_known else answer_checks.name_problem(text, question, result.columns, facts, self._table,
                                                                                 result.rows)
        problem = (named or answer_checks.day_problem(text, result.columns, result.rows, facts, today))  # fmt: skip
        if problem:
            raise UnusableReply(problem)
        problem = answer_checks.list_problem(text, result.columns, result.rows, facts, self._table)
        if problem:
            raise answer_checks.ListIncomplete(problem)

    def fix_answer(self, text: str, result: QueryResult, today: date) -> str:
        """ "3al / la <shop>" -> "3and <shop>" for the shops of the query and its rows."""
        from app.infrastructure.sql.query_facts import read_facts

        try:
            vendors = list(read_facts(result.sql, today).values("vendor"))
        except QueryRejected:
            vendors = []
        if "vendor" in result.columns:
            index = list(result.columns).index("vendor")
            vendors += [str(row[index]) for row in result.rows if row[index]]
        return answer_checks.fix_place_words(text, vendors, self._table)

    def without_limit(self, sql: str) -> str | None:
        """The same query with no LIMIT or OFFSET (for "w ghayro?"), or None when it is not one plain SELECT."""
        try:
            tree = _parse(sql)
        except QueryRejected:
            return None
        if not isinstance(tree, exp.Select):
            return None
        tree.set("limit", None)
        tree.set("offset", None)
        return tree.sql(dialect="postgres")

    def every_shop(self, sql: str, question: str, earlier: str | None = None) -> str | None:
        """For "where did I buy it?" answered with the latest purchase only: the same filters, one row per shop with
        its count and latest date, so an item bought at two shops shows both (her pepsi chat, 2026-12-01: "from
        where" gave Le poulet, then "was it the same place" gave New Foodies alone). None when the query is not that
        shape, or when the question or the one before it asks for one time ("ekher marra", "last", "abel").
        Training lines taught the latest-only answer for a plain "where did i buy it?", so the app widens it."""
        if not _WHERE.search(fold_text(question)) or _ONE_TIME.search(fold_text(question)):
            return None
        if earlier is not None and _ONE_TIME.search(fold_text(earlier)):
            return None
        try:
            tree = _parse(sql)
        except QueryRejected:
            return None
        if not isinstance(tree, exp.Select) or _is_aggregate(tree) or tree.args.get("joins"):
            return None
        source = tree.args.get("from_") or tree.args.get("from")
        if source is None or not isinstance(source.this, exp.Table) or source.this.name != "purchases":
            return None
        columns = {projection.alias_or_name for projection in tree.expressions}
        if "vendor" not in columns or not columns <= _WHERE_COLUMNS:
            return None
        limit = tree.args.get("limit")
        if limit is None or limit.expression is None or limit.expression.sql() != "1":
            return None
        order = tree.args.get("order")
        first = order.expressions[0] if order is not None and order.expressions else None
        if first is None or not first.args.get("desc") or not _is_receipt_date(first.this):
            return None
        widened = tree.copy()
        for key in ("order", "limit", "offset", "distinct"):
            widened.set(key, None)
        widened.set("expressions", [
            exp.column("vendor"),
            exp.Count(this=exp.Distinct(expressions=[exp.column("receipt_id")])).as_("times"),
            exp.Max(this=exp.column("receipt_date")).as_("last_date"),
        ])  # fmt: skip
        newest_first = exp.Ordered(this=exp.column("last_date"), desc=True, nulls_first=True)  # Postgres's own default
        widened = widened.group_by("vendor").order_by(newest_first, exp.Ordered(this=exp.column("vendor"), nulls_first=False))
        return widened.sql(dialect="postgres")

    def with_brand(self, sql: str) -> str | None:
        """A query listing purchase lines with their item, with the brand added after the item when it is not there,
        so the answer can say it (her chips chat, 2026-12-02: "shu jebet chips" never fetched "master"). None for any
        other shape: sums, counts, GROUP BY, DISTINCT (a brand would split its rows), joins, SELECT *, or a view
        other than purchases. Extra columns change no row and no evaluation score (scoring.results_match)."""
        try:
            tree = _parse(sql)
        except QueryRejected:
            return None
        if (not isinstance(tree, exp.Select) or _is_aggregate(tree) or tree.args.get("joins")
                or tree.args.get("distinct") or tree.args.get("group")):  # fmt: skip
            return None
        source = tree.args.get("from_") or tree.args.get("from")
        if source is None or not isinstance(source.this, exp.Table) or source.this.name != "purchases":
            return None
        names = [projection.alias_or_name for projection in tree.expressions]
        if any(isinstance(projection, exp.Star) or isinstance(projection.this, exp.Star)
               for projection in tree.expressions):  # fmt: skip
            return None
        at = next((names.index(column) for column in ("item_name", "item") if column in names), None)
        if at is None or "brand" in names:
            return None
        widened = tree.copy()
        projections = list(widened.expressions)
        projections.insert(at + 1, exp.column("brand"))
        widened.set("expressions", projections)
        return widened.sql(dialect="postgres")

    def failure_hint(self, sql: str, error: str) -> str:
        """The database's error, with the view that has a missing column (C1, 2026-11-25: after "column category does
        not exist" on receipts, the retry dropped the category instead of moving to category_spending)."""
        found = re.search(r'column "?(?:[a-z_]+\.)?([a-z_]+)"? does not exist', error)
        if found is None:
            return error
        column = found.group(1)
        having = [view for view, columns in _VIEW_COLUMNS.items() if column in columns]
        try:
            used = sorted({table.name for table in _parse(sql).find_all(exp.Table) if table.name in _VIEW_COLUMNS})
        except QueryRejected:
            used = []
        if not having:
            return f"{error}: no view has a {column} column; use only the columns listed above"
        lacking = [view for view in used if view not in having]
        if not lacking:
            return error
        return (f"{error}: {' and '.join(lacking)} has no {column} column; {column} is in {' and '.join(having)}: "
                f"query {having[0]} instead, keeping every other condition of the question")  # fmt: skip

    def item_categories_query(self) -> str:
        return ("SELECT item_name, category, COUNT(*) AS lines FROM purchases WHERE item_name IS NOT NULL "
                "AND category IS NOT NULL GROUP BY item_name, category ORDER BY lines DESC")  # fmt: skip

    def check_meaning(self, sql: str, question: str, history: Sequence[Exchange], names: UserNames,
                      today: date, item_categories: Mapping[str, str] | None = None,
                      item_words: Mapping[str, Sequence[str]] | None = None) -> None:  # fmt: skip
        from app.infrastructure.sql.query_facts import read_facts  # it reads dates with this module's helpers

        earlier = checks.previous_exchange(history)
        previous = None
        if earlier is not None:
            try:
                previous = read_facts(earlier.reply, today)
            except QueryRejected:  # an earlier reply that is not SQL any more: nothing to keep
                previous = None
        checks.check_query(read_facts(sql, today), previous, checks.Asked(question, tuple(history)), names,
                           self._mentions, item_categories, item_words)  # fmt: skip

    def check_question_back(self, text: str, question: str, history: Sequence[Exchange], names: UserNames) -> None:
        checks.check_pharmacy_question(text, checks.Asked(question, tuple(history)), names)

    def sizes_query(self, sql: str) -> str | None:
        comparison = _comparison(_parse(sql))
        if comparison is None:
            return None
        query = exp.select("vendor", f"{_SIZE_KIND} AS size_kind").distinct().from_("purchases")
        return query.where(exp.and_(*comparison.others)).sql(dialect="postgres")

    def size_hint(self, sql: str, result: QueryResult, sizes: QueryResult) -> str | None:
        comparison = _comparison(_parse(sql))
        if comparison is None or "vendor" not in result.columns:
            return None
        column = result.columns.index("vendor")
        if {row[column] for row in result.rows} >= set(comparison.vendors):
            return None
        kinds: dict[str, set[str]] = {}
        for vendor, kind in sizes.rows:
            kinds.setdefault(vendor, set()).add(kind)
        common = set.intersection(*(kinds.get(vendor, set()) for vendor in comparison.vendors))
        for kind in _SIZE_HINTS:
            if kind in common and kind not in comparison.used:
                has, how = _SIZE_HINTS[kind]
                return f"{comparison.item} {has} at {_all_of(comparison.vendors)}: {how}"
        return None

    def describe(self, sql: str) -> str | None:
        tree = _parse(sql)
        if not isinstance(tree, exp.Select) or tree.args.get("with_") or tree.args.get("with") or tree.args.get("joins"):
            return None
        source = tree.args.get("from_") or tree.args.get("from")
        if source is None or not isinstance(source.this, exp.Table) or source.this.name not in _VIEWS:
            return None
        where = tree.args.get("where")
        conditions = [] if where is None else (
            list(where.this.flatten()) if isinstance(where.this, exp.And) else [where.this])  # fmt: skip
        found: dict[str, list[str]] = {"item_name": [], "brand": [], "vendor": [], "category": []}
        sizes, start, end = None, None, None
        for condition in conditions:
            if condition.find(exp.Select) is not None:
                return None
            names = _names(condition)
            if names is not None:
                found[names[0]] += names[1]
            elif _is_tax_left_out(condition):
                continue
            elif {column.name for column in condition.find_all(exp.Column)} <= _SIZE_COLUMNS and condition.find(exp.Column):
                sizes = _SIZE_LABELS.get(frozenset(_size_kinds(condition)))
                if sizes is None:
                    return None
            else:
                bound = _date_bound(condition)
                if bound is None:
                    return None
                start = max(filter(None, (start, bound[0])), default=None)
                end = min(filter(None, (end, bound[1])), default=None)
        what = _and(found["item_name"]) or (
            f"categor{'y' if len(found['category']) == 1 else 'ies'} {_and(found['category'])}" if found["category"]
            else "all your spending")  # fmt: skip
        if found["brand"]:
            what += f" (brand {_and(found['brand'])})"
        if found["vendor"]:
            what += f" at {_and(found['vendor'])}"
        return "Looked at: " + ", ".join(part for part in (what, sizes, _days(start, end)) if part)

    def sources_query(self, sql: str) -> str | None:
        tree = _parse(sql)
        if not isinstance(tree, exp.Select) or tree.args.get("with_") or tree.args.get("with"):
            return None
        source = (tree.args.get("from_") or tree.args.get("from"))
        if source is None or not isinstance(source.this, exp.Table):
            return None
        if any(not isinstance(join.this, exp.Table) for join in tree.args.get("joins") or []):
            return None
        receipt_id = exp.column("receipt_id", table=source.this.alias_or_name)

        if _is_aggregate(tree):
            # One row stands for many purchases: the sources are every row the filters matched (HAVING and LIMIT
            # are dropped, so for "top 3" this is wider than the rows shown; a known limitation).
            query = tree.copy()
            for key in ("group", "having", "order", "limit", "offset", "qualify", "distinct"):
                query.set(key, None)
            query.set("expressions", [receipt_id.as_("receipt_id")])
            query.set("distinct", exp.Distinct())
            return query.order_by("1").sql(dialect="postgres")

        # Each row is one purchase or receipt: keep the order and limit, so the sources are the rows shown.
        shown = tree.copy().select(receipt_id.as_(_SOURCE_ALIAS))
        query = exp.select(exp.column(_SOURCE_ALIAS)).distinct().from_(shown.subquery("shown")).order_by("1")
        return query.sql(dialect="postgres")

    def named_literals(self, sql: str) -> dict[str, set[str]]:
        found: dict[str, set[str]] = {"items": set(), "vendors": set(), "categories": set()}
        for comparison in _parse(sql).find_all(exp.EQ, exp.NEQ, exp.In):
            sides = [comparison.this, *comparison.expressions] if isinstance(comparison, exp.In) else [
                comparison.this, comparison.expression]  # fmt: skip
            named = [side for side in sides if isinstance(side, exp.Column) and side.name in _NAME_COLUMNS]
            if named:
                kind = _NAME_COLUMNS[named[0].name]
                found[kind] |= {side.this for side in sides if isinstance(side, exp.Literal) and side.is_string}
        return found


# "where": the place words of a "where did I buy it?" question; "one time": the words that ask for one purchase.
_WHERE = re.compile(r"(?<![a-z0-9])(wein|wen|wayn|wain|where|ma7al|mahal|ma7el)(?![a-z0-9])")
_ONE_TIME = re.compile(r"(?<![a-z0-9])(ekher|akher|e5er|a5er|ekhir|akhir|a5ir|last|latest|recent|recently|abel|2abel|"
                       r"abl|2abl|ablo|2ablo|abla|2abla|before|previous|awal|awwal|2awal|first)"
                       r"(?![a-z0-9])")  # fmt: skip
_WHERE_COLUMNS = frozenset({"receipt_date", "vendor", "receipt_id", "item_name", "item", "brand"})


def fold_text(text: str) -> str:
    return " ".join(text.lower().split())


def _parse(sql: str) -> exp.Expression:
    try:
        return sqlglot.parse_one(sql, read="postgres")
    except SqlglotError as exc:
        raise QueryRejected("This is not valid SQL") from exc


def _check_exact_names(tree: exp.Expression, names: UserNames, table: WordTable) -> None:
    labels = {**_LABELS, "brand": "Brand"}
    exact = {**_EXACT_COLUMN, "brand": "brand"}
    columns = {**_NAME_COLUMNS, **_BRAND_COLUMN}
    for match in tree.find_all(*_LOOSE_MATCHES):
        for column in match.find_all(exp.Column):
            if column.name in labels:
                raise QueryRejected(
                    f"{labels[column.name]} names must match exactly: use {exact[column.name]} = '<name>' "
                    "with a name from the list"
                )

    allowed = {"items": names.items, "vendors": names.vendors, "categories": names.categories, "brands": names.brands}
    for comparison in tree.find_all(exp.EQ, exp.NEQ, exp.In):
        sides = [comparison.this, *comparison.expressions] if isinstance(comparison, exp.In) else [
            comparison.this, comparison.expression]  # fmt: skip
        named = [side for side in sides if isinstance(side, exp.Column) and side.name in columns]
        wrapped = [side for side in sides if not isinstance(side, exp.Column) and _has_name_column(side, columns)]
        if wrapped and any(_is_text(side) for side in sides):  # a name; COUNT(DISTINCT vendor) = 2 compares a number
            # lower(vendor) = 'spinneys' would get past the name list below, so names are compared as they are.
            column = next(c.name for side in wrapped for c in side.find_all(exp.Column) if c.name in columns)
            raise QueryRejected(f"Compare {column} with a name exactly as listed, without functions around it")
        if not named:
            continue
        kind = columns[named[0].name]
        for side in sides:
            if isinstance(side, exp.Literal) and side.is_string and side.this not in allowed[kind]:
                instead = checks.fallback_for(side.this, names, table) if kind in ("items", "categories") else None
                raise QueryRejected(
                    f"'{side.this}' is not one of the user's {kind}: use a name from the list, or reply CLARIFY"
                    + (f"; {instead}" if instead else "")
                )


def _has_name_column(node: exp.Expression, columns=_NAME_COLUMNS) -> bool:
    if isinstance(node, (exp.Select, exp.Subquery)):  # a subquery's own columns are checked on their own
        return False
    return any(column.name in columns for column in node.find_all(exp.Column))


def _check_no_clock(tree: exp.Expression) -> None:
    if any(True for _ in tree.find_all(*_CLOCK)):
        raise QueryRejected("Use CURRENT_DATE for dates; now(), CURRENT_TIMESTAMP and similar are not allowed")
    for cast in tree.find_all(exp.Cast):
        value = cast.this
        if isinstance(value, exp.Literal) and value.is_string and value.this.strip().lower() in _CLOCK_WORDS:
            raise QueryRejected(f"Use CURRENT_DATE for dates, not '{value.this}'")


def _is_receipt_date(node: exp.Expression) -> bool:
    return isinstance(node, exp.Column) and node.name == "receipt_date"


def _date_of(node: exp.Expression, today: date) -> date | None:
    """The date a simple date expression stands for ('2026-11-02', CAST(... AS DATE), CURRENT_DATE, minus days)."""
    if isinstance(node, exp.CurrentDate):
        return today
    if isinstance(node, exp.Cast):
        return _date_of(node.this, today)
    if isinstance(node, exp.Literal) and node.is_string:
        try:
            return date.fromisoformat(node.this)
        except ValueError:
            return None
    if isinstance(node, exp.Sub) and isinstance(node.expression, exp.Literal) and not node.expression.is_string:
        day = _date_of(node.this, today)
        return day - timedelta(days=int(node.expression.this)) if day and node.expression.this.isdigit() else None
    return None


def _next_month(day: date) -> date:
    return date(day.year + day.month // 12, day.month % 12 + 1, 1)


def _mentions(text: str, word: str) -> bool:
    """A whole word or phrase (Arabizi digits count as letters: 'erb3a', 'a7ad')."""
    return re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", text.lower()) is not None


def _names_the_day(asked: str, day: date) -> bool:
    words = _YESTERDAY_WORDS + _WEEKDAY_WORDS[day.weekday()] + (str(day.day), day.isoformat())
    return any(_mentions(asked, word) for word in words)


# "today" as the research dataset and her chats spell it (C1, 2026-11-25: B44 made up "today" for advice).
_TODAY_WORDS = ("today", "tday", "lyom", "lyawm", "lyum", "elyom", "el yom", "l yom", "hal yom", "alyom", "lyome", "lyoum", "elyoum",
                "hal nhar", "hayda el nhar", "heda el nhar", "el nhar", "nharda", "tonight", "this morning", "el sob7",
                "sob7", "3ashiye", "hal 3ashiye", "hal masa")  # fmt: skip


def _names_today(asked: str, today: date) -> bool:
    words = _TODAY_WORDS + _WEEKDAY_WORDS[today.weekday()] + (str(today.day), today.isoformat())
    return any(_mentions(asked, word) for word in words)


# "mn shahrein" alone is the month two months ago, not the last two months (her ruling, 2026-11-25), and "mn jem3ten"
# alone the week two weeks ago (her ruling, 2026-11-26). Years ("mn sene") are not decided.
_TWO_WEEKS = ("jem3ten", "jem3tein", "jem3tain", "jeme3ten", "jeme3tein", "jeme3tain", "jim3ten", "jim3tein")
_WEEKS_WORD = r"(?:jema3|jma3|jemaa|asabi3|weeks)"
_TWO_MONTHS = ("shahrein", "shahrain", "shahren", "shahreyn", "shahrayn", "chahrein", "chahrain", "shahrin")
_MONTH_COUNTS = {"tlet": 3, "tlat": 3, "arba3": 4, "arba3t": 4, "arbaa": 4, "khams": 5, "5ams": 5, "set": 6, "sit": 6,
                 "sab3": 7, "saba3": 7, "tmen": 8, "tmn": 8, "tes3": 9, "tisa3": 9, "3asher": 10, "3ashr": 10}
_MONTHS_WORD = r"(?:oshhor|eshhor|ashhor|shhour|shhur|shhor|chhour|eshehr|ushhur)"
_FROM = r"(?:mn|men|min|mon)"
_UP_TO_NOW = re.compile(r"(?<![a-z0-9])(la hala2|la halla2|la halae|la hala|la halla|la lyom|la elyom|lal yom|"
                        r"la hon|until|till|to now|so far|ekher|akher|el ekhrin|li fato|li mar2o|li mara2o|hal|"
                        r"la hadit hala2|la hadit halla2|la 7adit hala2|hadit hala2)"  # her "la hadit hala2" (2026-11-22)
                        r"(?![a-z0-9])")  # fmt: skip


def months_ago(question: str) -> int | None:
    """N for a bare "mn shahrein" / "mn 3 oshhor" (the month N months ago), None for anything else ("mn shahrein la
    hala2", "ekher shahrein": the last N months)."""
    text = " ".join(re.findall(r"[a-z0-9']+", question.lower()))
    if _UP_TO_NOW.search(text):
        return None
    if re.search(rf"(?<![a-z0-9]){_FROM} (?:{'|'.join(_TWO_MONTHS)})(?![a-z0-9])", text):
        return 2
    found = re.search(rf"(?<![a-z0-9]){_FROM} (\d{{1,2}}|{'|'.join(_MONTH_COUNTS)}) {_MONTHS_WORD}(?![a-z0-9])", text)
    if found is None:
        return None
    count = int(found.group(1)) if found.group(1).isdigit() else _MONTH_COUNTS[found.group(1)]
    return count if 2 <= count <= 11 else None


def weeks_ago(question: str) -> int | None:
    """N for a bare "mn jem3ten" / "mn 3 jema3" (the week N weeks ago), None for anything else ("mn jem3ten la hala2",
    "ekher jem3ten": the last N weeks)."""
    text = " ".join(re.findall(r"[a-z0-9']+", question.lower()))
    if _UP_TO_NOW.search(text):
        return None
    if re.search(rf"(?<![a-z0-9]){_FROM} (?:{'|'.join(_TWO_WEEKS)})(?![a-z0-9])", text):
        return 2
    found = re.search(rf"(?<![a-z0-9]){_FROM} (\d{{1,2}}|{'|'.join(_MONTH_COUNTS)}) {_WEEKS_WORD}(?![a-z0-9])", text)
    if found is None:
        return None
    count = int(found.group(1)) if found.group(1).isdigit() else _MONTH_COUNTS[found.group(1)]
    return count if 2 <= count <= 8 else None


def _check_months_ago(sql: str, question: str, today: date) -> None:
    """A bare "mn shahrein" / "mn jem3ten" must be that one month or week (months_ago, weeks_ago)."""
    from app.infrastructure.sql.query_facts import read_facts

    if (count := months_ago(question)) is not None:
        months = today.year * 12 + today.month - 1 - count
        start = date(months // 12, months % 12 + 1, 1)
        end = _next_month(start)
        unit, named = "month", f"{_MONTHS[start.month - 1]} {start.year}"
    elif (count := weeks_ago(question)) is not None:
        start = today - timedelta(days=today.weekday() + 7 * count)
        end = start + timedelta(days=7)
        last = end - timedelta(days=1)
        first = f"{start.day} {_MONTHS[start.month - 1]}" if start.month != last.month else str(start.day)
        unit, named = "week", f"{first} to {last.day} {_MONTHS[last.month - 1]} {last.year}"
    else:
        return
    if read_facts(sql, today).period != (start, end - timedelta(days=1)):
        raise QueryRejected(
            f"'mn' with {count} {unit}s and nothing after it is the {unit} {count} {unit}s ago ({named}), not the last "
            f"{count} {unit}s: use receipt_date >= '{start}' AND receipt_date < '{end}'"
        )


def _mentions_a_year(asked: str) -> bool:
    return re.search(r"(?<!\d)(19|20)\d\d(?!\d)", asked) is not None or any(_mentions(asked, w) for w in _YEAR_WORDS)


def _comparison(tree: exp.Expression) -> _Comparison | None:
    """A price comparison of one item between named shops in purchases, or None."""
    if not isinstance(tree, exp.Select) or tree.args.get("with_") or tree.args.get("with") or tree.args.get("joins"):
        return None
    if tree.args.get("limit") or tree.args.get("having"):  # it may leave a shop out on purpose ("only the cheapest")
        return None
    source = tree.args.get("from_") or tree.args.get("from")
    where = tree.args.get("where")
    if source is None or not isinstance(source.this, exp.Table) or source.this.name != "purchases" or where is None:
        return None
    conditions = list(where.this.flatten()) if isinstance(where.this, exp.And) else [where.this]
    item, vendors, used, others = None, (), {"g/ml", "pcs", "none"}, []
    for condition in conditions:
        columns = {column.name for column in condition.find_all(exp.Column)}
        if columns & _SIZE_COLUMNS:
            used &= _size_kinds(condition)
            continue
        others.append(condition)
        if isinstance(condition, exp.EQ) and _is_column(condition.this, "item_name") and _is_text(condition.expression):
            item = condition.expression.this
        if isinstance(condition, exp.In) and _is_column(condition.this, "vendor"):
            if all(_is_text(value) for value in condition.expressions):
                vendors = tuple(value.this for value in condition.expressions)
    if item is None or len(vendors) < 2:
        return None
    return _Comparison(item, vendors, frozenset(used), tuple(others))


def _size_kinds(condition: exp.Expression) -> set[str]:
    """The size kinds a size condition lets through; all of them when it is not one of the usual shapes."""
    if isinstance(condition, exp.Is) and _is_column(condition.this, "size_amount"):
        return {"none"}
    if isinstance(condition, exp.Not) and isinstance(condition.this, exp.Is):
        return {"g/ml", "pcs"} if _is_column(condition.this.this, "size_amount") else {"g/ml", "pcs", "none"}
    if isinstance(condition, (exp.EQ, exp.In)) and _is_column(condition.this, "size_unit"):
        units = [condition.expression] if isinstance(condition, exp.EQ) else condition.expressions
        values = {value.this for value in units if _is_text(value)}
        return {"g/ml"} if values and values <= {"g", "ml"} else {"pcs"} if values == {"pcs"} else {"g/ml", "pcs", "none"}
    return {"g/ml", "pcs", "none"}


def _is_column(node: exp.Expression, name: str) -> bool:
    return isinstance(node, exp.Column) and node.name == name


def _is_text(node: exp.Expression) -> bool:
    return isinstance(node, exp.Literal) and node.is_string


def _names(condition: exp.Expression) -> tuple[str, list[str]] | None:
    """(column, names) for `item_name = 'laban'` or `vendor IN ('Spinneys', 'Carrefour')`, otherwise None."""
    if isinstance(condition, exp.EQ) and isinstance(condition.this, exp.Column) and _is_text(condition.expression):
        values = [condition.expression]
    elif isinstance(condition, exp.In) and isinstance(condition.this, exp.Column) and condition.expressions:
        values = condition.expressions
    else:
        return None
    if condition.this.name not in _NAMED or not all(_is_text(value) for value in values):
        return None
    return condition.this.name, [value.this for value in values]


def _is_tax_left_out(condition: exp.Expression) -> bool:  # the top categories leave this one out; nothing to say
    return (isinstance(condition, exp.NEQ) and _is_column(condition.this, "category")
            and _is_text(condition.expression) and condition.expression.this == "Tax, discounts & rounding")  # fmt: skip


def _date_bound(condition: exp.Expression) -> tuple[date | None, date | None] | None:
    """The first and last day (both included) a comparison of receipt_date with a readable date allows."""
    if not isinstance(condition, (exp.EQ, exp.GTE, exp.GT, exp.LT, exp.LTE)) or not _is_receipt_date(condition.this):
        return None
    day = _day(condition.expression)
    if day is None:
        return None
    one = timedelta(days=1)
    return {exp.EQ: (day, day), exp.GTE: (day, None), exp.GT: (day + one, None), exp.LT: (None, day - one),
            exp.LTE: (None, day)}[type(condition)]  # fmt: skip


def _day(node: exp.Expression) -> date | None:
    """The date of a date expression the rules leave in saved SQL: a date, CAST, DATE_TRUNC, plus or minus days or
    an INTERVAL. None for anything else."""
    if isinstance(node, exp.Paren):
        return _day(node.this)
    if isinstance(node, exp.Cast) or (isinstance(node, exp.Literal) and node.is_string):
        return _date_of(node, date.min)
    if isinstance(node, (exp.TimestampTrunc, exp.DateTrunc)):
        day, unit = _day(node.this), str(node.args.get("unit") or "").upper().strip("'")
        if day is None or unit not in _TRUNCATED:
            return None
        if unit == "WEEK":
            return day - timedelta(days=day.weekday())
        return day.replace(day=1) if unit == "MONTH" else day.replace(month=1, day=1)
    if isinstance(node, (exp.Add, exp.Sub)):
        day, sign = _day(node.this), 1 if isinstance(node, exp.Add) else -1
        step = node.expression
        if day is None:
            return None
        if isinstance(step, exp.Literal) and not step.is_string and str(step.this).isdigit():
            return day + sign * timedelta(days=int(step.this))
        if isinstance(step, exp.Interval):
            return _plus(day, sign, step)
    return None


def _plus(day: date, sign: int, interval: exp.Interval) -> date | None:
    words = f"{interval.this.this if isinstance(interval.this, exp.Literal) else ''} {interval.args.get('unit') or ''}"
    parts = words.lower().split()
    if len(parts) != 2 or not parts[0].isdigit():
        return None
    count, unit = int(parts[0]) * sign, parts[1].rstrip("s")
    if unit == "day":
        return day + timedelta(days=count)
    if unit == "week":
        return day + timedelta(weeks=count)
    if unit in ("month", "year"):
        months = day.year * 12 + day.month - 1 + (count if unit == "month" else 12 * count)
        year, month = divmod(months, 12)
        last = (_next_month(date(year, month + 1, 1)) - timedelta(days=1)).day
        return date(year, month + 1, min(day.day, last))
    return None


def _days(start: date | None, end: date | None) -> str:
    def day(d: date) -> str:
        return f"{d.day} {_MONTHS[d.month - 1]} {d.year}"

    if start is None and end is None:
        return "all dates"
    if start is None:
        return f"until {day(end)}"
    if end is None:
        return f"from {day(start)}"
    if start == end:
        return day(start)
    if (start.year, start.month) == (end.year, end.month):
        return f"{start.day}–{day(end)}"
    if start.year == end.year:
        return f"{start.day} {_MONTHS[start.month - 1]} – {day(end)}"
    return f"{day(start)} – {day(end)}"


def _and(names: Sequence[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}" if names else ""


def _all_of(vendors: Sequence[str]) -> str:
    if len(vendors) == 2:
        return f"both {vendors[0]} and {vendors[1]}"
    return f"all of {', '.join(vendors[:-1])} and {vendors[-1]}"


def _is_aggregate(tree: exp.Select) -> bool:
    if tree.args.get("group") or tree.args.get("having") or tree.args.get("distinct"):
        return True
    return any(
        projection.find(exp.AggFunc) is not None or projection.find(exp.Window) is not None
        for projection in tree.expressions
    )
