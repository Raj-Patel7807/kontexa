"""Worker job claiming against a real, migrated PostgreSQL database.

Skipped unless KONTEXA_TEST_DATABASE_URL points at a disposable database that has been
migrated with `alembic upgrade head`. Never point it at a database holding real data.
"""

import asyncio
import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from kontexa.database.models.sync_jobs import SyncJob
from kontexa.database.models.workspaces import Workspace
from kontexa.worker.jobs import claim_next_job
from kontexa.worker.reliability import recover_stuck_jobs

DB_URL = os.environ.get("KONTEXA_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="KONTEXA_TEST_DATABASE_URL not set")


@pytest.fixture
async def sessions() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(str(DB_URL))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    yield factory
    await engine.dispose()


async def _workspace_with_jobs(
    factory: async_sessionmaker[AsyncSession], jobs: list[dict[str, object]]
) -> uuid.UUID:
    ws_id = uuid.uuid4()
    async with factory() as db:
        db.add(Workspace(id=ws_id, name="Worker Test", slug=f"worker-{ws_id.hex[:12]}"))
        await db.flush()
        for fields in jobs:
            db.add(SyncJob(workspace_id=ws_id, job_type="github_repo_sync", **fields))
        await db.commit()
    return ws_id


async def _cleanup(factory: async_sessionmaker[AsyncSession], ws_id: uuid.UUID) -> None:
    async with factory() as db:
        await db.execute(delete(Workspace).where(Workspace.id == ws_id))
        await db.commit()


async def test_concurrent_workers_never_claim_the_same_job(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as db:  # isolate from leftovers of other runs
        await db.execute(delete(SyncJob).where(SyncJob.status == "pending"))
        await db.commit()
    ws_id = await _workspace_with_jobs(sessions, [{"status": "pending"} for _ in range(3)])
    try:

        async def worker() -> list[uuid.UUID]:
            claimed = []
            async with sessions() as db:
                while (job := await claim_next_job(db)) is not None:
                    claimed.append(job.id)
            return claimed

        results = await asyncio.gather(*(worker() for _ in range(4)))
        all_claimed = [job_id for result in results for job_id in result]
        assert len(all_claimed) == 3
        assert len(set(all_claimed)) == 3
    finally:
        await _cleanup(sessions, ws_id)


async def test_backed_off_jobs_wait_and_expired_leases_are_recovered(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    now = datetime.now(UTC)
    ws_id = await _workspace_with_jobs(
        sessions,
        [
            {"status": "pending", "run_after": now + timedelta(minutes=5)},
            {"status": "running", "updated_at": now - timedelta(hours=1)},
        ],
    )
    try:
        async with sessions() as db:
            claimed = await claim_next_job(db)
            assert claimed is None or claimed.workspace_id != ws_id

            assert await recover_stuck_jobs(db, lease_timeout_seconds=600) >= 1
            await db.commit()

            recovered = await claim_next_job(db)
            assert recovered is not None
            assert recovered.workspace_id == ws_id
    finally:
        await _cleanup(sessions, ws_id)
