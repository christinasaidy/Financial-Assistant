import logging
import time
from collections.abc import Callable, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import replace
from datetime import date
from decimal import Decimal

from app.application.assistant.dtos import (
    AskResult,
    ConversationView,
    MessageView,
    ModeStatus,
    QueryResult,
    QuestionOutcome,
    SavedQuestion,
    SourceReceipt,
    TurnRequest,
    UsageView,
    WorkflowAnswer,
    awaiting_confirmation,
    budget_proposals,
    category_proposals,
    receipt_proposals,
)
from app.application.assistant.interfaces import (
    AssistantModel,
    MemoryNoticer,
    QueryRules,
    ReadOnlyQueryRunner,
    SqlGuard,
    StandardAssistant,
)
from app.application.assistant.memory_service import MemoryService, MemorySource
from app.application.shared.unit_of_work import UnitOfWork, UnitOfWorkFactory
from app.domain.assistant import answer as answers
from app.domain.assistant import answer_checks, app_messages, follow_ups
from app.domain.assistant.answer import ReplyForm
from app.domain.assistant.answer_checks import ListIncomplete
from app.domain.assistant.app_messages import for_question
from app.domain.assistant.arabizi import address_for
from app.domain.assistant.checks import (
    AppAsks,
    AppRefuses,
    AppReplies,
    OnePharmacy,
    is_arabizi,
)
from app.domain.assistant.conversation import (
    DEFAULT_MODE,
    AnswerDetails,
    AnswerKind,
    AssistantMode,
    Attempt,
    Conversation,
    Message,
    MessageRole,
    Rating,
    Step,
    Turn,
    TurnStatus,
    clean_idempotency_key,
    clean_question,
    title_from,
)
from app.domain.assistant.errors import (
    AssistantModeConflict,
    CannotRateQuestion,
    ConversationNotFound,
    DailyLimitReached,
    IdempotencyKeyReused,
    MessageNotFound,
    ModelFailed,
    ModelUnavailable,
    QueryFailed,
    QueryRejected,
    TurnInProgress,
    TurnSuperseded,
    UnsafeQuery,
    UnusableReply,
)
from app.domain.assistant.memory import Memory
from app.domain.assistant.prompt import (
    VIEW_CATEGORIES,
    Exchange,
    Gender,
    UserNames,
    answer_repair_prompt,
    build_answer_prompt,
    build_prompt,
    history_result,
    prompt_gender,
    recent_exchanges,
    repair_prompt,
)
from app.domain.assistant.usage import (
    Pricing,
    StandardQuota,
    TurnUsage,
    over_cap,
    turn_usage,
)
from app.domain.budgets.budget import budgets_for_month
from app.domain.receipts.normalization import MAX_NAME_WORDS, names_for_prompt
from app.domain.receipts.status import ReceiptStatus

logger = logging.getLogger(__name__)

ITEM_NAMES_LIMIT = 200  # the same list receipt reading offers the vision model
VENDOR_NAMES_LIMIT = 100
# The brands listed in the prompt (2026-11-30), most recently used first. 100 like the vendors: a user's brands are
# fewer than their items (the 58 training users have 0 to 44), and the list is one short line.
BRAND_NAMES_LIMIT = 100
ATTEMPTS_PER_STEP = 2  # the first try and one repair
APP_WRITER = "app"  # an attempt written by the app itself (its question back after check 1), not by a model
DEFAULT_HISTORY_EXCHANGES = 6
DEFAULT_HISTORY_CHARACTERS = 6000
# A question back may name a small count the user did not type ("azdak awal 3 oshhor mn el sene?", "ekher 10
# iyem?"): months, weeks or days, never an amount. Her call, 2026-11-24: 27 approved questions back were refused.
CLARIFY_COUNTS = tuple(Decimal(n) for n in range(1, 32))
# The support lines a reply may name when a user says they are in distress ("be2tol 7ale"): Embrace Lifeline, Lebanon's
# emotional support and suicide prevention line, 1564. A short reply may otherwise only repeat the question's numbers.
SUPPORT_LINES = (Decimal(1564),)
# A turn still running after this long is taken to be abandoned (its worker stopped or hung) and given up, so the
# conversation can be asked again. Above the Beta workflow's worst case: four model calls, each up to twice 60 s.
DEFAULT_TURN_TIMEOUT_SECONDS = 900.0
DEFAULT_TIME_ZONE = "Asia/Beirut"  # whose days and months the usage counts are in, without a quota


LATEST_TURN = 2**62  # previous_execution of a turn id after every real one: the conversation's latest turn
# How long an answer waits, once written, for the memory noticer (D082): above the noticer's own call timeout, so a
# slow call still ends in its own error. Past it the answer is saved without a Noted line.
DEFAULT_NOTICING_WAIT_SECONDS = 30.0
# The memory noticer's calls run beside the Standard answer, never holding a database connection.
_NOTICING = ThreadPoolExecutor(max_workers=4, thread_name_prefix="memory-noticing")

class AssistantService:
    """Answers spending questions and keeps the conversations they belong to.

    `ask` answers a question in its conversation's mode: Beta (the fine-tuned model's SQL workflow, below) or
    Standard (a separate workflow, injected). Both share the conversations, the turn rules and the saved answers.
    `save_question` and `save_answer` save one message each, for tests and tools; the rest is what the
    conversation screens need.
    """

    def __init__(
        self,
        uow: UnitOfWorkFactory,
        guard: SqlGuard,
        runner: ReadOnlyQueryRunner,
        rules: QueryRules,
        model: AssistantModel,
        today: Callable[[], date] = date.today,
        history_exchanges: int = DEFAULT_HISTORY_EXCHANGES,
        history_characters: int = DEFAULT_HISTORY_CHARACTERS,
        *,
        history_results: bool = False,
        standard: StandardAssistant | None = None,
        beta_available: bool = True,
        turn_timeout_seconds: float = DEFAULT_TURN_TIMEOUT_SECONDS,
        standard_quota: StandardQuota | None = None,
        noticer: MemoryNoticer | None = None,
        memories: MemoryService | None = None,
        noticing_pricing: Pricing | None = None,
        noticing_wait_seconds: float = DEFAULT_NOTICING_WAIT_SECONDS,
    ) -> None:
        """The positional arguments are the Beta workflow's (the research evaluation builds the service with them
        alone). `standard` is the Standard workflow, None when it is not configured: its conversations are then
        answered "not available", exactly as Beta's are without a model; neither mode ever answers for the other.
        `beta_available` only says whether Beta's model is configured, for `modes()`. `standard_quota` holds the
        Standard limits (None: no limits). `noticer` and `memories`, both or neither, note what is worth remembering
        from each Standard question (D082), its cost priced with `noticing_pricing` and added to the question's."""
        self._uow = uow
        self._guard = guard
        self._runner = runner
        self._rules = rules
        self._model = model
        self._today = today
        self._history_exchanges = history_exchanges
        self._history_characters = history_characters
        self._history_results = history_results
        self._standard = standard
        self._beta_available = beta_available
        self._turn_timeout = turn_timeout_seconds
        self._quota = standard_quota
        self._noticer = noticer if memories is not None else None
        self._memories = memories
        self._noticing_pricing = noticing_pricing
        self._noticing_wait = noticing_wait_seconds

    # --- answering a question (decisions approved by the user on 2026-11-03) ---

    def ask(
        self,
        user_id: int,
        conversation_id: int | None,
        question: str,
        *,
        mode: AssistantMode | None = None,
        idempotency_key: str | None = None,
    ) -> AskResult:
        """Answer a question and save both, in a new conversation if no id is given.

        A new conversation is answered in `mode` (the original Beta workflow when it is not given). A conversation
        keeps its mode: `mode` may be left out for it, and a different one is refused before anything is saved or
        any model is called. The question is answered in a turn: saved first, on its own, so it is kept even if
        answering fails; at most one turn of a conversation runs at a time (TurnInProgress otherwise, with nothing
        saved). With an `idempotency_key`, a repeated request returns the first one's saved answer instead of
        answering again. No database transaction is open while a model is answering.

        Beta: the model writes SQL (or asks, refuses or replies), the guard and the answering rules check it, it runs
        as the read-only role, the model writes the answer from the result and every number in it is checked against
        that result. Each model step gets one second attempt, told what was wrong with the first."""
        question = clean_question(question)
        key = clean_idempotency_key(idempotency_key)
        turn, replay, capped = self._start_turn(user_id, conversation_id, question, mode, key)
        if replay is not None:
            return replay
        try:
            answer = _capped_answer() if capped else self._run_turn(user_id, turn)
        except Exception as exc:
            self._fail_turn(user_id, turn.id, type(exc).__name__)
            raise
        self._record_usage(user_id, turn.id, answer)
        return self._finish_turn(user_id, turn, answer)

    def modes(self, user_id: int | None = None) -> list[ModeStatus]:
        """Which modes are configured on this server (no provider is called to find out). For a user, Standard is
        also unavailable once they reached today's limit or the app reached this month's cap."""
        standard_models = (self._standard.model,) if self._standard is not None else ()
        beta_models = tuple(dict.fromkeys((self._model.sql_model, self._model.answer_model)))
        reason = None if self._standard is not None else "not_configured"
        if reason is None and user_id is not None and self._quota is not None:
            with self._uow(user_id) as work:
                reason = self._limit_reached(work)
        return [
            ModeStatus(AssistantMode.STANDARD, reason is None, standard_models, reason),
            ModeStatus(AssistantMode.BETA, self._beta_available, beta_models,
                       None if self._beta_available else "not_configured"),
        ]  # fmt: skip

    def usage(self, user_id: int) -> UsageView:
        """The user's own question counts (kept when conversations are deleted), and today's Standard questions left."""
        zone = self._quota.time_zone if self._quota else DEFAULT_TIME_ZONE
        with self._uow(user_id) as work:
            today = {mode: work.usage.count_since(mode, "day", zone) for mode in AssistantMode}
            month = {mode: work.usage.count_since(mode, "month", zone) for mode in AssistantMode}
        limit = self._quota.daily_questions_per_user if self._quota else None
        left = None if limit is None else max(limit - today[AssistantMode.STANDARD], 0)
        return UsageView(today, month, limit, left)

    def _limit_reached(self, work: UnitOfWork) -> str | None:
        """Why one more Standard question may not be asked now ("daily_limit" or "monthly_cap"), or None."""
        quota = self._quota
        limit = quota.daily_questions_per_user
        if limit is not None and work.usage.count_since(AssistantMode.STANDARD, "day", quota.time_zone) >= limit:
            return "daily_limit"
        spent, unpriced = work.usage.standard_month_spending(quota.time_zone)
        return "monthly_cap" if over_cap(spent, unpriced, quota) else None

    # --- one turn: start, run, finish ---

    def _start_turn(
        self, user_id: int, conversation_id: int | None, question: str, mode: AssistantMode | None, key: str | None
    ) -> tuple[Turn, AskResult | None, bool]:
        """Save the question, claim the conversation's turn and reserve its usage, or return the earlier answer to a
        repeated request. Raises (with nothing saved) for another user's conversation, a mode conflict, a turn still
        running, or a user past today's Standard limit. The last value says the app's monthly Standard cap is reached:
        the question is then answered "not available" without calling the model.

        A Standard start holds the app-wide start lock until its transaction ends: the limits are checked and the
        question reserved while no other Standard question can start, so two at once cannot both slip under a limit."""
        with self._uow(user_id) as work:  # on its own, so it stays done: give up a turn whose worker stopped
            earlier = work.turns.find_by_key(key) if key is not None else None
            target = earlier.conversation_id if earlier is not None else conversation_id
            if target is not None:
                work.turns.give_up_abandoned(target, self._turn_timeout)

        with self._uow(user_id) as work:
            if key is not None:
                earlier = work.turns.find_by_key(key)
                if earlier is not None:
                    return earlier, self._replay(work, earlier, conversation_id, question, mode), False
            if conversation_id is None:
                chosen = mode or DEFAULT_MODE
                conversation_id = work.conversations.create(title_from(question), chosen)
            else:
                saved_mode = work.conversations.mode_of(conversation_id)
                if saved_mode is None:
                    raise ConversationNotFound
                if mode is not None and mode is not saved_mode:
                    raise AssistantModeConflict
                chosen = saved_mode
            capped = False
            if chosen is AssistantMode.STANDARD and self._standard is not None and self._quota is not None:
                work.usage.lock_standard_starts()
                reason = self._limit_reached(work)
                if reason == "daily_limit":  # raising rolls back the conversation made just now, if any
                    raise DailyLimitReached
                capped = reason == "monthly_cap"
            message = work.messages.add(conversation_id, MessageRole.USER, question)
            turn_id = work.turns.start(conversation_id, message.id, chosen, key)
            if turn_id is None:  # raising rolls back the question (and a conversation made just now)
                raise TurnInProgress
            work.usage.reserve(turn_id, chosen)
        turn = Turn(turn_id, conversation_id, message.id, question, chosen, TurnStatus.RUNNING, idempotency_key=key)
        return turn, None, capped

    def _replay(
        self, work: UnitOfWork, earlier: Turn, conversation_id: int | None, question: str, mode: AssistantMode | None
    ) -> AskResult:
        same = earlier.question == question and conversation_id in (None, earlier.conversation_id)
        if not same or (mode is not None and mode is not earlier.mode):
            raise IdempotencyKeyReused
        if earlier.status is TurnStatus.RUNNING:
            raise TurnInProgress
        if earlier.status is TurnStatus.FAILED or earlier.answer_message_id is None:
            raise IdempotencyKeyReused("That request failed without an answer; ask again with a new Idempotency-Key")
        message = work.messages.get(earlier.answer_message_id)
        if message is None:
            raise ConversationNotFound
        return AskResult(earlier.conversation_id, self._view(work, message), earlier.mode)

    def _run_turn(self, user_id: int, turn: Turn) -> WorkflowAnswer:
        standard = turn.mode is AssistantMode.STANDARD and self._standard is not None
        with self._uow(user_id) as work:
            messages = work.messages.list_for(turn.conversation_id)
            waiting = work.receipts.count_with_status(ReceiptStatus.NEEDS_REVIEW)
            # Standard only: memories. Beta's prompt is its training contract: the training lines state the user's
            # gender (man, woman or not given), so Beta gets the sign-up answer as the prompt's gender (2026-11-27).
            memories = tuple(work.memories.list_all()) if standard else ()
            signed_up = work.profile.gender()
            address = address_for(signed_up) if standard else None
            # The budget changes and new categories the previous answer asked to confirm: the only ones this
            # question may set or create.
            previous = work.turns.previous_execution(turn.conversation_id, turn.id) if standard else None
            proposals, new_categories = budget_proposals(previous), category_proposals(previous)
            new_receipts = receipt_proposals(previous)
        if turn.mode is AssistantMode.BETA:
            history = recent_exchanges(messages, self._history_exchanges, self._history_characters,
                                       with_results=self._history_results)
            content, details = self._answer(user_id, turn.question, history, waiting, prompt_gender(signed_up))
            models = sorted({attempt.model for attempt in details.attempts})
            execution = {"workflow": "beta", "models": models, "outcome": details.kind.value,
                         "model_calls": len(details.attempts), "duration_ms": details.duration_ms}  # fmt: skip
            # Beta's model reports no tokens: they stay unknown, never 0.
            usage = TurnUsage(len(details.attempts), None, None, None, None, None, None)
            return WorkflowAnswer(content, details, execution, usage)
        if self._standard is None:
            return _not_available("not_configured")
        before = tuple(message for message in messages if message.id != turn.question_message_id)
        request = TurnRequest(user_id, turn.conversation_id, turn.id, turn.question, before, waiting,
                              turn.question_message_id, address, memories, proposals, new_categories,
                              new_receipts)  # fmt: skip
        noticing = self._start_noticing(turn.question, before, memories)
        answer = self._standard.answer(request)
        return self._with_noticed(user_id, turn, answer, noticing)

    # --- memories noticed in a Standard question (D082) ---

    def _start_noticing(self, question: str, before: Sequence[Message], memories: Sequence[Memory]) -> Future | None:
        """Send the question to the memory noticer, to run while the Standard model answers."""
        if self._noticer is None:
            return None
        previous = next((m.content for m in reversed(before) if m.role is MessageRole.ASSISTANT), None)
        return _NOTICING.submit(self._noticer.notice, question, previous, tuple(memories))

    def _with_noticed(self, user_id: int, turn: Turn, answer: WorkflowAnswer, noticing: Future | None) -> WorkflowAnswer:
        """The answer with what was noted (its Noted line), the noticer's cost added to the question's, and a record of
        it in the turn's execution. The answer matters more: a noticer that fails or is late only leaves a record."""
        if noticing is None or self._noticer is None or self._memories is None:
            return answer
        record: dict[str, object] = {"model": self._noticer.model}
        try:
            found = noticing.result(timeout=self._noticing_wait)
        except FutureTimeout:
            logger.warning("The memory noticer was too late for turn %s", turn.id)
            return replace(answer, execution=_noticing_record(answer, record | {"outcome": "too late"}))
        except Exception as exc:  # noqa: BLE001 - ModelFailed, or anything else: never the answer's failure
            logger.warning("The memory noticer failed for turn %s: %s", turn.id, type(exc).__name__)
            return replace(answer, execution=_noticing_record(answer, record | {"outcome": f"failed: {type(exc).__name__}"}))
        cost = turn_usage([found.tokens], self._noticing_pricing)
        record |= {"model": found.model or self._noticer.model, "found": len(found.new) + len(found.corrections),
                   "input_tokens": cost.input_tokens, "output_tokens": cost.output_tokens,
                   "dollars": str(cost.dollars) if cost.dollars is not None else None,
                   "pricing_version": cost.pricing_version}  # fmt: skip
        saved: tuple[Memory, ...] = ()
        try:
            source = MemorySource(turn.conversation_id, turn.question_message_id)
            saved = self._memories.save_noticed(user_id, found, source)
            record["outcome"] = "saved" if saved else "nothing"
        except Exception as exc:
            logger.exception("Could not save the memories noticed in turn %s", turn.id)
            record["outcome"] = f"failed to save: {type(exc).__name__}"
        record["saved"] = len(saved)
        details = replace(answer.details, noted=tuple(memory.text for memory in saved))
        return replace(answer, details=details, usage=_plus(answer.usage, cost),
                       execution=_noticing_record(answer, record))  # fmt: skip

    def _finish_turn(self, user_id: int, turn: Turn, answer: WorkflowAnswer) -> AskResult:
        with self._uow(user_id) as work:
            if not work.conversations.hold(turn.conversation_id):  # deleted while answering: never recreated
                raise ConversationNotFound
            message = work.messages.add(turn.conversation_id, MessageRole.ASSISTANT, answer.content, answer.details)
            if not work.turns.complete(turn.id, message.id, answer.execution):
                raise TurnSuperseded  # given up as abandoned meanwhile; this rolls the late answer back
            return AskResult(turn.conversation_id, self._view(work, message), turn.mode,
                             awaiting_confirmation(answer.execution))  # fmt: skip

    def _fail_turn(self, user_id: int, turn_id: int, problem: str) -> None:
        try:
            with self._uow(user_id) as work:
                work.turns.fail(turn_id, problem)
                work.usage.finish(turn_id, f"failed: {problem}", None)  # its cost stays unknown: counted as reserved
        except Exception:  # the original error matters more; the turn is given up later as abandoned
            logger.exception("Could not mark turn %s as failed", turn_id)

    def _record_usage(self, user_id: int, turn_id: int, answer: WorkflowAnswer) -> None:
        """On its own, before the answer is saved: the tokens were spent even if the answer is then not saved (its
        conversation deleted meanwhile, or the turn given up). Best effort: an unrecorded question stays counted at
        the reserve."""
        outcome = (answer.execution or {}).get("outcome") or answer.details.kind.value
        try:
            with self._uow(user_id) as work:
                work.usage.finish(turn_id, str(outcome), answer.usage)
        except Exception:
            logger.exception("Could not record the usage of turn %s", turn_id)

    def run_question(self, user_id: int, question: str, history: Sequence[Exchange] = (),
                     gender: Gender = Gender.NOT_GIVEN) -> QuestionOutcome:  # fmt: skip
        """The SQL step on its own: the model turns the question into SQL (or asks, refuses or replies), the guard
        and the answering rules check it, and it runs as the read-only role, with one repair. Nothing is saved.

        `ask` answers with it, and the research evaluation scores it, so both always run exactly the same step.
        Raises ModelUnavailable if no model is configured."""
        question = clean_question(question)
        names = self.prompt_names(user_id)
        attempts: list[Attempt] = []
        unconfirmed: list[str] = []
        outcome = self._write_sql(user_id, question, names, list(history), attempts, self.item_categories(user_id),
                                  gender, self.item_words(user_id), unconfirmed)  # fmt: skip
        return QuestionOutcome(
            result=outcome if isinstance(outcome, QueryResult) else None,
            reply=outcome if isinstance(outcome, answers.ModelReply) else None,
            attempts=tuple(attempts),
            unconfirmed=unconfirmed[-1] if unconfirmed and isinstance(outcome, QueryResult) else None,
        )

    def prompt_names(self, user_id: int) -> UserNames:
        """The user's item, vendor, category, brand, subscription and budget names exactly as the SQL step's prompt lists them. The research
        dataset builds its training prompts with these, so training matches what the app sends."""
        with self._uow(user_id) as work:
            return UserNames(
                items=names_for_prompt(work.receipts.known_item_names(ITEM_NAMES_LIMIT, MAX_NAME_WORDS),
                                       ITEM_NAMES_LIMIT),
                vendors=work.vendors.recent_names(VENDOR_NAMES_LIMIT),
                categories=[category.name for category in work.categories.list_all()] + list(VIEW_CATEGORIES),
                brands=[brand.name for brand in work.names.brands(BRAND_NAMES_LIMIT)],
                subscriptions=sorted({item.name for item in work.subscriptions.list_all()}, key=str.lower),
                budgets=self._budgeted_categories(work),
            )  # fmt: skip

    def _budgeted_categories(self, work: UnitOfWork) -> list[str]:
        """The categories with a budget this month, by name (a budget repeats until a new amount is set)."""
        today = self._today()
        month = date(today.year, today.month, 1)
        applying = budgets_for_month(work.budgets.list_up_to(month), month)
        names = {category.id: category.name for category in work.categories.list_all()}
        return sorted((names[category_id] for category_id in applying if category_id in names), key=str.lower)

    def item_words(self, user_id: int) -> dict[str, tuple[str, ...]]:
        """The words saved with each of the user's items (the receipt reader's search words, the printed text in Latin
        letters), for the meaning check: a word the word table does not know can still name the user's own item."""
        with self._uow(user_id) as work:
            return {known.name: spellings for known, spellings in work.names.item_spellings(ITEM_NAMES_LIMIT)}

    def item_categories(self, user_id: int) -> dict[str, str]:
        """The category the user's own receipts give each item they bought (the one on most of its lines), read
        with the read-only role. The meaning checks use it before the word table ("receipts first", her decision of
        2026-11-25). Empty if it cannot be read: the checks then use the word table alone."""
        try:
            result = self.run_query(user_id, self._rules.item_categories_query())
        except (UnsafeQuery, QueryFailed) as exc:
            logger.warning("The categories of the user's items could not be read: %s", exc)
            return {}
        found: dict[str, str] = {}
        for item, category, _ in result.rows:  # most lines first, so the first category of an item wins
            found.setdefault(item, category)
        return found

    def _answer(
        self, user_id: int, question: str, history: list[Exchange], waiting: int, gender: Gender = Gender.NOT_GIVEN
    ) -> tuple[str, AnswerDetails]:
        started = time.perf_counter()
        attempts: list[Attempt] = []

        def finished(kind: AnswerKind, content: str, **found: object) -> tuple[str, AnswerDetails]:
            if kind is AnswerKind.ANSWER and waiting:  # receipts not confirmed yet are not counted: say so
                content = f"{content} {app_messages.review_note(question, waiting)}"
            if kind is AnswerKind.ANSWER and (screen := app_messages.receipt_screen(question)) is not None:
                content = f"{content} {screen}"  # the question also asked to add or delete a receipt (2026-11-26)
            duration_ms = round((time.perf_counter() - started) * 1000)
            return content, AnswerDetails(kind, attempts=tuple(attempts), duration_ms=duration_ms, **found)

        if follow_ups.is_what_else(question):
            handled = self._what_else(user_id, question, history, attempts, gender)
            if handled is not None:
                return finished(AnswerKind.ANSWER, handled[0], **handled[1])
        if follow_ups.is_explain_again(question):
            handled = self._explain_again(user_id, question, history, attempts, gender)
            if handled is not None:
                return finished(AnswerKind.ANSWER, handled[0], **handled[1])
        try:
            outcome = self.run_question(user_id, question, history, gender)
        except ModelUnavailable:
            return finished(AnswerKind.ERROR, for_question(question).not_available)
        attempts.extend(outcome.attempts)
        if outcome.reply is not None:
            if outcome.reply.form is ReplyForm.UNSUPPORTED:
                return finished(AnswerKind.UNSUPPORTED, app_messages.unsupported(question, gender.value))
            kind = AnswerKind.CLARIFY if outcome.reply.form is ReplyForm.CLARIFY else AnswerKind.REPLY
            return finished(kind, outcome.reply.text)
        if outcome.result is None:
            return finished(AnswerKind.ERROR, for_question(question).failure)

        result = outcome.result
        if answers.is_empty_result(result.rows):  # nothing matched: no need to ask the model to say so
            return finished(AnswerKind.ANSWER, app_messages.no_matches(question, result.sql), sql=result.sql,
                            row_count=len(result.rows), result=history_result(()))
        receipt_ids = self._sources(user_id, result.sql)
        text = self._write_answer(question, result, receipt_ids, attempts, gender,
                                  earlier_questions=tuple(e.question for e in history),
                                  must_name=outcome.unconfirmed)  # fmt: skip
        found: dict[str, object] = {"sql": result.sql, "receipt_ids": receipt_ids or (), "row_count": len(result.rows),
                                    "result": history_result(result.rows)}
        if text is None:  # no answer passed the number check: show the result itself
            text = for_question(question).table_intro
            found |= {"columns": tuple(result.columns), "rows": answers.as_text(result.rows)}
        return finished(AnswerKind.ANSWER, text, **found)

    def _what_else(
        self, user_id: int, question: str, history: list[Exchange], attempts: list[Attempt],
        gender: Gender = Gender.NOT_GIVEN,
    ) -> tuple[str, dict[str, object]] | None:
        """ "w ghayro? / what else?" straight after a query (C1, 2026-11-25): that query again without its LIMIT, keeping
        only the rows the answers since it have not shown. None when it does not apply (no query before, a total, or
        it cannot be run): the question then goes to the model as before."""
        shown: list[str] = []
        earlier = None
        for exchange in reversed(history):  # the query, and any "w ghayro?" answered after it
            shown.append(exchange.shown)
            if not follow_ups.is_what_else(exchange.question):
                earlier = exchange
                break
        if earlier is None or earlier.reply.startswith(("CLARIFY:", "REPLY:")) or earlier.reply == "UNSUPPORTED":
            return None
        written = self._rules.without_limit(earlier.reply)
        if written is None:
            return None
        try:
            sql = self._rules.prepare(written, self.prompt_names(user_id), self._today())
            result = self.run_query(user_id, sql)
        except (UnsafeQuery, QueryRejected, QueryFailed) as exc:
            logger.warning("A 'what else' query could not be run again: %s", exc)
            return None
        rest = follow_ups.rest_of(result.columns, result.rows, shown)
        if rest is None:
            return None
        attempts.append(Attempt(Step.SQL, APP_WRITER, written))
        found: dict[str, object] = {"sql": sql, "row_count": len(rest), "result": history_result(rest)}
        rest_result = QueryResult(sql, result.columns, rest, result.truncated and bool(rest))
        text = self._write_answer(question, rest_result, None, attempts, gender,
                                  earlier_questions=tuple(e.question for e in history),
                                  nothing_else=not rest)  # fmt: skip
        if text is None and not rest:  # her forms, when the model's sentence fails twice
            text = follow_ups.nothing_else(question, is_arabizi(question))
            attempts.append(Attempt(Step.ANSWER, APP_WRITER, text))
            return text, found
        if text is None:
            text = for_question(question).table_intro
            found |= {"columns": tuple(result.columns), "rows": answers.as_text(rest)}
        return text, found

    def _explain_again(
        self, user_id: int, question: str, history: list[Exchange], attempts: list[Attempt],
        gender: Gender = Gender.NOT_GIVEN,
    ) -> tuple[str, dict[str, object]] | None:
        """ "ma fhemet / shra7le aktar / sorry? / shu ya3ne" straight after an answer (C1, 2026-11-25): its query again,
        and the answer written more simply. None when the turn before was not an answer: the model answers as before."""
        if not history:
            return None
        earlier = history[-1]
        if not earlier.shown or earlier.reply.startswith(("CLARIFY:", "REPLY:")) or earlier.reply == "UNSUPPORTED":
            return None
        try:
            sql = self._rules.prepare(earlier.reply, self.prompt_names(user_id), self._today())
            result = self.run_query(user_id, sql)
        except (UnsafeQuery, QueryRejected, QueryFailed) as exc:
            logger.warning("An answer could not be explained again: %s", exc)
            return None
        if answers.is_empty_result(result.rows):
            return None
        attempts.append(Attempt(Step.SQL, APP_WRITER, earlier.reply))
        receipt_ids = self._sources(user_id, result.sql)
        text = self._write_answer(earlier.question, result, receipt_ids, attempts, gender,
                                  earlier_questions=tuple(e.question for e in history[:-1]),
                                  simpler=(earlier.shown, question))  # fmt: skip
        found: dict[str, object] = {"sql": result.sql, "receipt_ids": receipt_ids or (), "row_count": len(result.rows),
                                    "result": history_result(result.rows)}
        if text is None:
            text = for_question(question).table_intro
            found |= {"columns": tuple(result.columns), "rows": answers.as_text(result.rows)}
        return text, found

    def _write_sql(
        self, user_id: int, question: str, names: UserNames, history: list[Exchange], attempts: list[Attempt],
        item_categories: dict[str, str] | None = None, gender: Gender = Gender.NOT_GIVEN,
        item_words: dict[str, tuple[str, ...]] | None = None, unconfirmed: list[str] | None = None,
    ) -> QueryResult | answers.ModelReply | None:
        """The query's result, or the model's clarifying question, refusal or reply. None if both attempts failed
        or the model could not be reached (it already waited and retried once by then). `unconfirmed` gets the name
        the query used that the user never mentioned, if any (the answer then has to say it)."""
        today = self._today()  # one date for the prompt and for CURRENT_DATE, so they can never disagree
        # Sign-up's answer (2026-11-27): the man's or woman's forms, or no gendered "you" when the user did not say.
        prompt = build_prompt(question, names, today, history, gender=gender)
        asked = "\n".join([*(exchange.question for exchange in history), question])  # a follow-up keeps its period
        current = prompt
        app_asks: AppAsks | None = None  # check 1 or 3 on the last attempt: then the app asks the user itself
        asked_again: answers.ModelReply | None = None  # one pharmacy, asked about twice: that question goes through
        for _ in range(ATTEMPTS_PER_STEP):
            output = None
            reply = None
            app_asks = asked_again = None
            try:
                output = self._model.write_sql(current)
                reply = answers.read_reply(output)
                if reply.form is ReplyForm.SQL:
                    written = self._guard.check(reply.text)
                    sql = self._rules.prepare(written, names, today)
                    self._rules.check_dates(sql, asked, today)
                    name = self._rules.check_meaning(written, question, history, names, today, item_categories,
                                                     item_words)  # fmt: skip
                    if name is not None and unconfirmed is not None:
                        unconfirmed.append(name)
                    try:
                        outcome: QueryResult | answers.ModelReply = self.run_query(user_id, sql)
                    except QueryFailed as exc:  # say which view has a missing column (C1, 2026-11-25)
                        raise QueryFailed(self._rules.failure_hint(written, str(exc))) from exc
                    hint = self._size_hint(user_id, sql, outcome)
                    if hint is not None:
                        raise QueryRejected(hint)
                else:
                    allowed = answers.numbers_in(question)
                    if reply.form is ReplyForm.CLARIFY:
                        allowed = [*allowed, *CLARIFY_COUNTS]
                    if reply.form is ReplyForm.REPLY:
                        allowed = [*allowed, *SUPPORT_LINES]
                    answers.check_numbers(reply.text, allowed, "the question")
                    if reply.form is ReplyForm.CLARIFY:
                        self._rules.check_question_back(reply.text, question, history, names)
                    if reply.form in (ReplyForm.CLARIFY, ReplyForm.REPLY):  # the user's gender (C1)
                        reply = answers.ModelReply(reply.form, self._rules.check_reply(reply.form.value, reply.text,
                                                                                       question, history, gender))
                    outcome = reply
            except ModelUnavailable:
                raise
            except ModelFailed as exc:
                attempts.append(Attempt(Step.SQL, self._model.sql_model, None, str(exc)))
                return None
            except (UnusableReply, UnsafeQuery, QueryRejected, QueryFailed) as exc:
                attempts.append(Attempt(Step.SQL, self._model.sql_model, output, str(exc)))
                current = repair_prompt(prompt, output, str(exc))
                app_asks = exc if isinstance(exc, AppAsks) else None
                asked_again = reply if isinstance(exc, OnePharmacy) else None
                continue
            attempts.append(Attempt(Step.SQL, self._model.sql_model, output))
            return outcome
        if isinstance(app_asks, AppRefuses):  # a reply claiming it did something, twice: the app refuses itself
            attempts.append(Attempt(Step.SQL, APP_WRITER, "UNSUPPORTED"))
            return answers.ModelReply(ReplyForm.UNSUPPORTED, "")
        if app_asks is not None:  # the repair failed check 1 or 3, or the reply checks: the app writes it
            text = app_asks.question
            form = ReplyForm.REPLY if isinstance(app_asks, AppReplies) else ReplyForm.CLARIFY
            attempts.append(Attempt(Step.SQL, APP_WRITER, f"{form.value.upper()}: {text}"))
            return answers.ModelReply(form, text)
        if asked_again is not None:
            return asked_again
        return None

    def _size_hint(self, user_id: int, sql: str, result: QueryResult) -> str | None:
        """For a price comparison that misses a named shop: how to compare by a size every shop has, or None."""
        query = self._rules.sizes_query(sql)
        if query is None:
            return None
        try:
            sizes = self.run_query(user_id, query)
        except (UnsafeQuery, QueryFailed) as exc:
            logger.warning("The sizes of a comparison could not be found: %s", exc)
            return None
        return self._rules.size_hint(sql, result, sizes)

    def _sources(self, user_id: int, sql: str) -> tuple[int, ...] | None:
        """The receipts the result is based on (at most the runner's row limit), or None if that cannot be told."""
        query = self._rules.sources_query(sql)
        if query is None:
            return None
        try:
            result = self.run_query(user_id, query)
        except (UnsafeQuery, QueryFailed) as exc:
            logger.warning("The source receipts of an answer could not be found: %s", exc)
            return None
        return tuple(int(row[0]) for row in result.rows if row[0] is not None)

    def write_answer(
        self, question: str, result: QueryResult, receipt_ids: tuple[int, ...] | None = None,
        gender: Gender = Gender.NOT_GIVEN, earlier_questions: Sequence[str] = (),
    ) -> tuple[str | None, tuple[Attempt, ...]]:
        """The answer step on its own, as `ask` runs it (with the same number check and one repair), for the
        research evaluation; `gender` is the speaker's (from sign-up in `ask`). Nothing is saved.
        Returns the answer (None if both attempts failed) and the attempts."""
        attempts: list[Attempt] = []
        return self._write_answer(question, result, receipt_ids, attempts, gender, earlier_questions), tuple(attempts)

    def _write_answer(
        self, question: str, result: QueryResult, receipt_ids: tuple[int, ...] | None, attempts: list[Attempt],
        gender: Gender = Gender.NOT_GIVEN, earlier_questions: Sequence[str] = (), must_name: str | None = None,
        simpler: tuple[str, str] | None = None, nothing_else: bool = False,
    ) -> str | None:
        """The model's answer, once every number in it is found in the result and the answer checks pass (C1). None if
        both attempts failed, apart from a list still missing items (the app then writes the list itself) and an
        answer that only leaves out `must_name` (the last one is shown: a missing name never costs the answer)."""
        today = self._today()
        totals = answers.column_totals(result.columns, result.rows)
        period = self._rules.period(result.sql, today)  # what the query looked at (her call, 2026-12-05)
        prompt = build_answer_prompt(
            question,
            result.columns,
            result.rows,
            {name: total for name, total in totals.items() if answers.is_usd_total(name)},  # the combined USD total
            None if receipt_ids is None else len(receipt_ids),
            result.truncated,
            today,
            gender=gender,  # sign-up's answer in `ask`, as in the SQL step
            earlier_questions=earlier_questions,  # the chat's earlier questions (her decision, 2026-11-23)
            simpler=simpler,
            nothing_else=nothing_else,
            period=period,
        )
        allowed = [
            *answers.result_numbers(result.rows),
            *totals.values(),
            *answers.date_numbers(today),
            Decimal(len(result.rows)),
            *([Decimal(len(receipt_ids))] if receipt_ids is not None else []),
            *answers.numbers_in(question),
            *answers.numbers_in(result.sql),
            *answers.numbers_in(period or ""),  # its days may be written as the Period line gives them
        ]
        current = prompt
        problem: UnusableReply | None = None
        for _ in range(ATTEMPTS_PER_STEP):
            output = None
            try:
                output = self._model.write_answer(current)
                text = (output or "").strip()
                if not text:
                    raise UnusableReply("The answer is empty")
                answers.check_numbers(text, allowed, "the result")
                self._rules.check_answer(text, question, result, today, must_name)  # the name, the day, a list
            except ModelFailed as exc:
                attempts.append(Attempt(Step.ANSWER, self._model.answer_model, None, str(exc)))
                return None
            except UnusableReply as exc:
                attempts.append(Attempt(Step.ANSWER, self._model.answer_model, output, str(exc)))
                current = answer_repair_prompt(prompt, output, str(exc))
                problem = exc
                continue
            attempts.append(Attempt(Step.ANSWER, self._model.answer_model, output))
            return self._rules.fix_answer(text, result, today)
        if problem is not None and str(problem).startswith(answer_checks.UNNAMED) and output:
            return self._rules.fix_answer(output.strip(), result, today)  # its numbers passed: only the name is missing
        if isinstance(problem, ListIncomplete):  # the repair still left items out: the app writes the list
            text = answer_checks.app_list(question, result.columns, result.rows)
            attempts.append(Attempt(Step.ANSWER, APP_WRITER, text))
            return text
        return None

    # --- running generated SQL ---

    def run_query(self, user_id: int, sql: str) -> QueryResult:
        """Check generated SQL, then run it as the read-only role, limited to this user's rows.
        Two independent layers: the guard refuses anything unsafe, and the database role could
        not do harm even if something got past it."""
        return self._runner.run(user_id, self._guard.check(sql))

    # --- saving a question and its answer (used by the question flow) ---

    def save_question(
        self, user_id: int, conversation_id: int | None, question: str, mode: AssistantMode = DEFAULT_MODE
    ) -> SavedQuestion:
        """Save a question. Without a conversation id, it starts a new conversation named after it, in `mode`."""
        question = clean_question(question)
        with self._uow(user_id) as work:
            if conversation_id is None:
                conversation_id = work.conversations.create(title_from(question), mode)
            elif not work.conversations.exists(conversation_id):
                raise ConversationNotFound
            message = work.messages.add(conversation_id, MessageRole.USER, question)
        return SavedQuestion(conversation_id=conversation_id, message_id=message.id)

    def save_answer(self, user_id: int, conversation_id: int, content: str, details: AnswerDetails) -> MessageView:
        """Save an assistant answer with its details (kept whether or not it is ever rated)."""
        with self._uow(user_id) as work:
            if not work.conversations.exists(conversation_id):
                raise ConversationNotFound
            message = work.messages.add(conversation_id, MessageRole.ASSISTANT, content, details)
            return self._view(work, message)

    # --- the conversation screens ---

    def list_conversations(self, user_id: int) -> list[Conversation]:
        """Newest activity first."""
        with self._uow(user_id) as work:
            return work.conversations.list_all()

    def open_conversation(self, user_id: int, conversation_id: int) -> ConversationView:
        """Every message exactly as it was saved. Answers are not recalculated; receipts deleted since
        are reported as unavailable."""
        with self._uow(user_id) as work:
            conversation = work.conversations.get(conversation_id)
            if conversation is None:
                raise ConversationNotFound
            messages = work.messages.list_for(conversation_id)
            cited = {receipt_id for m in messages if m.details for receipt_id in m.details.receipt_ids}
            still_there = work.receipts.existing_ids(sorted(cited))
            views = [self._view(work, message, still_there) for message in messages]
            # Only the last answer can still be waiting for a yes: a later question was its answer (D077).
            last_is_answer = bool(messages) and messages[-1].role is MessageRole.ASSISTANT
            latest = work.turns.previous_execution(conversation_id, LATEST_TURN) if last_is_answer else None
        return ConversationView(conversation=conversation, messages=views, awaiting_confirmation=awaiting_confirmation(latest))

    def delete_conversation(self, user_id: int, conversation_id: int) -> None:
        """Its messages and ratings are deleted with it. Receipts are not touched."""
        with self._uow(user_id) as work:
            if not work.conversations.delete(conversation_id):
                raise ConversationNotFound

    def rate(self, user_id: int, message_id: int, rating: Rating | None) -> None:
        """Rate an assistant answer up or down, change the rating, or remove it (None)."""
        with self._uow(user_id) as work:
            role = work.messages.role_of(message_id)
            if role is None:
                raise MessageNotFound
            if role is not MessageRole.ASSISTANT:
                raise CannotRateQuestion
            if rating is None:
                work.feedback.clear(message_id)
            else:
                work.feedback.set(message_id, rating)

    def _view(self, work: UnitOfWork, message: Message, still_there: set[int] | None = None) -> MessageView:
        details = message.details
        receipt_ids = details.receipt_ids if details else ()
        if still_there is None:
            still_there = work.receipts.existing_ids(list(receipt_ids))
        understood = None
        if details is not None and details.kind is AnswerKind.ANSWER and details.sql:
            try:
                understood = self._rules.describe(details.sql)
            except QueryRejected:  # saved SQL that no longer parses: no line rather than an error
                understood = None
        return MessageView(
            id=message.id,
            role=message.role,
            content=message.content,
            created_at=message.created_at,
            details=message.details,
            source_receipts=[SourceReceipt(receipt_id, receipt_id in still_there) for receipt_id in receipt_ids],
            rating=message.rating,
            understood=understood,
        )


def _noticing_record(answer: WorkflowAnswer, record: dict) -> dict:
    return {**(answer.execution or {}), "memory_noticing": record}


def _plus(usage: TurnUsage | None, noticing: TurnUsage) -> TurnUsage | None:
    """The question's usage with the noticer's call added: one more call and its dollars. Its tokens stay in the
    execution record (another model's tokens), and a noticer call of unknown cost adds nothing to the dollars."""
    if usage is None:
        return None
    dollars = usage.dollars
    if dollars is not None and noticing.dollars is not None:
        dollars += noticing.dollars
    return replace(usage, model_calls=usage.model_calls + 1, dollars=dollars)


def _capped_answer() -> WorkflowAnswer:
    """The app reached this month's Standard cap."""
    return _not_available("monthly_cap")


def _not_available(outcome: str) -> WorkflowAnswer:
    """Standard is not available ("monthly_cap", "not_configured"): no model is called, so the question is recorded
    as costing nothing, never as unknown (which would count at the reserve against the monthly cap)."""
    execution = {"workflow": "standard", "outcome": outcome, "calls": [], "tools": []}
    usage = TurnUsage(0, 0, 0, 0, 0, Decimal(0), "no-model-call")
    return WorkflowAnswer(answers.NOT_AVAILABLE, AnswerDetails(AnswerKind.ERROR), execution, usage)
