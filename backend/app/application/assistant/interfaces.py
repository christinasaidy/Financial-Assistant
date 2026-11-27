from collections.abc import Mapping, Sequence
from datetime import date
from typing import Protocol

from app.application.assistant.dtos import QueryResult
from app.domain.assistant.conversation import (
    AnswerDetails,
    Conversation,
    Message,
    MessageRole,
    Rating,
)
from app.domain.assistant.prompt import Exchange, Gender, UserNames


class SqlGuard(Protocol):
    def check(self, sql: str) -> str:
        """Return the SQL that may run (rebuilt from what was checked), or raise UnsafeQuery."""


class QueryRules(Protocol):
    """The answering rules for SQL that the guard already found safe."""

    def prepare(self, sql: str, names: UserNames, today: date) -> str:
        """Raise QueryRejected if the SQL breaks an answering rule (a loose or unknown name, the clock read
        directly); otherwise return it with CURRENT_DATE replaced by `today`."""

    def check_dates(self, sql: str, asked: str, today: date) -> None:
        """Raise QueryRejected if the SQL's dates were not asked for: only yesterday when `asked` (the earlier
        questions and the question) never names it, or last year's month when this year's has come and no year
        was mentioned."""

    def item_categories_query(self) -> str:
        """A query of each item the user bought with its category on their receipts and how many lines have it
        (item_name, category, lines), most lines first: "receipts first" (2026-11-25)."""

    def check_meaning(self, sql: str, question: str, history: Sequence[Exchange], names: UserNames,
                      today: date, item_categories: Mapping[str, str] | None = None) -> None:  # fmt: skip
        """`item_categories`: the category the user's receipts give each item they bought (the word table is used
        only for what they never bought). Raise QueryRejected if the SQL (as written, with CURRENT_DATE read as
        `today`) filters on a name the user never mentioned (NotMentioned, with the question the app asks after the repair), leaves out some of a kind
        the user named, reads a pharmacy word the wrong way, or, on a short follow-up, drops the previous turn's
        period or currency choice (domain/assistant/checks.py, 2026-11-25)."""

    def check_question_back(self, text: str, question: str, history: Sequence[Exchange], names: UserNames) -> None:
        """Raise QueryRejected if a question back (CLARIFY) should have been answered: "el saydaliyet" (all the
        user's pharmacies), "el saydaliye" when the user has only one; or asks which pharmacy without naming them."""

    def check_reply(self, form: str, text: str, question: str, history: Sequence[Exchange],
                    gender: Gender = Gender.NOT_GIVEN) -> str:  # fmt: skip
        """The question back or reply as it may be shown, for the user's gender (her woman's or neutral form of a
        masculine line); raise AppAsks / AppReplies for other wrong-gender text or a repeated reply."""


    def check_answer(self, text: str, question: str, result: QueryResult, today: date, name_known: bool = False
                     ) -> None:  # fmt: skip
        """Raise UnusableReply (ListIncomplete for a list) if the answer misses the one name its query filtered on,
        says yesterday or today about other days, or leaves items of a list out."""

    def fix_answer(self, text: str, result: QueryResult, today: date) -> str:
        """The answer with "3and" before the shops it names (her ruling), not "3al / la"."""

    def without_limit(self, sql: str) -> str | None:
        """The same query with no LIMIT or OFFSET, or None when it is not one plain SELECT."""

    def failure_hint(self, sql: str, error: str) -> str:
        """The database's error for the repair, saying which view has a column the query's view lacks."""

    def sizes_query(self, sql: str) -> str | None:
        """For a price comparison of one item between named shops: a query of the (vendor, size kind) pairs the
        item has there under the SQL's other conditions. None for any other SQL."""

    def size_hint(self, sql: str, result: QueryResult, sizes: QueryResult) -> str | None:
        """When the comparison's result misses a named shop and the item has a size kind at every one of them that
        the SQL left out: how to compare by it. Otherwise None."""

    def describe(self, sql: str) -> str | None:
        """What a query that ran looked at, for the line under its answer ("Looked at: laban at Spinneys, 1–31
        October 2026"), read from its conditions. None when any of them cannot be read, rather than a guess."""

    def sources_query(self, sql: str) -> str | None:
        """A query for the receipt_ids the result is based on, or None when it cannot be worked out reliably
        (a UNION, a WITH, or a subquery in FROM)."""


class ReadOnlyQueryRunner(Protocol):
    def run(self, user_id: int, sql: str) -> QueryResult:
        """Run already-checked SQL as the read-only assistant role, seeing only this user's rows.
        Raises QueryFailed if the database cannot run it."""


class AssistantModel(Protocol):
    """The language model. It writes the SQL (the fine-tuned adapter, once there is one) and the answers (the same
    base model without the adapter). Both raise ModelFailed if no usable response comes back, and
    ModelUnavailable if no model is configured."""

    sql_model: str  # the model names, saved with every attempt
    answer_model: str

    def write_sql(self, prompt: str) -> str: ...

    def write_answer(self, prompt: str) -> str: ...


class ConversationRepository(Protocol):
    def create(self, title: str) -> int: ...

    def exists(self, conversation_id: int) -> bool: ...

    def list_all(self) -> list[Conversation]:
        """Newest activity first, without messages."""

    def get(self, conversation_id: int) -> Conversation | None:
        """Without messages."""

    def delete(self, conversation_id: int) -> bool:
        """Its messages and ratings go with it. Returns False if there is no such conversation."""


class MessageRepository(Protocol):
    def add(
        self, conversation_id: int, role: MessageRole, content: str, details: AnswerDetails | None = None
    ) -> Message: ...

    def list_for(self, conversation_id: int) -> list[Message]:
        """Oldest first, each with its current rating."""

    def role_of(self, message_id: int) -> MessageRole | None:
        """None if there is no such message for this user."""


class FeedbackRepository(Protocol):
    def set(self, message_id: int, rating: Rating) -> None:
        """Create or replace the rating of an assistant answer."""

    def clear(self, message_id: int) -> bool: ...


class UserGenders(Protocol):
    def gender_of(self, user_id: int) -> Gender:
        """The gender the user gave at sign-up, as the prompt states it (NOT_GIVEN for "prefer not to say")."""
