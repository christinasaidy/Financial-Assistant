import logging
import time
from collections.abc import Callable, Sequence
from datetime import date
from decimal import Decimal

from app.application.assistant.dtos import (
    AskResult,
    ConversationView,
    MessageView,
    QueryResult,
    QuestionOutcome,
    SavedQuestion,
    SourceReceipt,
)
from app.application.assistant.interfaces import (
    AssistantModel,
    QueryRules,
    ReadOnlyQueryRunner,
    UserGenders,
    SqlGuard,
)
from app.application.shared.unit_of_work import UnitOfWork, UnitOfWorkFactory
from app.domain.assistant import answer as answers
from app.domain.assistant import answer_checks, app_messages, follow_ups
from app.domain.assistant.answer import ReplyForm
from app.domain.assistant.answer_checks import ListIncomplete
from app.domain.assistant.app_messages import for_question
from app.domain.assistant.checks import AppAsks, AppRefuses, AppReplies, OnePharmacy, is_arabizi
from app.domain.assistant.conversation import (
    AnswerDetails,
    AnswerKind,
    Attempt,
    Conversation,
    Message,
    MessageRole,
    Rating,
    Step,
    clean_question,
    title_from,
)
from app.domain.assistant.errors import (
    CannotRateQuestion,
    ConversationNotFound,
    MessageNotFound,
    ModelFailed,
    ModelUnavailable,
    QueryFailed,
    QueryRejected,
    UnsafeQuery,
    UnusableReply,
)
from app.domain.assistant.prompt import (
    VIEW_CATEGORIES,
    Exchange,
    Gender,
    UserNames,
    answer_repair_prompt,
    build_answer_prompt,
    build_prompt,
    recent_exchanges,
    repair_prompt,
)
from app.domain.receipts.normalization import MAX_NAME_WORDS, names_for_prompt
from app.domain.receipts.status import ReceiptStatus

logger = logging.getLogger(__name__)

ITEM_NAMES_LIMIT = 200  # the same list receipt reading offers the vision model
VENDOR_NAMES_LIMIT = 100
ATTEMPTS_PER_STEP = 2  # the first try and one repair
APP_WRITER = "app"  # an attempt written by the app itself (its question back after check 1), not by a model
DEFAULT_HISTORY_EXCHANGES = 6
DEFAULT_HISTORY_CHARACTERS = 6000
# A question back may name a small count the user did not type ("azdak awal 3 oshhor mn el sene?", "ekher 10
# iyem?"): months, weeks or days, never an amount. Her call, 2026-11-24: 27 approved questions back were refused.
CLARIFY_COUNTS = tuple(Decimal(n) for n in range(1, 32))


class AssistantService:
    """Answers spending questions and keeps the conversations they belong to.

    The question flow (`ask`, phase 3) is built on `save_question`, `run_query` and `save_answer`; the rest is
    what the conversation screens need.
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
        genders: UserGenders | None = None,
    ) -> None:
        self._uow = uow
        self._genders = genders  # sign-up's answer (2026-11-27); None: not given, as the research evaluation runs
        self._guard = guard
        self._runner = runner
        self._rules = rules
        self._model = model
        self._today = today
        self._history_exchanges = history_exchanges
        self._history_characters = history_characters

    # --- answering a question (decisions approved by the user on 2026-11-03) ---

    def ask(self, user_id: int, conversation_id: int | None, question: str) -> AskResult:
        """Answer a question and save both, in a new conversation if no id is given.

        The question is saved first, on its own, so it is kept even if answering fails. Then: the model writes SQL
        (or asks, refuses or replies), the guard and the answering rules check it, it runs as the read-only role,
        the model writes the answer from the result and every number in it is checked against that result. Each
        model step gets one second attempt, told what was wrong with the first."""
        saved = self.save_question(user_id, conversation_id, question)
        question = clean_question(question)
        with self._uow(user_id) as work:
            history = recent_exchanges(
                work.messages.list_for(saved.conversation_id), self._history_exchanges, self._history_characters
            )
            waiting = work.receipts.count_with_status(ReceiptStatus.NEEDS_REVIEW)
        gender = self._genders.gender_of(user_id) if self._genders is not None else Gender.NOT_GIVEN
        content, details = self._answer(user_id, question, history, waiting, gender)
        return AskResult(saved.conversation_id, self.save_answer(user_id, saved.conversation_id, content, details))

    def run_question(self, user_id: int, question: str, history: Sequence[Exchange] = (),
                     gender: Gender = Gender.NOT_GIVEN) -> QuestionOutcome:  # fmt: skip
        """The SQL step on its own: the model turns the question into SQL (or asks, refuses or replies), the guard
        and the answering rules check it, and it runs as the read-only role, with one repair. Nothing is saved.

        `ask` answers with it, and the research evaluation scores it, so both always run exactly the same step.
        Raises ModelUnavailable if no model is configured."""
        question = clean_question(question)
        names = self.prompt_names(user_id)
        attempts: list[Attempt] = []
        outcome = self._write_sql(user_id, question, names, list(history), attempts, self.item_categories(user_id),
                                  gender)  # fmt: skip
        return QuestionOutcome(
            result=outcome if isinstance(outcome, QueryResult) else None,
            reply=outcome if isinstance(outcome, answers.ModelReply) else None,
            attempts=tuple(attempts),
        )

    def prompt_names(self, user_id: int) -> UserNames:
        """The user's item, vendor and category names exactly as the SQL step's prompt lists them. The research
        dataset builds its training prompts with these, so training matches what the app sends."""
        with self._uow(user_id) as work:
            return UserNames(
                items=names_for_prompt(work.receipts.known_item_names(ITEM_NAMES_LIMIT, MAX_NAME_WORDS),
                                       ITEM_NAMES_LIMIT),
                vendors=work.vendors.recent_names(VENDOR_NAMES_LIMIT),
                categories=[category.name for category in work.categories.list_all()] + list(VIEW_CATEGORIES),
            )  # fmt: skip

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
                return finished(AnswerKind.UNSUPPORTED, app_messages.unsupported(question))
            kind = AnswerKind.CLARIFY if outcome.reply.form is ReplyForm.CLARIFY else AnswerKind.REPLY
            return finished(kind, outcome.reply.text)
        if outcome.result is None:
            return finished(AnswerKind.ERROR, for_question(question).failure)

        result = outcome.result
        if answers.is_empty_result(result.rows):  # nothing matched: no need to ask the model to say so
            return finished(AnswerKind.ANSWER, for_question(question).no_matches, sql=result.sql,
                            row_count=len(result.rows))
        receipt_ids = self._sources(user_id, result.sql)
        text = self._write_answer(question, result, receipt_ids, attempts, gender,
                                  earlier_questions=tuple(e.question for e in history))  # fmt: skip
        found: dict[str, object] = {"sql": result.sql, "receipt_ids": receipt_ids or (), "row_count": len(result.rows)}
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
        found: dict[str, object] = {"sql": sql, "row_count": len(rest)}
        rest_result = QueryResult(sql, result.columns, rest, result.truncated and bool(rest))
        text = self._write_answer(question, rest_result, None, attempts, gender,
                                  earlier_questions=tuple(e.question for e in history), name_known=True,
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
                                  earlier_questions=tuple(e.question for e in history[:-1]), name_known=True,
                                  simpler=(earlier.shown, question))  # fmt: skip
        found: dict[str, object] = {"sql": result.sql, "receipt_ids": receipt_ids or (), "row_count": len(result.rows)}
        if text is None:
            text = for_question(question).table_intro
            found |= {"columns": tuple(result.columns), "rows": answers.as_text(result.rows)}
        return text, found

    def _write_sql(
        self, user_id: int, question: str, names: UserNames, history: list[Exchange], attempts: list[Attempt],
        item_categories: dict[str, str] | None = None, gender: Gender = Gender.NOT_GIVEN,
    ) -> QueryResult | answers.ModelReply | None:
        """The query's result, or the model's clarifying question, refusal or reply. None if both attempts failed
        or the model could not be reached (it already waited and retried once by then)."""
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
                    self._rules.check_meaning(written, question, history, names, today, item_categories)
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
                    answers.check_numbers(reply.text, allowed, "the question")
                    if reply.form is ReplyForm.CLARIFY:
                        self._rules.check_question_back(reply.text, question, history, names)
                    if reply.form in (ReplyForm.CLARIFY, ReplyForm.REPLY):  # gender and repeats (C1)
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
        gender: Gender = Gender.NOT_GIVEN, earlier_questions: Sequence[str] = (), name_known: bool = False,
        simpler: tuple[str, str] | None = None, nothing_else: bool = False,
    ) -> str | None:
        """The model's answer, once every number in it is found in the result and the answer checks pass (C1). None if
        both attempts failed, apart from a list still missing items: the app then writes the list itself."""
        today = self._today()
        totals = answers.column_totals(result.columns, result.rows)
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
        )
        allowed = [
            *answers.result_numbers(result.rows),
            *totals.values(),
            *answers.date_numbers(today),
            Decimal(len(result.rows)),
            *([Decimal(len(receipt_ids))] if receipt_ids is not None else []),
            *answers.numbers_in(question),
            *answers.numbers_in(result.sql),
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
                self._rules.check_answer(text, question, result, today, name_known)  # the name, the day, a list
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

    def save_question(self, user_id: int, conversation_id: int | None, question: str) -> SavedQuestion:
        """Save a question. Without a conversation id, it starts a new conversation named after it."""
        question = clean_question(question)
        with self._uow(user_id) as work:
            if conversation_id is None:
                conversation_id = work.conversations.create(title_from(question))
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
        return ConversationView(conversation=conversation, messages=views)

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
