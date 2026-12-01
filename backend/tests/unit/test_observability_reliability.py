"""Unit tests for Sprint 24 observability, metrics, worker health, and job reliability."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kontexa.api.health import router as health_router
from kontexa.core.metrics import MetricsRegistry
from kontexa.database.models.sync_jobs import SyncJob
from kontexa.worker.reliability import (
    JobConcurrencyLimiter,
    compute_backoff_seconds,
    handle_job_failure,
    recover_stuck_jobs,
)


class TestMetricsRegistry:
    """Verify Prometheus-compatible metrics recording and exposition."""

    def test_counter_and_summary_rendering(self) -> None:
        reg = MetricsRegistry()
        reg.inc("http_requests_total", {"method": "GET", "status": "200"})
        reg.inc("http_requests_total", {"method": "GET", "status": "200"}, value=2)
        reg.observe("http_request_duration_ms", 12.5)
        reg.observe("http_request_duration_ms", 7.5)

        output = reg.render_prometheus()
        assert "# TYPE http_requests_total counter" in output
        assert 'http_requests_total{method="GET",status="200"} 3' in output
        assert "http_request_duration_ms_sum 20.00" in output
        assert "http_request_duration_ms_count 2" in output

    def test_metrics_and_worker_health_endpoints(self) -> None:
        app = FastAPI()
        app.include_router(health_router)
        client = TestClient(app)

        metrics_resp = client.get("/metrics")
        assert metrics_resp.status_code == 200
        assert "text/plain" in metrics_resp.headers["content-type"]

        worker_resp = client.get("/worker/health")
        assert worker_resp.status_code == 200
        body = worker_resp.json()
        assert body["service"] == "kontexa-worker"
        assert "dependencies" in body


class TestJobReliability:
    """Verify exponential backoff, dead-lettering, stuck-job recovery, and concurrency limits."""

    def test_compute_backoff_bounds(self) -> None:
        d1 = compute_backoff_seconds(1, base_seconds=2.0, max_seconds=10.0, jitter=False)
        d2 = compute_backoff_seconds(2, base_seconds=2.0, max_seconds=10.0, jitter=False)
        d5 = compute_backoff_seconds(5, base_seconds=2.0, max_seconds=10.0, jitter=False)
        assert d1 == 2.0
        assert d2 == 4.0
        assert d5 == 10.0

    @pytest.mark.asyncio
    async def test_handle_job_failure_retries_then_dead_letters(self) -> None:
        db = MagicMock()
        db.flush = AsyncMock()
        job = SyncJob(
            id=uuid.uuid4(),
            workspace_id=uuid.uuid4(),
            job_type="repo_sync",
            status="running",
        )

        status1 = await handle_job_failure(db, job, "transient timeout", max_attempts=2)
        assert status1 == "pending"
        assert (job.metadata_ or {}).get("retries") == 1

        status2 = await handle_job_failure(db, job, "persistent failure", max_attempts=2)
        assert status2 == "dead_letter"
        assert (job.metadata_ or {}).get("retries") == 2
        assert job.error_message == "persistent failure"

    @pytest.mark.asyncio
    async def test_recover_stuck_jobs_reclaims_expired_leases(self) -> None:
        stale_job = SyncJob(
            id=uuid.uuid4(),
            workspace_id=uuid.uuid4(),
            job_type="repo_sync",
            status="running",
            updated_at=datetime.now(UTC) - timedelta(minutes=30),
        )
        mock_res = MagicMock()
        mock_res.scalars.return_value.all.return_value = [stale_job]
        db = MagicMock()
        db.execute = AsyncMock(return_value=mock_res)
        db.flush = AsyncMock()

        recovered = await recover_stuck_jobs(db, lease_timeout_seconds=600)
        assert recovered == 1
        assert stale_job.status == "pending"
        assert stale_job.error_message == "Recovered from expired worker lease"

    @pytest.mark.asyncio
    async def test_concurrency_limiter_bounds_parallelism(self) -> None:
        limiter = JobConcurrencyLimiter(max_concurrent=2)
        active = 0
        peak = 0

        async def work() -> None:
            nonlocal active, peak
            async with limiter:
                active += 1
                peak = max(peak, active)
                await asyncio.sleep(0.02)
                active -= 1

        await asyncio.gather(*(work() for _ in range(5)))
        assert peak <= 2
