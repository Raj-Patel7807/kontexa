"""Unit tests for the Kontexa background worker service."""

from unittest.mock import AsyncMock, patch

import pytest

from kontexa.worker.main import WorkerService


@pytest.mark.asyncio
async def test_worker_initialization() -> None:
    """Verify worker initializes in an idle, non-running state."""
    worker = WorkerService()
    assert worker.is_running is False
    assert not worker._shutdown_event.is_set()


@pytest.mark.asyncio
async def test_worker_start_and_stop_lifecycle() -> None:
    """Verify worker verifies dependencies on startup and closes connections on stop."""
    worker = WorkerService()

    with (
        patch("kontexa.worker.main.check_database_connection", new_callable=AsyncMock) as mock_db,
        patch("kontexa.worker.main.check_redis_connection", new_callable=AsyncMock) as mock_redis,
        patch("kontexa.worker.main.close_database_engine", new_callable=AsyncMock) as (
            mock_close_db
        ),
        patch("kontexa.worker.main.close_redis_connection", new_callable=AsyncMock) as (
            mock_close_redis
        ),
    ):
        await worker.start()
        assert worker.is_running is True
        mock_db.assert_awaited_once()
        mock_redis.assert_awaited_once()

        await worker.stop()
        assert worker.is_running is False
        assert worker._shutdown_event.is_set()
        mock_close_redis.assert_awaited_once()
        mock_close_db.assert_awaited_once()


@pytest.mark.asyncio
async def test_worker_run_with_max_iterations() -> None:
    """Verify worker polling loop runs for specified iterations and stops cleanly."""
    worker = WorkerService()

    with (
        patch("kontexa.worker.main.check_database_connection", new_callable=AsyncMock),
        patch("kontexa.worker.main.check_redis_connection", new_callable=AsyncMock),
        patch("kontexa.worker.main.close_database_engine", new_callable=AsyncMock),
        patch("kontexa.worker.main.close_redis_connection", new_callable=AsyncMock),
    ):
        await worker.run(max_iterations=1)
        assert worker.is_running is False


@pytest.mark.asyncio
async def test_worker_graceful_handling_of_dependency_failure_on_start() -> None:
    """Verify worker startup warns on dependency failure without crashing."""
    worker = WorkerService()

    with (
        patch(
            "kontexa.worker.main.check_database_connection",
            new_callable=AsyncMock,
            side_effect=Exception("Database unreachable"),
        ),
        patch(
            "kontexa.worker.main.check_redis_connection",
            new_callable=AsyncMock,
            side_effect=Exception("Redis connection refused"),
        ),
        patch("kontexa.worker.main.close_database_engine", new_callable=AsyncMock),
        patch("kontexa.worker.main.close_redis_connection", new_callable=AsyncMock),
    ):
        await worker.start()
        assert worker.is_running is True
        await worker.stop()


class _FakeSession:
    """Minimal async session for exercising process_next_job failure handling."""

    def __init__(self, job: object, repository: object) -> None:
        self.job = job
        self.repository = repository
        self.rollbacks = 0
        self.commits = 0
        self.flush = AsyncMock()

    async def __aenter__(self) -> "_FakeSession":
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    async def rollback(self) -> None:
        self.rollbacks += 1

    async def commit(self) -> None:
        self.commits += 1

    async def get(self, model: type, key: object) -> object:
        from kontexa.database.models.sync_jobs import SyncJob

        return self.job if model is SyncJob else self.repository


async def test_failed_job_is_retried_with_backoff_then_dead_lettered() -> None:
    """A failing job is rolled back, rescheduled with run_after, and dead-lettered at 3."""
    import uuid

    from kontexa.database.models.repositories import Repository
    from kontexa.database.models.sync_jobs import SyncJob
    from kontexa.worker.jobs import process_next_job

    repo = Repository(id=uuid.uuid4(), status="indexing")
    job = SyncJob(
        id=uuid.uuid4(),
        workspace_id=uuid.uuid4(),
        job_type="github_repo_sync",
        status="running",
        metadata_={"repository_id": str(repo.id)},
    )
    session = _FakeSession(job, repo)

    with (
        patch("kontexa.worker.jobs.claim_next_job", new=AsyncMock(return_value=job)),
        patch(
            "kontexa.worker.jobs.RepositorySyncService.run_sync_job",
            new=AsyncMock(side_effect=RuntimeError("GitHub 502")),
        ),
    ):
        for attempt in (1, 2):
            assert await process_next_job(lambda: session) is True  # type: ignore[arg-type,return-value]
            assert job.status == "pending"
            assert job.run_after is not None
            assert job.metadata_["retries"] == attempt
            job.status = "running"
        assert await process_next_job(lambda: session) is True  # type: ignore[arg-type,return-value]

    assert job.status == "dead_letter"
    assert "GitHub 502" in (job.error_message or "")
    assert repo.status == "error"
    assert session.rollbacks == 3


async def test_worker_survives_database_outage() -> None:
    """A database error in one iteration is logged, not raised, so the loop keeps polling."""

    def broken_session() -> object:
        raise OSError("connection refused")

    worker = WorkerService(session_factory=broken_session)  # type: ignore[arg-type]
    assert await worker.run_once() is False
