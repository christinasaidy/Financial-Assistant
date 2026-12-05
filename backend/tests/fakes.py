"""In-memory stand-ins for the interfaces, so services and the API can be tested without a database."""

import threading
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.application.assistant.dtos import (
    ChatRequest,
    ChatResponse,
    ModelUsage,
    TextPart,
    ToolCall,
    TurnRequest,
    WorkflowAnswer,
)
from app.application.auth.interfaces import VerifiedIdentity, WaitingSignIn
from app.application.receipts.interfaces import FileLink, StoredFile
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
        if not any(path in paths for paths in self.files.values()):
            raise FileNotFoundError(path)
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


class InMemoryFileArchive:
    """The cloud copy of receipt files (D083), in memory. `failing` makes every save raise, as Azure unreachable
    would; `saved_hook` runs inside a save, to change things while a copy is being made; `age` dates the listing."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.failing = False
        self.saved_hook = None
        self.age = timedelta(0)

    def save(self, path: str, content: bytes, content_type: str) -> None:
        if self.failing:
            raise ConnectionError("Azure Storage is unreachable")
        if self.saved_hook:
            self.saved_hook(path)
        self.files[path] = content

    def read(self, path: str) -> bytes:
        if path not in self.files:
            raise FileNotFoundError(path)
        return self.files[path]

    def delete(self, path: str) -> None:
        self.files.pop(path, None)

    def user_ids(self) -> list[int]:
        return sorted({int(path.split("/")[0]) for path in self.files})

    def list_files(self, user_id: int) -> list[StoredFile]:
        when = datetime.now(UTC) - self.age
        return [StoredFile(path, when) for path in sorted(self.files) if path.startswith(f"{user_id}/")]

    def link(self, path: str) -> FileLink:
        return FileLink(f"https://archive.test/{path}?sig=x", datetime(2026, 12, 6, tzinfo=UTC))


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
        self.sign_ins_pending: set[str] = set()  # oids whose Microsoft sign-in is still to delete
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

    def delete(self, user_id: int, delete_sign_in: bool = False) -> bool:
        row = self._rows.pop(user_id, None)
        if row:
            self.deleted[row[0]] = datetime.now(UTC)
            if delete_sign_in:
                self.sign_ins_pending.add(row[0])
            else:
                self.sign_ins_pending.discard(row[0])
        return row is not None

    def sign_ins_to_delete(self, limit: int) -> list[WaitingSignIn]:
        waiting = [
            WaitingSignIn(oid, self.deleted[oid]) for oid in self.sign_ins_pending if self.find_by_oid(oid) is None
        ]
        return sorted(waiting, key=lambda each: each.deleted_at, reverse=True)[:limit]

    def mark_sign_in_deleted(self, oid: str) -> None:
        self.sign_ins_pending.discard(oid)


class FakeSignInAccounts:
    """Records the Microsoft sign-ins deleted and every one asked for; `fail` makes every deletion raise it, an oid
    in `failing` raises for that one only, and an oid in `unknown` is not known to Microsoft (yet)."""

    def __init__(self) -> None:
        self.deleted: list[str] = []
        self.asked: list[str] = []
        self.fail: Exception | None = None
        self.failing: set[str] = set()
        self.unknown: set[str] = set()

    def delete(self, oid: str) -> bool:
        self.asked.append(oid)
        if self.fail:
            raise self.fail
        if oid in self.failing:
            raise RuntimeError(f"Graph will not delete {oid}")
        if oid in self.unknown:
            return False
        self.deleted.append(oid)
        return True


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


class FakeEmailSender:
    """Stands in for Resend: keeps every email it was asked to send, sends nothing."""

    def __init__(self) -> None:
        self.sent: list[dict[str, str]] = []

    def send(self, to: str, subject: str, html: str, text: str) -> str:
        self.sent.append({"to": to, "subject": subject, "html": html, "text": text})
        return f"fake-{len(self.sent)}"
