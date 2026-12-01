from collections.abc import Callable
from dataclasses import dataclass

from app.application.assistant.assistant_service import AssistantService
from app.application.assistant.memory_service import MemoryService
from app.application.auth.auth_service import AuthService
from app.application.budgets.budget_service import BudgetService
from app.application.categories.category_service import CategoryService
from app.application.notifications.notification_service import NotificationService
from app.application.receipts.receipt_service import ReceiptService
from app.application.spending.spending_service import SpendingService
from app.application.subscriptions.subscription_service import SubscriptionService


@dataclass(frozen=True)
class Container:
    """The services the routers call, one per feature. Built in `app.main`; tests build their own."""

    auth: AuthService
    receipts: ReceiptService
    categories: CategoryService
    spending: SpendingService
    budgets: BudgetService
    notifications: NotificationService
    assistant: AssistantService
    memories: MemoryService | None = None  # the Standard assistant's memories (tests may leave it out)
    subscriptions: SubscriptionService | None = None  # subscriptions entered by hand, D065 (tests may leave it out)
    # Called when the app shuts down, e.g. to close the Standard model's HTTP client.
    closers: tuple[Callable[[], None], ...] = ()
