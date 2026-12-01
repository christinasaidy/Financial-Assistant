import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.assistant import memory_routes
from app.api.assistant import routes as assistant_routes
from app.api.auth import routes as auth_routes
from app.api.budgets import routes as budget_routes
from app.api.categories import routes as category_routes
from app.api.container import Container
from app.api.error_handlers import register_error_handlers
from app.api.health import routes as health_routes
from app.api.notifications import routes as notification_routes
from app.api.receipts import routes as receipt_routes
from app.api.spending import routes as spending_routes
from app.api.subscriptions import routes as subscription_routes

logger = logging.getLogger(__name__)


def create_app(container: Container) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        # Microsoft sign-ins left waiting (Microsoft was unreachable, or the backend stopped before deleting them)
        # are retried at start too, not only with the next account deletion. In a thread: starting never waits.
        threading.Thread(target=_retry_sign_in_deletions, args=(container,), name="sign-in-deletions",
                         daemon=True).start()  # fmt: skip
        yield
        for close in container.closers:
            close()

    app = FastAPI(title="Expense Tracker API", lifespan=lifespan)
    app.state.container = container
    app.include_router(health_routes.router)
    app.include_router(auth_routes.router)
    app.include_router(receipt_routes.router)
    app.include_router(category_routes.router)
    app.include_router(spending_routes.router)
    app.include_router(budget_routes.router)
    app.include_router(notification_routes.router)
    app.include_router(subscription_routes.router)
    app.include_router(assistant_routes.router)
    app.include_router(memory_routes.router)
    register_error_handlers(app)
    return app


def _retry_sign_in_deletions(container: Container) -> None:
    try:
        container.auth.delete_waiting_sign_ins()
    except Exception:  # the database not reachable yet, say: the next account deletion tries again
        logger.exception("Could not retry the Microsoft sign-ins waiting to be deleted")
