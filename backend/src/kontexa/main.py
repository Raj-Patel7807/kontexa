"""Main FastAPI application entrypoint and app factory for Kontexa Backend API."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from kontexa.ai.gateway import AIGateway
from kontexa.api.activity import router as activity_router
from kontexa.api.analysis import router as analysis_router
from kontexa.api.auth import router as auth_router
from kontexa.api.chat import router as chat_router
from kontexa.api.github import router as github_router
from kontexa.api.github import webhook_router
from kontexa.api.health import router as health_router
from kontexa.api.repositories import router as repositories_router
from kontexa.api.tasks import router as tasks_router
from kontexa.api.workspaces import router as workspaces_router
from kontexa.core.config import Settings
from kontexa.core.config import settings as default_settings
from kontexa.core.exceptions import UnhandledErrorMiddleware, register_exception_handlers
from kontexa.core.logging import RequestIdMiddleware, configure_logging
from kontexa.core.security_middleware import RateLimitMiddleware, SecurityHeadersMiddleware
from kontexa.database.redis import close_redis_connection
from kontexa.database.session import close_database_engine

if TYPE_CHECKING:
    from kontexa.worker.main import Worker

logger = logging.getLogger(__name__)


EMBEDDED_WORKER_SHUTDOWN_SECONDS = 20


def _start_embedded_worker(app: FastAPI) -> tuple["Worker", asyncio.Task[None]]:
    """Process jobs inside the API, for deployments that cannot run a separate worker."""
    from kontexa.worker.main import Worker  # noqa: PLC0415  # only needed in this mode

    worker = Worker(settings=app.state.settings, gateway=app.state.ai_gateway)
    logger.info("Running the background worker inside the API process.")
    return worker, asyncio.create_task(worker.run())


async def _stop_embedded_worker(worker: "Worker", task: asyncio.Task[None]) -> None:
    """Let running jobs finish briefly; an unfinished job is resumed after its lease expires."""
    worker.stop()
    try:
        await asyncio.wait_for(task, EMBEDDED_WORKER_SHUTDOWN_SECONDS)
    except TimeoutError:
        logger.warning("Background jobs were still running at shutdown; they will be resumed.")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Application lifespan manager handling startup validation and graceful resource release."""
    app_settings: Settings = getattr(app.state, "settings", default_settings)

    logger.info(
        "Initializing %s (v%s) in '%s' environment (debug=%s)...",
        app_settings.app_name,
        app_settings.app_version,
        app_settings.app_env,
        app_settings.debug,
    )
    embedded = _start_embedded_worker(app) if app_settings.worker_embedded else None
    yield

    logger.info("Executing graceful shutdown for %s...", app_settings.app_name)
    if embedded is not None:
        await _stop_embedded_worker(*embedded)

    # Clean up Redis connection pool
    try:
        await close_redis_connection()
    except Exception as exc:
        logger.error("Error closing Redis connection during shutdown: %s", exc)

    # Clean up database engine pool
    try:
        await close_database_engine()
    except Exception as exc:
        logger.error("Error closing database engine during shutdown: %s", exc)

    logger.info("Shutdown complete for %s.", app_settings.app_name)


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """FastAPI application factory supporting configurable settings injection."""
    app_settings = settings_override or default_settings

    # Initialize structured logging with configured log level
    configure_logging(app_settings.log_level)

    app = FastAPI(
        title=app_settings.app_name,
        description=(
            "Repository intelligence, grounded chat, code analysis and agent tasks with human "
            "approval."
        ),
        version=app_settings.app_version,
        license_info={
            "name": "Apache 2.0",
            "url": "https://www.apache.org/licenses/LICENSE-2.0.html",
        },
        lifespan=lifespan,
    )

    # Attach settings to application state for runtime inspection
    app.state.settings = app_settings
    app.state.ai_gateway = AIGateway(settings=app_settings)

    # Innermost, so error responses still pass through request ids, headers and CORS
    app.add_middleware(UnhandledErrorMiddleware)
    # Register Request ID and transaction logging middleware
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(SecurityHeadersMiddleware, app_env=app_settings.app_env)
    app.add_middleware(
        RateLimitMiddleware,
        enabled=app_settings.app_env != "test",
    )

    # Register Cross-Origin Resource Sharing (CORS) middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["x-request-id"],
    )

    # Register global domain exception handlers
    register_exception_handlers(app)

    # Register API routers
    app.include_router(health_router)
    for router in (
        auth_router,
        workspaces_router,
        github_router,
        webhook_router,
        repositories_router,
        chat_router,
        analysis_router,
        tasks_router,
        activity_router,
    ):
        app.include_router(router, prefix=app_settings.api_v1_prefix)

    return app


# Default application instance for ASGI servers
app = create_app()

if __name__ == "__main__":
    import sys
    from pathlib import Path

    import uvicorn

    # Ensure src directory is in sys.path when script is executed directly
    src_dir = Path(__file__).resolve().parent.parent
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))

    uvicorn.run(
        "kontexa.main:app",
        host=default_settings.host,
        port=default_settings.port,
        reload=default_settings.debug,
    )
