"""Composition root: the only place that knows every layer and wires them together.

Run with:  uvicorn app.main:app --reload
"""

import logging
from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import FastAPI

from app.api.app import create_app
from app.api.container import Container
from app.application.assistant.assistant_service import AssistantService
from app.application.assistant.interfaces import (
    AssistantModel,
    MemoryNoticer,
    StandardAssistant,
    StandardChatModel,
)
from app.application.assistant.memory_service import MemoryService
from app.application.assistant.standard_skills import BUDGETS, PRICE_COMPARISONS
from app.application.assistant.standard_tools import StandardTools
from app.application.assistant.standard_workflow import StandardLimits, StandardWorkflow
from app.application.auth.auth_service import AuthService
from app.application.auth.interfaces import TokenVerifier
from app.application.budgets.budget_service import BudgetService
from app.application.budgets.budget_status import BudgetStatusCalculator
from app.application.categories.category_service import CategoryService
from app.application.email.email_service import EmailService
from app.application.email.interfaces import EmailSender
from app.application.notifications.budget_alerts import BudgetAlerts
from app.application.notifications.notification_service import NotificationService
from app.application.receipts.interfaces import (
    FileArchive,
    FileStorage,
    ReceiptExtractor,
)
from app.application.receipts.receipt_service import ReceiptService
from app.application.spending.spending_service import SpendingService
from app.application.subscriptions.subscription_service import SubscriptionService
from app.domain.assistant.usage import Pricing, StandardQuota
from app.infrastructure.config import Settings
from app.infrastructure.database.connection import create_db_engine
from app.infrastructure.database.readonly_query_runner import (
    SqlReadOnlyQueryRunner,
    UnavailableQueryRunner,
)
from app.infrastructure.database.unit_of_work import SqlUnitOfWorkFactory
from app.infrastructure.database.user_repository import SqlUserRepository
from app.infrastructure.email.resend_email_sender import ResendEmailSender
from app.infrastructure.extraction.gemini_receipt_extractor import (
    GeminiReceiptExtractor,
)
from app.infrastructure.extraction.unavailable_receipt_extractor import (
    UnavailableReceiptExtractor,
)
from app.infrastructure.language_model.anthropic_chat_model import AnthropicChatModel
from app.infrastructure.language_model.anthropic_memory_noticer import (
    AnthropicMemoryNoticer,
)
from app.infrastructure.language_model.openai_compatible_assistant_model import (
    OpenAiCompatibleAssistantModel,
    not_as_trained,
)
from app.infrastructure.language_model.unavailable_assistant_model import (
    UnavailableAssistantModel,
)
from app.infrastructure.security.entra_token_verifier import EntraTokenVerifier
from app.infrastructure.security.graph_sign_in_accounts import GraphSignInAccounts
from app.infrastructure.skills.arabizi_pack import (
    ArabiziPackUnavailable,
    load_arabizi_pack,
)
from app.infrastructure.sql.query_rules import SqlGlotQueryRules
from app.infrastructure.sql.sql_guard import SqlGlotGuard
from app.infrastructure.storage.azure_blob_archive import AzureBlobArchive
from app.infrastructure.storage.local_file_storage import LocalFileStorage

logger = logging.getLogger(__name__)


def build_container(
    settings: Settings,
    extractor: ReceiptExtractor | None = None,
    storage: FileStorage | None = None,
    archive: FileArchive | None = None,
    today: Callable[[], date] | None = None,
    assistant_model: AssistantModel | None = None,
    standard_assistant: StandardAssistant | None = None,
    standard_model: StandardChatModel | None = None,
    token_verifier: TokenVerifier | None = None,
    email_sender: EmailSender | None = None,
    memory_noticer: MemoryNoticer | None = None,
) -> Container:
    """Wire the real implementations. Tests pass their own extractor, storage, language models, token verifier and today's date:
    `standard_assistant` replaces the whole Standard workflow, `standard_model` only its model (the real workflow
    and tools then run around it); `memory_noticer` replaces Haiku (D082), and is used only with Standard.

    The two assistant modes are wired independently: a missing Beta model or a missing Standard key leaves only
    that mode unavailable, and the rest of the app works either way."""
    if token_verifier is None:
        entra = (
            settings.entra_tenant_id,
            settings.entra_api_client_id,
            settings.entra_app_client_id,
            settings.entra_authority,
        )
        if not all(entra):
            raise RuntimeError(
                "ENTRA_TENANT_ID, ENTRA_API_CLIENT_ID, ENTRA_APP_CLIENT_ID and ENTRA_AUTHORITY must be set "
                "(see backend/.env.example)"
            )
        token_verifier = EntraTokenVerifier(*entra)

    engine = create_db_engine(settings.database_url)
    uow = SqlUnitOfWorkFactory(engine)
    storage = storage or LocalFileStorage(settings.upload_dir)
    own_archive = file_archive_from(settings) if archive is None else None  # closed with the app
    archive = archive if archive is not None else own_archive
    if extractor is None:
        extractor = (
            GeminiReceiptExtractor(settings.gemini_api_key, [settings.gemini_model, settings.gemini_fallback_model])
            if settings.gemini_api_key
            else UnavailableReceiptExtractor()
        )

    if assistant_model is None:
        # A served fine-tune is only ever asked as it was trained: thinking off, replies capped (2026-11-28).
        problem = not_as_trained(settings.assistant_base_url, settings.assistant_thinking, settings.assistant_max_tokens)
        if problem:
            raise RuntimeError(f"{problem} (see backend/.env.example)")
        api_key = settings.assistant_api_key or settings.gemini_api_key
        assistant_model = (
            OpenAiCompatibleAssistantModel(
                settings.assistant_base_url,
                api_key,
                settings.assistant_sql_model,
                settings.assistant_answer_model,
                timeout=settings.assistant_timeout_seconds,
                thinking=settings.assistant_thinking,
                max_tokens=settings.assistant_max_tokens,
            )
            if api_key
            else UnavailableAssistantModel()
        )
    beta_available = not isinstance(assistant_model, UnavailableAssistantModel)
    # The assistant's "today" is Beirut's date (the server's clock may be elsewhere); a test's date wins.
    time_zone = ZoneInfo(settings.assistant_time_zone)
    assistant_today = today or (lambda: datetime.now(time_zone).date())
    today = today or date.today

    budget_status = BudgetStatusCalculator(settings.default_lbp_per_usd, today)
    # Generated SQL runs through its own read-only role (ai_readonly), never the app's connection.
    query_runner = (
        SqlReadOnlyQueryRunner(create_db_engine(settings.readonly_database_url))
        if settings.readonly_database_url
        else UnavailableQueryRunner()
    )
    alerts = BudgetAlerts(budget_status)
    receipts = ReceiptService(uow, storage, extractor, settings.default_lbp_per_usd, alerts, today, archive)
    subscriptions = SubscriptionService(uow, receipts, settings.default_lbp_per_usd, assistant_today)
    spending = SpendingService(uow, settings.default_lbp_per_usd, assistant_today)  # the forecast counts Beirut's days
    budgets = BudgetService(uow, budget_status, alerts)
    guard, rules = SqlGlotGuard(), SqlGlotQueryRules()

    # Standard: only when switched on with a key and a model (no paid call is ever made by accident). Its tools use
    # the same services, guard, rules and read-only role as the rest of the app.
    memories = MemoryService(uow)
    categories = CategoryService(uow)
    closers: list[Callable[[], None]] = []
    if own_archive is not None:
        closers.append(own_archive.close)
    wanted = standard_assistant is None and (standard_model is not None or settings.standard_assistant_configured)
    # Standard never runs without the owner's Arabizi rulings: a missing, edited or unreviewed pack leaves it
    # unavailable (handoff section 13A), and the reason is logged.
    pack = None
    if wanted:
        try:
            pack = load_arabizi_pack()
        except ArabiziPackUnavailable as exc:
            logger.error("The Standard assistant is unavailable: %s", exc)
    if wanted and pack is not None and standard_model is None:
        chat = AnthropicChatModel(
            settings.anthropic_api_key,
            settings.standard_assistant_model,
            max_output_tokens=settings.standard_assistant_max_output_tokens,
            effort=settings.standard_assistant_effort,
            timeout=settings.standard_assistant_timeout_seconds,
            max_retries=settings.standard_assistant_max_retries,
            cache_ttl=settings.standard_assistant_cache_ttl,
        )
        closers.append(chat.close)
        standard_model = chat
    # Memories noticed in Standard questions (D082): only when switched on, with Standard and its key.
    if (memory_noticer is None and settings.memory_noticing_enabled and settings.standard_assistant_configured
            and standard_assistant is None and wanted and pack is not None):  # fmt: skip
        haiku = AnthropicMemoryNoticer(
            settings.anthropic_api_key,
            settings.memory_noticing_model,
            max_output_tokens=settings.memory_noticing_max_output_tokens,
            effort=settings.memory_noticing_effort,
            timeout=settings.memory_noticing_timeout_seconds,
        )
        closers.append(haiku.close)
        memory_noticer = haiku
    # Summary emails: only with a Resend key (or a test's sender); without one the assistant says it cannot email.
    if email_sender is None and settings.resend_api_key:
        resend = ResendEmailSender(settings.resend_api_key, settings.email_from)
        closers.append(resend.close)
        email_sender = resend
    emails = None
    if email_sender is not None:
        emails = EmailService(uow, spending, budgets, subscriptions, email_sender, settings.email_daily_limit_per_user,
                              settings.assistant_time_zone)  # fmt: skip
    if wanted and pack is not None:
        tools = StandardTools(uow, guard, rules, query_runner, spending, budgets, receipts, memories=memories,
                              subscriptions=subscriptions, categories=categories, emails=emails)
        limits = StandardLimits(
            max_tool_rounds=settings.standard_assistant_max_tool_rounds,
            max_tool_calls=settings.standard_assistant_max_tool_calls,
            deadline_seconds=settings.standard_assistant_deadline_seconds,
        )
        standard_assistant = StandardWorkflow(standard_model, tools, assistant_today, limits,
                                              skills=(PRICE_COMPARISONS, BUDGETS, pack.skill),
                                              arabizi_words=pack.words, pricing=_pricing(settings))  # fmt: skip

    sign_ins = None
    tenant, client, secret = (settings.entra_tenant_id, settings.entra_deletion_client_id,
                              settings.entra_deletion_client_secret)  # fmt: skip
    if tenant and client and secret:
        sign_ins = GraphSignInAccounts(tenant, client, secret)
        closers.append(sign_ins.close)
    else:
        missing = [name for name, value in (("ENTRA_TENANT_ID", tenant), ("ENTRA_DELETION_CLIENT_ID", client),
                                            ("ENTRA_DELETION_CLIENT_SECRET", secret)) if not value]  # fmt: skip
        logger.warning("%s not set: deleting an account keeps the person's Microsoft sign-in", " and ".join(missing))

    return Container(
        auth=AuthService(
            users=SqlUserRepository(engine), tokens=token_verifier, files=storage, sign_ins=sign_ins, archive=archive
        ),
        receipts=receipts,
        categories=categories,
        spending=spending,
        budgets=budgets,
        notifications=NotificationService(uow),
        # Payment days are the user's days, so "today" is Beirut's, like the assistant's (a test's date wins).
        subscriptions=subscriptions,
        memories=memories,
        assistant=AssistantService(
            uow,
            guard,
            query_runner,
            rules,
            assistant_model,
            assistant_today,
            settings.assistant_history_exchanges,
            settings.assistant_history_characters,
            standard=standard_assistant,
            history_results=settings.assistant_history_results,
            beta_available=beta_available,
            turn_timeout_seconds=settings.assistant_turn_timeout_seconds,
            standard_quota=StandardQuota(
                settings.standard_assistant_daily_questions_per_user or None,
                settings.standard_assistant_monthly_cap_dollars,
                settings.standard_assistant_question_reserve_dollars,
                settings.assistant_time_zone,
            ),
            noticer=memory_noticer if standard_assistant is not None else None,
            memories=memories,
            noticing_pricing=Pricing(settings.memory_noticing_pricing_version,
                                     settings.memory_noticing_price_input_per_mtok,
                                     settings.memory_noticing_price_output_per_mtok, Decimal(0), Decimal(0),
                                     Decimal(0)),
        ),
        closers=tuple(closers),
    )


def file_archive_from(settings: Settings) -> AzureBlobArchive | None:
    """The cloud copy of the receipt files (D083) when FILE_ARCHIVE is "azure", else None (files stay on the laptop).
    Refuses to start when it is asked for without a connection string, rather than silently keeping no copy."""
    if settings.file_archive.strip().lower() in ("", "off"):
        return None
    if settings.file_archive.strip().lower() != "azure":
        raise ValueError(f'FILE_ARCHIVE must be "azure" or "off", not "{settings.file_archive}"')
    if not settings.azure_storage_connection_string:
        raise ValueError('FILE_ARCHIVE is "azure" but AZURE_STORAGE_CONNECTION_STRING is not set')
    return AzureBlobArchive(settings.azure_storage_connection_string, settings.azure_storage_container)


def _pricing(settings: Settings) -> Pricing | None:
    """The configured Standard prices, or None (no estimates) if any is missing."""
    prices = (settings.standard_price_input_per_mtok, settings.standard_price_output_per_mtok,
              settings.standard_price_cache_write_5m_per_mtok, settings.standard_price_cache_write_1h_per_mtok,
              settings.standard_price_cache_read_per_mtok)  # fmt: skip
    if any(price is None for price in prices):
        return None
    return Pricing(settings.standard_pricing_version, *prices)


def build_app(settings: Settings | None = None) -> FastAPI:
    # Show the app's own log messages (e.g. why a receipt could not be read) next to uvicorn's.
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    return create_app(build_container(settings or Settings()))


app = build_app()
