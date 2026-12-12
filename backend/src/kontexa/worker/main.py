"""Background worker process entrypoint for Kontexa.

The worker executes long-running asynchronous background jobs—such as
repository synchronization, AST symbol parsing, document chunking and
embeddings generation, and sandboxed task execution—outside the HTTP request lifecycle.
"""

import asyncio
import logging
import signal
import sys
from collections.abc import Callable

from kontexa.core.config import settings
from kontexa.database.redis import check_redis_connection, close_redis_connection
from kontexa.database.session import (
    AsyncSessionLocal,
    check_database_connection,
    close_database_engine,
)
from kontexa.worker.jobs import SessionFactory, process_next_job
from kontexa.worker.reliability import recover_stuck_jobs

logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 2.0
RECOVERY_INTERVAL_SECONDS = 60.0
LEASE_TIMEOUT_SECONDS = 600


class WorkerService:
    """Manages background task queue polling, job execution, and graceful shutdown."""

    def __init__(self, session_factory: SessionFactory = AsyncSessionLocal) -> None:
        self.is_running: bool = False
        self._shutdown_event: asyncio.Event = asyncio.Event()
        self._session_factory = session_factory
        self._last_recovery = 0.0

    async def start(self) -> None:
        """Initialize worker state, verify infrastructure connectivity, and begin polling."""
        logger.info(
            "Starting %s background worker in %s environment...",
            settings.app_name,
            settings.app_env,
        )

        # Verify dependency reachability on startup
        try:
            await check_database_connection()
            logger.info("Worker database connection verified.")
        except Exception as exc:
            logger.warning("Worker database connection degraded on startup: %s", exc)

        try:
            await check_redis_connection()
            logger.info("Worker Redis queue connection verified.")
        except Exception as exc:
            logger.warning("Worker Redis queue connection degraded on startup: %s", exc)

        self.is_running = True
        logger.info("Worker service ready for background jobs.")

    async def stop(self) -> None:
        """Trigger graceful shutdown and clean up shared connection pools."""
        if not self.is_running:
            return

        logger.info("Shutting down worker service...")
        self.is_running = False
        self._shutdown_event.set()

        await close_redis_connection()
        await close_database_engine()
        logger.info("Worker service terminated cleanly.")

    async def run(self, max_iterations: int | None = None) -> None:
        """Poll for jobs until stopped or max_iterations is reached."""
        await self.start()
        iteration = 0

        while self.is_running and not self._shutdown_event.is_set():
            iteration += 1
            processed = await self.run_once()

            if max_iterations is not None and iteration >= max_iterations:
                logger.info("Worker reached max iterations (%d). Stopping loop.", max_iterations)
                break
            if processed:
                continue  # more work may be waiting; poll again immediately

            try:
                # Sleep in short slices to respond quickly to shutdown events
                await asyncio.wait_for(self._shutdown_event.wait(), timeout=POLL_INTERVAL_SECONDS)
            except TimeoutError:
                pass
            except asyncio.CancelledError:
                logger.info("Worker polling loop received cancellation.")
                break

        await self.stop()

    async def run_once(self) -> bool:
        """Recover expired leases when due, then process at most one job.

        Database errors are logged and swallowed so a transient outage only delays work.
        """
        loop_time = asyncio.get_running_loop().time()
        try:
            if loop_time - self._last_recovery >= RECOVERY_INTERVAL_SECONDS:
                async with self._session_factory() as db:
                    await recover_stuck_jobs(db, lease_timeout_seconds=LEASE_TIMEOUT_SECONDS)
                    await db.commit()
                self._last_recovery = loop_time
            return await process_next_job(self._session_factory)
        except Exception as exc:
            logger.warning("Worker iteration failed: %s: %s", type(exc).__name__, exc)
            return False


def setup_signal_handlers(shutdown_callback: Callable[[], None]) -> None:
    """Register OS termination signal handlers for graceful shutdown."""
    if sys.platform != "win32":
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, shutdown_callback)


async def main() -> None:
    """Application entrypoint for running the worker process."""
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    worker = WorkerService()

    def handle_shutdown() -> None:
        logger.info("Received termination signal.")
        asyncio.create_task(worker.stop())

    setup_signal_handlers(handle_shutdown)

    try:
        await worker.run()
    except (asyncio.CancelledError, KeyboardInterrupt):
        logger.info("Worker interrupted by user.")
        await worker.stop()


if __name__ == "__main__":
    asyncio.run(main())
