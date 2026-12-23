"""Worker process: claims jobs, keeps their leases alive and shuts down gracefully."""

import asyncio
import logging
import os
import signal
import socket
import sys
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kontexa.ai.exceptions import AIProviderError
from kontexa.ai.gateway import AIGateway
from kontexa.core.config import Settings
from kontexa.core.config import settings as default_settings
from kontexa.core.exceptions import KontexaError
from kontexa.core.logging import configure_logging, redact_secrets
from kontexa.core.metrics import metrics_registry
from kontexa.database.models import Job, WorkerHeartbeat
from kontexa.database.redis import close_redis_connection
from kontexa.database.session import AsyncSessionLocal, close_database_engine
from kontexa.worker import queue
from kontexa.worker.handlers import (
    HANDLERS,
    JobCancelledError,
    JobContext,
    mark_failed,
    mark_retrying,
)

logger = logging.getLogger(__name__)

POLL_SECONDS = 1.0
HEARTBEAT_SECONDS = 15.0


class Worker:
    """Runs up to `worker_concurrency` jobs at a time."""

    def __init__(
        self,
        settings: Settings = default_settings,
        sessions: async_sessionmaker[AsyncSession] = AsyncSessionLocal,
        gateway: AIGateway | None = None,
    ) -> None:
        self.settings = settings
        self.sessions = sessions
        self.gateway = gateway or AIGateway(settings=settings)
        self.worker_id = f"{socket.gethostname()}-{os.getpid()}-{id(self):x}"[:100]
        self.started_at = datetime.now(UTC)
        self._stopping = asyncio.Event()

    def stop(self) -> None:
        """Finish running jobs, then exit."""
        self._stopping.set()

    async def run(self) -> None:
        """Poll until stopped."""
        logger.info("Worker %s started", self.worker_id)
        presence = asyncio.create_task(self._presence())
        try:
            slots = [self._slot() for _ in range(self.settings.worker_concurrency)]
            await asyncio.gather(*slots)
        finally:
            presence.cancel()
            await self._leave()
        logger.info("Worker %s stopped", self.worker_id)

    async def _presence(self) -> None:
        """Announce this worker, so a queue that nobody serves is visible as such."""
        while True:
            try:
                now = datetime.now(UTC)
                async with self.sessions() as db:
                    stmt = insert(WorkerHeartbeat).values(
                        worker_id=self.worker_id,
                        started_at=self.started_at,
                        seen_at=now,
                        concurrency=self.settings.worker_concurrency,
                    )
                    await db.execute(
                        stmt.on_conflict_do_update(
                            index_elements=[WorkerHeartbeat.worker_id],
                            set_={"seen_at": stmt.excluded.seen_at},
                        )
                    )
                    await db.execute(
                        delete(WorkerHeartbeat).where(
                            WorkerHeartbeat.seen_at < now - timedelta(days=1)
                        )
                    )
                    await db.commit()
            except Exception:  # presence is best effort; jobs keep running
                logger.exception("Worker heartbeat failed")
            await asyncio.sleep(HEARTBEAT_SECONDS)

    async def _leave(self) -> None:
        try:
            async with self.sessions() as db:
                await db.execute(
                    delete(WorkerHeartbeat).where(WorkerHeartbeat.worker_id == self.worker_id)
                )
                await db.commit()
        except Exception:  # the row expires by itself
            logger.warning("Could not remove the heartbeat of worker %s", self.worker_id)

    async def _slot(self) -> None:
        while not self._stopping.is_set():
            try:
                if await self.run_once():
                    continue
            except Exception:  # a database outage must not end the process
                logger.exception("Worker iteration failed")
            try:
                await asyncio.wait_for(self._stopping.wait(), POLL_SECONDS)
            except TimeoutError:
                pass

    async def run_once(self) -> bool:
        """Claim and run one job. Returns False when the queue is empty."""
        async with self.sessions() as db:
            job = await queue.claim(db, self.worker_id)
        if job is None:
            return False
        started = time.perf_counter()
        error, retryable, cancelled = await self._execute(job)
        retry = error is not None and retryable and job.attempts < job.max_attempts
        if error is not None and not retry:
            async with self.sessions() as db:
                await mark_failed(db, job, error)
                await db.commit()
        async with self.sessions() as db:
            run_after = await queue.finish(
                db, job, self.worker_id, error=error, retry=retry, cancelled=cancelled
            )
            if error is not None and run_after is not None:
                await mark_retrying(db, job, error, run_after)
                await db.commit()
        if cancelled:
            outcome = "cancelled"
        else:
            outcome = "succeeded" if error is None else "retried" if retry else "failed"
        metrics_registry.inc("jobs_total", {"kind": job.kind, "outcome": outcome})
        logger.info(
            "Job %s (%s) %s in %.1fs", job.id, job.kind, outcome, time.perf_counter() - started
        )
        return True

    async def _execute(self, job: Job) -> tuple[str | None, bool, bool]:
        """Run the handler under a lease and a time limit.

        Returns (error, is_retryable, was_cancelled).
        """
        if job.attempts > job.max_attempts:
            return "The worker stopped unexpectedly while running this job.", False, False
        context = JobContext(
            job=job, sessions=self.sessions, settings=self.settings, gateway=self.gateway
        )
        work = asyncio.create_task(_run(HANDLERS[job.kind], context))
        heartbeat = asyncio.create_task(self._heartbeat(job, work))
        try:
            async with asyncio.timeout(self.settings.worker_job_timeout_seconds):
                await work
            return None, False, False
        except JobCancelledError:
            return None, False, True
        except TimeoutError:
            return "The job took too long and was stopped.", False, False
        except asyncio.CancelledError:
            if asyncio.current_task() and asyncio.current_task().cancelling():  # type: ignore[union-attr]
                raise
            return "Another worker took over this job.", True, False
        except AIProviderError as exc:
            logger.warning("Job %s: %s", job.id, exc.internal_message)
            return exc.safe_message, exc.retryable, False
        except KontexaError as exc:
            return exc.message, exc.status_code in (429, 502, 503), False
        except Exception as exc:
            logger.exception("Job %s failed", job.id)
            message = f"Unexpected error: {type(exc).__name__}: {redact_secrets(str(exc))[:300]}"
            return message, True, False
        finally:
            heartbeat.cancel()

    async def _heartbeat(self, job: Job, work: asyncio.Task[None]) -> None:
        while True:
            await asyncio.sleep(HEARTBEAT_SECONDS)
            try:
                async with self.sessions() as db:
                    if not await queue.renew_lease(db, job.id, self.worker_id):
                        work.cancel()
                        return
            except Exception:  # retried on the next beat, well before the lease expires
                logger.exception("Lease renewal failed for job %s", job.id)


async def _run(handler: Callable[[JobContext], Awaitable[None]], context: JobContext) -> None:
    await handler(context)


async def main() -> None:
    """Run the worker until SIGTERM or Ctrl+C."""
    configure_logging(default_settings.log_level)
    worker = Worker()
    if sys.platform != "win32":
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, worker.stop)
    try:
        await worker.run()
    finally:
        await close_redis_connection()
        await close_database_engine()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Worker interrupted")
