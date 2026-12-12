"""Background job reliability primitives: backoff, dead-lettering, and stuck-job recovery."""

import asyncio
import logging
import random
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.core.metrics import metrics_registry
from kontexa.database.models.sync_jobs import SyncJob

logger = logging.getLogger(__name__)


def compute_backoff_seconds(
    attempt: int,
    base_seconds: float = 2.0,
    max_seconds: float = 300.0,
    jitter: bool = True,
) -> float:
    """Compute bounded exponential backoff delay in seconds."""
    exp = min(max_seconds, base_seconds * (2 ** max(0, attempt - 1)))
    if not jitter:
        return exp
    # Full jitter between 50% and 100% of computed delay
    return round(exp * (0.5 + 0.5 * random.random()), 3)


class JobConcurrencyLimiter:
    """Bounds concurrent background job execution using an asyncio semaphore."""

    def __init__(self, max_concurrent: int = 5) -> None:
        self.max_concurrent = max(1, max_concurrent)
        self._semaphore = asyncio.Semaphore(self.max_concurrent)

    async def __aenter__(self) -> "JobConcurrencyLimiter":
        await self._semaphore.acquire()
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        self._semaphore.release()


async def handle_job_failure(
    db: AsyncSession,
    job: SyncJob,
    error_message: str,
    max_attempts: int = 3,
) -> str:
    """Transition a failed SyncJob to retryable or dead_letter state.

    Returns the resulting job status ('pending' for retry or 'dead_letter').
    """
    meta = dict(job.metadata_ or {})
    retries = int(meta.get("retries", 0)) + 1
    meta["retries"] = retries
    job.metadata_ = meta
    # Truncate error message to avoid storing large raw payloads
    job.error_message = error_message[:500]
    job.updated_at = datetime.now(UTC)

    if retries >= max_attempts:
        job.status = "dead_letter"
        metrics_registry.inc("jobs_processed_total", {"status": "dead_letter"})
        logger.error(
            "Job %s moved to dead_letter after %d attempts",
            job.id,
            retries,
        )
    else:
        job.status = "pending"
        delay = compute_backoff_seconds(retries)
        job.run_after = datetime.now(UTC) + timedelta(seconds=delay)
        metrics_registry.inc("jobs_processed_total", {"status": "retry_scheduled"})
        logger.warning(
            "Job %s failed (attempt %d/%d); scheduled retry in %.2fs",
            job.id,
            retries,
            max_attempts,
            delay,
        )

    await db.flush()
    return job.status


async def recover_stuck_jobs(
    db: AsyncSession,
    lease_timeout_seconds: int = 600,
) -> int:
    """Reclaim jobs stuck in 'running' state past their lease timeout."""
    cutoff = datetime.now(UTC) - timedelta(seconds=lease_timeout_seconds)
    stmt = select(SyncJob).where(
        SyncJob.status == "running",
        SyncJob.updated_at < cutoff,
    )
    stuck_jobs = (await db.execute(stmt)).scalars().all()
    recovered = 0
    for job in stuck_jobs:
        job.status = "pending"
        job.run_after = None
        job.error_message = "Recovered from expired worker lease"
        job.updated_at = datetime.now(UTC)
        recovered += 1
        metrics_registry.inc("jobs_processed_total", {"status": "recovered"})

    if recovered > 0:
        await db.flush()
        logger.warning("Recovered %d stuck background jobs.", recovered)
    return recovered
