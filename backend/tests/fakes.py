"""In-memory stand-ins for the interfaces, so services and the API can be tested without a database."""

import threading
from decimal import Decimal
from datetime import UTC, datetime

from app.application.assistant.dtos import (
    ChatRequest,
    ChatResponse,
    ModelUsage,
    TextPart,
    ToolCall,
    TurnRequest,
    WorkflowAnswer,
)
from app.application.auth.interfaces import VerifiedIdentity
from app.application.receipts.interfaces import StoredFile
from app.domain.assistant.conversation import AnswerDetails, AnswerKind, Attempt, Step
from app.domain.assistant.usage import TurnUsage
from app.domain.receipts.errors import ExtractionFailed
from app.domain.receipts.extraction import ExtractedReceipt
from app.domain.users.errors import InvalidToken
from app.domain.users.user import User, UserProfile


class FakeReceiptExtractor:
    """Returns a fixed extraction, or fails, and records how often it was called."""

    def __init__(self, result: ExtractedReceipt | None = None) -> None:
        self.result = result  # None means "the model could not read it"
        self.calls = 0
        self.category_names: list[str] = []
        self.known_names: list[str] = []

    def extract(self, content: bytes, content_type: str, category_names, known_names=()) -> ExtractedReceipt:
        self.calls += 1
        self.category_names = list(category_names)
        self.known_names = list(known_names)
        if self.result is None:
            raise ExtractionFailed
        return self.result


class FakeAssistantModel:
    """Gives the replies it was set up with, in order, and records every prompt. A reply that is an exception is
    raised instead. A call it has no reply for fails the test, so a test also proves how many calls were made."""

    sql_model = "fake-sql-model"
    answer_model = "fake-answer-model"

    def __init__(self, sql=(), answers=()) -> None:
        self.sql_replies = list(sql)
        self.answer_replies = list(answers)
        self.sql_prompts: list[str] = []
        self.answer_prompts: list[str] = []

    def write_sql(self, prompt: str) -> str:
        self.sql_prompts.append(prompt)
        return self._next(self.sql_replies, "SQL")

    def write_answer(self, prompt: str) -> str:
        self.answer_prompts.append(prompt)
        return self._next(self.answer_replies, "answer")

    @staticmethod
    def _next(replies: list, step: str) -> str:
        if not replies:
            raise AssertionError(f"The model was asked for an unexpected {step} reply")
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class InMemoryFileStorage:
    """Files by user, in memory. Paths in `cannot_delete` raise like a locked file would."""

    def __init__(self) -> None:
        self.files: dict[int, list[str]] = {}
        self.cannot_delete: set[str] = set()

    def save(self, user_id: int, content: bytes, extension: str) -> str:
        path = f"{user_id}/{len(self.files.get(user_id, []))}{extension}"
        self.files.setdefault(user_id, []).append(path)
        return path

    def read(self, path: str) -> bytes:
        return b""

    def delete(self, path: str) -> None:
        if path in self.cannot_delete:
            raise PermissionError(path)
        for paths in self.files.values():
            if path in paths:
                paths.remove(path)

    def user_ids(self) -> list[int]:
        return [user_id for user_id, paths in self.files.items() if paths]

    def list_files(self, user_id: int) -> list[StoredFile]:
        return [StoredFile(path, datetime.now(UTC)) for path in self.files.get(user_id, [])]


class FakeTokenVerifier:
    """Knows only the tokens a test puts in `tokens`."""

    def __init__(self) -> None:
        self.tokens: dict[str, VerifiedIdentity] = {}

    def verify(self, token: str) -> VerifiedIdentity:
        if token not in self.tokens:
            raise InvalidToken
        return self.tokens[token]


class InMemoryUserRepository:
    def __init__(self) -> None:
        self._rows: dict[int, tuple[str, User]] = {}  # id -> (oid, user)
        self.deleted: dict[str, datetime] = {}  # oid -> when its account was deleted
        self._next_id = 1
        self.writes = 0

    def find_by_oid(self, oid: str) -> User | None:
        return next((user for stored, user in self._rows.values() if stored == oid), None)

    def add(self, oid: str, profile: UserProfile) -> User:
        if existing := self.find_by_oid(oid):
            return existing
        user = _user(self._next_id, profile)
        self._next_id += 1
        self.writes += 1
        self._rows[user.id] = (oid, user)
        return user

    def update_profile(self, user_id: int, profile: UserProfile) -> None:
        self.writes += 1
        self._rows[user_id] = (self._rows[user_id][0], _user(user_id, profile))

    def get_by_id(self, user_id: int) -> User | None:
        row = self._rows.get(user_id)
        return row[1] if row else None

    def deleted_at(self, oid: str) -> datetime | None:
        return self.deleted.get(oid)

    def delete(self, user_id: int) -> bool:
        row = self._rows.pop(user_id, None)
        if row:
            self.deleted[row[0]] = datetime.now(UTC)
        return row is not None


def _user(user_id: int, profile: UserProfile) -> User:
    return User(user_id, profile.email, profile.first_name, profile.gender, profile.surname)


class FakeStandardAssistant:
    """Stands in for the Standard workflow: answers every question with `reply` and records each request. If
    `hold` is set, it waits until `release` is set before answering (to keep a turn running); a `fail` exception is
    raised instead of answering."""

    model = "fake-standard-model"

    def __init__(self, reply: str = "Standard answer") -> None:
        self.reply = reply
        self.requests: list[TurnRequest] = []
        self.fail: Exception | None = None
        self.hold = False
        self.started = threading.Event()  # set once a request has arrived
        self.release = threading.Event()

    def answer(self, request: TurnRequest) -> WorkflowAnswer:
        self.requests.append(request)
        self.started.set()
        if self.hold:
            assert self.release.wait(10), "the test never released the held answer"
        if self.fail is not None:
            raise self.fail
        attempt = Attempt(Step.ANSWER, self.model, self.reply)
        details = AnswerDetails(AnswerKind.REPLY, attempts=(attempt,))
        usage = TurnUsage(1, 0, 0, 0, 0, Decimal(0), "fake")  # a fake costs nothing, and says so
        return WorkflowAnswer(self.reply, details, {"fake": True, "outcome": "answered"}, usage)


class ScriptedChatModel:
    """Stands in for the Standard mode's hosted model: returns the scripted responses in order (a ModelFailed in the
    script is raised instead) and records every request it was sent."""

    model = "fake-sonnet"

    def __init__(self, *script) -> None:
        self.script = list(script)
        self.requests: list[ChatRequest] = []

    def respond(self, request: ChatRequest) -> ChatResponse:
        self.requests.append(request)
        if not self.script:
            raise AssertionError("the model was called more often than the test expected")
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def says(text: str, usage: ModelUsage | None = ModelUsage(10, 5, 0, 0)) -> ChatResponse:
    """A finished model reply."""
    return ChatResponse((TextPart(text),), "end_turn", "fake-sonnet", usage, "req_text", ("provider", text))


def calls(*tool_calls: tuple[str, str, dict], usage: ModelUsage | None = ModelUsage(10, 5, 0, 0)) -> ChatResponse:
    """A model reply asking for tools: (id, name, input) each."""
    parts = tuple(ToolCall(call_id, name, args) for call_id, name, args in tool_calls)
    return ChatResponse(parts, "tool_use", "fake-sonnet", usage, "req_tools", ("provider", tool_calls))
