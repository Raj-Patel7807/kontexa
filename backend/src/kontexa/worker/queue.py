"""Durable job queue on PostgreSQL.

Workers claim rows with FOR UPDATE SKIP LOCKED and hold a lease that a heartbeat renews. If a
worker dies, its lease expires and another worker picks the job up again.
"""

import logging
import random
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, exists, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from kontexa.database.models import Job

logger = logging.getLogger(__name__)

LEASE_SECONDS = 60


async def enqueue(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    kind: str,
    payload: dict[str, Any],
    dedupe_key: str | None = None,
    max_attempts: int = 3,
) -> bool:
    """Add a job in the caller's transaction; False if one with the same key already waits.

    A job with the same key that is already running does not count, because it may have read its
    input before this request was made.
    """
    stmt = (
        insert(Job)
        .values(
            workspace_id=workspace_id,
            kind=kind,
            payload=payload,
            dedupe_key=dedupe_key,
            max_attempts=max_attempts,
        )
        .on_conflict_do_nothing(
            index_elements=[Job.dedupe_key], index_where=text("status = 'queued'")
        )
        .returning(Job.id)
    )
    return (await db.execute(stmt)).scalar_one_or_none() is not None


async def claim(db: AsyncSession, worker_id: str) -> Job | None:
    """Take the oldest due job, or one whose worker stopped renewing its lease."""
    now = datetime.now(UTC)
    other = aliased(Job)
    same_key_running = exists().where(other.dedupe_key == Job.dedupe_key, other.status == "running")
    stmt = (
        select(Job)
        .where(
            or_(
                and_(Job.status == "queued", Job.run_after <= now, ~same_key_running),
                and_(Job.status == "running", Job.lease_expires_at < now),
            )
        )
        .order_by(Job.run_after)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    job = (await db.execute(stmt)).scalar_one_or_none()
    if job is None:
        return None
    job.status = "running"
    job.attempts += 1
    job.locked_by = worker_id
    job.lease_expires_at = now + timedelta(seconds=LEASE_SECONDS)
    await db.commit()
    return job


async def renew_lease(db: AsyncSession, job_id: uuid.UUID, worker_id: str) -> bool:
    """Extend the lease. False means another worker has taken the job over."""
    stmt = (
        update(Job)
        .where(Job.id == job_id, Job.locked_by == worker_id, Job.status == "running")
        .values(lease_expires_at=datetime.now(UTC) + timedelta(seconds=LEASE_SECONDS))
        .returning(Job.id)
    )
    renewed = (await db.execute(stmt)).scalar_one_or_none() is not None
    await db.commit()
    return renewed


async def finish(
    db: AsyncSession,
    job: Job,
    worker_id: str,
    *,
    error: str | None = None,
    retry: bool = False,
    cancelled: bool = False,
) -> datetime | None:
    """Record the outcome: success, cancellation, a delayed retry or a final failure.

    Returns when a retry will run, or None if the job ended.
    """
    now = datetime.now(UTC)
    values: dict[str, Any] = {"locked_by": None, "lease_expires_at": None, "error": error}
    if retry and job.dedupe_key:
        newer = select(Job.id).where(Job.dedupe_key == job.dedupe_key, Job.status == "queued")
        retry = (await db.execute(newer)).first() is None  # the waiting job does the same work
    run_after = None
    if cancelled:
        values |= {"status": "cancelled", "finished_at": now}
    elif error is None:
        values |= {"status": "succeeded", "finished_at": now}
    elif retry:
        delay = min(300.0, 5.0 * 2**job.attempts) * random.uniform(0.5, 1.0)  # noqa: S311
        run_after = now + timedelta(seconds=delay)
        values |= {"status": "queued", "run_after": run_after}
    else:
        values |= {"status": "failed", "finished_at": now}
    await db.execute(
        update(Job).where(Job.id == job.id, Job.locked_by == worker_id).values(**values)
    )
    await db.commit()
    return run_after


async def cancel_queued(db: AsyncSession, dedupe_key: str) -> int:
    """Withdraw waiting jobs with this key in the caller's transaction."""
    stmt = (
        update(Job)
        .where(Job.dedupe_key == dedupe_key, Job.status == "queued")
        .values(status="cancelled", finished_at=datetime.now(UTC))
        .returning(Job.id)
    )
    return len((await db.execute(stmt)).all())


async def has_live_job(db: AsyncSession, dedupe_key: str) -> bool:
    """Whether a worker is running a job with this key and still renewing its lease."""
    stmt = select(Job.id).where(
        Job.dedupe_key == dedupe_key,
        Job.status == "running",
        Job.lease_expires_at > datetime.now(UTC),
    )
    return (await db.execute(stmt)).first() is not None
