"""Claiming and running persisted SyncJobs from the worker process."""

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.core.metrics import metrics_registry
from kontexa.database.models.repositories import Repository
from kontexa.database.models.sync_jobs import SyncJob
from kontexa.services.sync import REPO_SYNC_JOB, RepositorySyncService
from kontexa.services.workspaces import WorkspaceService
from kontexa.worker.reliability import handle_job_failure

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], AsyncSession]


async def claim_next_job(db: AsyncSession) -> SyncJob | None:
    """Atomically move the oldest due pending job to 'running' and commit the claim.

    FOR UPDATE SKIP LOCKED lets several workers poll the same table without claiming
    the same job twice.
    """
    now = datetime.now(UTC)
    stmt = (
        select(SyncJob)
        .where(
            SyncJob.job_type == REPO_SYNC_JOB,
            SyncJob.status == "pending",
            or_(SyncJob.run_after.is_(None), SyncJob.run_after <= now),
        )
        .order_by(SyncJob.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    job = (await db.execute(stmt)).scalar_one_or_none()
    if job is None:
        return None
    job.status = "running"
    job.started_at = now
    job.updated_at = now
    await db.commit()
    return job


async def process_next_job(session_factory: SessionFactory) -> bool:
    """Claim and run one job. Returns False when there was nothing to do."""
    async with session_factory() as db:
        job = await claim_next_job(db)
        if job is None:
            return False
        job_id = job.id
        logger.info("Running sync job %s", job_id)
        try:
            await RepositorySyncService(db=db, ws_service=WorkspaceService(db=db)).run_sync_job(job)
            await db.commit()
            metrics_registry.inc("jobs_processed_total", {"status": "completed"})
        except Exception as exc:
            await db.rollback()
            await _record_failure(db, job_id, f"{type(exc).__name__}: {exc}")
        return True


async def _record_failure(db: AsyncSession, job_id: uuid.UUID, error: str) -> None:
    """Schedule a retry or dead-letter the job; partial work was already rolled back."""
    job = await db.get(SyncJob, job_id)
    if job is None:
        return
    status = await handle_job_failure(db, job, error)
    if status == "dead_letter":
        job.ended_at = datetime.now(UTC)
        repo_id = (job.metadata_ or {}).get("repository_id")
        repository = await db.get(Repository, uuid.UUID(repo_id)) if repo_id else None
        if repository is not None:
            repository.status = "error"
    await db.commit()
