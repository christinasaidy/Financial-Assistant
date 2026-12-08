from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.domain.assistant.answer import ModelReply
from app.domain.assistant.arabizi import Address
from app.domain.assistant.conversation import (
    DEFAULT_MODE,
    AnswerDetails,
    AssistantMode,
    Attempt,
    Conversation,
    Message,
    MessageRole,
    Rating,
)
from app.domain.assistant.memory import Memory
from app.domain.assistant.usage import CallTokens, TurnUsage
from app.domain.shared.currency import Currency


@dataclass(frozen=True)
class BudgetProposal:
    """A budget change the Standard assistant showed the user and asked them to confirm (2026-11-25). Nothing is
    set until a later question confirms it with exactly these values (the confirm_budget tool)."""

    category_id: int
    category: str
    currency: Currency
    limit_amount: Decimal
    year: int
    month: int  # the amount applies from this month onwards

    def to_record(self) -> dict:
        return {"category_id": self.category_id, "category": self.category, "currency": self.currency.value,
                "limit_amount": str(self.limit_amount), "year": self.year, "month": self.month}  # fmt: skip

    @staticmethod
    def from_record(record: Mapping) -> "BudgetProposal | None":
        """None for a record that is not a proposal (never trusted to be well formed)."""
        try:
            return BudgetProposal(int(record["category_id"]), str(record["category"]), Currency(record["currency"]),
                                  Decimal(str(record["limit_amount"])), int(record["year"]),
                                  int(record["month"]))  # fmt: skip
        except (KeyError, TypeError, ValueError, InvalidOperation):
            return None


@dataclass(frozen=True)
class CategoryProposal:
    """A new category the Standard assistant showed the user and asked them to confirm (2026-12-01). Nothing is
    created until a later question confirms it with exactly this name (the confirm_category tool)."""

    name: str  # already cleaned: trimmed, single spaces

    def to_record(self) -> dict:
        return {"name": self.name}

    @staticmethod
    def from_record(record: Mapping) -> "CategoryProposal | None":
        """None for a record that is not a proposal (never trusted to be well formed)."""
        name = record.get("name")
        return CategoryProposal(name) if isinstance(name, str) and name else None


@dataclass(frozen=True)
class ReceiptProposal:
    """Something paid with no receipt that the Standard assistant showed the user and asked them to confirm
    (2026-12-01, D076). Nothing is saved until a later question confirms it with exactly these values (the
    confirm_receipt tool). One that repeats is saved as a receipt and its subscription, as the hand form does (D072)."""

    shop: str  # already cleaned: trimmed, single spaces
    receipt_date: date
    currency: Currency
    amount: Decimal
    category_id: int
    category: str
    what: str  # "" when the user did not say
    repeats: str  # once, weekly, monthly or yearly

    def to_record(self) -> dict:
        return {"shop": self.shop, "receipt_date": self.receipt_date.isoformat(), "currency": self.currency.value,
                "amount": str(self.amount), "category_id": self.category_id, "category": self.category,
                "what": self.what, "repeats": self.repeats}  # fmt: skip

    @staticmethod
    def from_record(record: Mapping) -> "ReceiptProposal | None":
        """None for a record that is not a proposal (never trusted to be well formed)."""
        try:
            return ReceiptProposal(str(record["shop"]), date.fromisoformat(str(record["receipt_date"])),
                                   Currency(record["currency"]), Decimal(str(record["amount"])),
                                   int(record["category_id"]), str(record["category"]), str(record["what"]),
                                   str(record["repeats"]))  # fmt: skip
        except (KeyError, TypeError, ValueError, InvalidOperation):
            return None


def budget_proposals(execution: Mapping | None) -> tuple[BudgetProposal, ...]:
    """The changes an answer asked the user to confirm, from its saved execution record."""
    records = (execution or {}).get("budget_proposals") or []
    found = (BudgetProposal.from_record(record) for record in records if isinstance(record, Mapping))
    return tuple(proposal for proposal in found if proposal is not None)


def receipt_proposals(execution: Mapping | None) -> tuple[ReceiptProposal, ...]:
    """The receipts an answer asked the user to confirm, from its saved execution record (D076)."""
    records = (execution or {}).get("receipt_proposals") or []
    found = (ReceiptProposal.from_record(record) for record in records if isinstance(record, Mapping))
    return tuple(proposal for proposal in found if proposal is not None)


def awaiting_confirmation(execution: Mapping | None) -> str | None:
    """What an answer asked the user to say yes to, for the app's buttons (D077): "receipt", "budget" or
    "category"; "several" when it asked about more than one kind; None when it asked nothing."""
    kinds = [kind for kind, found in (("receipt", receipt_proposals(execution)), ("budget", budget_proposals(execution)),
                                      ("category", category_proposals(execution))) if found]  # fmt: skip
    if not kinds:
        return None
    return kinds[0] if len(kinds) == 1 else "several"


def category_proposals(execution: Mapping | None) -> tuple[CategoryProposal, ...]:
    """The new categories an answer asked the user to confirm, from its saved execution record."""
    records = (execution or {}).get("category_proposals") or []
    found = (CategoryProposal.from_record(record) for record in records if isinstance(record, Mapping))
    return tuple(proposal for proposal in found if proposal is not None)


@dataclass(frozen=True)
class QueryResult:
    sql: str  # exactly what ran
    columns: list[str]
    rows: list[tuple]
    truncated: bool  # more rows existed than the limit allows


@dataclass(frozen=True)
class SavedQuestion:
    conversation_id: int
    message_id: int


@dataclass(frozen=True)
class SourceReceipt:
    receipt_id: int
    available: bool  # False once the receipt has been deleted


@dataclass(frozen=True)
class MessageView:
    id: int
    role: MessageRole
    content: str
    created_at: datetime
    details: AnswerDetails | None
    source_receipts: list[SourceReceipt]
    rating: Rating | None
    understood: str | None = None  # what the query looked at, worked out from its SQL (answers only)


@dataclass(frozen=True)
class ConversationView:
    conversation: Conversation
    messages: list[MessageView]
    awaiting_confirmation: str | None = None  # what its last answer asked the user to say yes to (D077)


@dataclass(frozen=True)
class AskResult:
    conversation_id: int  # the new conversation's id when the question started one
    answer: MessageView
    mode: AssistantMode = DEFAULT_MODE  # the mode that answered (the conversation's)
    awaiting_confirmation: str | None = None  # what the answer asked the user to say yes to (D077)


@dataclass(frozen=True)
class QuestionOutcome:
    """What the SQL step came to (`AssistantService.run_question`). At most one of `result` and `reply` is set;
    neither means both attempts failed or the model could not be reached."""

    result: QueryResult | None  # the query's result, when the model wrote usable SQL
    reply: ModelReply | None  # or its clarifying question, refusal or short reply
    attempts: tuple[Attempt, ...]  # every call to the model, with why it could not be used
    unconfirmed: str | None = None  # a name the query used that the user never mentioned: the answer must say it


@dataclass(frozen=True)
class TurnRequest:
    """One question for the Standard workflow, with what the app already knows. The user comes from the signed-in
    request, never from the model."""

    user_id: int
    conversation_id: int
    turn_id: int
    question: str  # already cleaned
    history: tuple[Message, ...]  # the conversation's saved messages before this question, oldest first
    receipts_waiting: int  # receipts waiting for review, which no answer counts yet
    question_message_id: int | None = None  # the saved question (a memory saved in this turn records it)
    address: Address = Address.NEUTRAL  # the reply forms, from the gender chosen at sign-up
    memories: tuple[Memory, ...] = ()  # the user's saved memories (Standard only; never sent to Beta)
    # The budget changes the previous answer in this conversation asked the user to confirm: only these can be set.
    budget_proposals: tuple[BudgetProposal, ...] = ()
    category_proposals: tuple[CategoryProposal, ...] = ()  # likewise for new categories
    receipt_proposals: tuple[ReceiptProposal, ...] = ()  # likewise for receipts added by hand (D076)


@dataclass(frozen=True)
class WorkflowAnswer:
    content: str  # what the user is shown
    details: AnswerDetails  # saved with the answer, as for every assistant message
    execution: dict | None = None  # internal record of how it was answered, kept on the turn; never sent to clients
    usage: TurnUsage | None = None  # tokens and estimated cost; None: not known (Beta's model reports none)


# --- the Standard workflow's conversation with its model, in the app's own terms (no provider types) ---


@dataclass(frozen=True)
class ToolSpec:
    """A tool the model may call: its name, what it is for, and the JSON schema of its input."""

    name: str
    description: str
    input_schema: dict


@dataclass(frozen=True)
class TextPart:
    text: str


@dataclass(frozen=True)
class ToolCall:
    """The model asking for a tool. `id` pairs it with its result."""

    id: str
    name: str
    input: dict


@dataclass(frozen=True)
class ToolResult:
    call_id: str  # the ToolCall's id
    content: str  # JSON text
    is_error: bool = False


@dataclass(frozen=True)
class ChatMessage:
    """One message of the model conversation. `provider_content` is a model reply exactly as the provider returned
    it (with its thinking blocks); the adapter sends that back unchanged instead of rebuilding it from `parts`."""

    role: str  # "user" or "assistant"
    parts: tuple[TextPart | ToolCall | ToolResult, ...]
    provider_content: object | None = None


@dataclass(frozen=True)
class ChatRequest:
    system: str
    tools: tuple[ToolSpec, ...]
    messages: tuple[ChatMessage, ...]
    allow_tools: bool = True  # False: the model must answer now, without calling a tool


@dataclass(frozen=True)
class ModelUsage:
    """Tokens one call used, as the provider reported them. None means not reported (unknown), never zero."""

    input_tokens: int | None = None
    output_tokens: int | None = None
    cache_creation_input_tokens: int | None = None
    cache_read_input_tokens: int | None = None
    cache_write_5m_tokens: int | None = None  # the cache writes by lifetime, when reported
    cache_write_1h_tokens: int | None = None


@dataclass(frozen=True)
class ChatResponse:
    parts: tuple[TextPart | ToolCall, ...]
    stop_reason: str | None  # the provider's own value: end_turn, tool_use, max_tokens, refusal, ...
    model: str  # the model that actually answered
    usage: ModelUsage | None = None
    request_id: str | None = None
    provider_content: object | None = None  # to send back with the next request (see ChatMessage)

    @property
    def text(self) -> str:
        return "".join(part.text for part in self.parts if isinstance(part, TextPart)).strip()

    @property
    def tool_calls(self) -> tuple[ToolCall, ...]:
        return tuple(part for part in self.parts if isinstance(part, ToolCall))


@dataclass(frozen=True)
class ModeStatus:
    """Whether a mode is set up on this server. `available` means configured (a key and a model), not that the
    provider was reached: no call is made to find out."""

    mode: AssistantMode
    available: bool
    models: tuple[str, ...]
    reason: str | None = None  # why it is unavailable: not_configured, daily_limit or monthly_cap


@dataclass(frozen=True)
class UsageView:
    """A user's own questions per mode (all of them, also in conversations deleted since)."""

    today: dict[AssistantMode, int]
    this_month: dict[AssistantMode, int]
    standard_daily_limit: int | None  # None: no limit
    standard_left_today: int | None


@dataclass(frozen=True)
class NoticedMemories:
    """What the noticing model found worth remembering in one Standard message (D082): new notes, and corrections of
    saved memories by id (the whole new text). Nothing is saved until MemoryService checks them."""

    new: tuple[str, ...] = ()
    corrections: tuple[tuple[int, str], ...] = ()
    model: str = ""
    tokens: CallTokens | None = None  # None: the call reported none
