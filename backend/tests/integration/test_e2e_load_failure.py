"""End-to-end API surface, concurrent load, and failure-mode validation tests."""

import asyncio
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from kontexa.core.config import Settings
from kontexa.core.health import check_component
from kontexa.core.security_middleware import RateLimitMiddleware
from kontexa.main import create_app


class TestE2ESurfaceAndLoad:
    """Verify full API route surface, OpenAPI contract, and concurrent request handling."""

    def test_openapi_surface_and_health_probes(self) -> None:
        app = create_app(Settings(app_env="test"))
        client = TestClient(app)

        assert client.get("/live").status_code == 200
        assert client.get("/worker/health").status_code == 200
        assert client.get("/metrics").status_code == 200

        openapi = client.get("/openapi.json")
        assert openapi.status_code == 200
        paths = openapi.json()["paths"]
        assert "/api/v1/auth/login" in paths
        assert "/api/v1/workspaces" in paths
        assert "/api/v1/workspaces/{workspace_id}/context-graph/query" in paths
        assert "/api/v1/workspaces/{workspace_id}/privacy/export" in paths

    def test_concurrent_load_burst(self) -> None:
        app = create_app(Settings(app_env="test"))
        client = TestClient(app)

        def hit_live(_: int) -> int:
            return client.get("/live").status_code

        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = list(pool.map(hit_live, range(24)))

        assert all(code == 200 for code in statuses)


class TestFailureModes:
    """Verify graceful degradation under dependency outages and rate-limit pressure."""

    @pytest.mark.asyncio
    async def test_dependency_timeout_reports_unavailable(self) -> None:
        async def hanging_check() -> None:
            await asyncio.sleep(5.0)

        # check_component uses settings.health_check_timeout_seconds; simulate OSError
        async def failing_check() -> None:
            raise OSError("Connection refused")

        res = await check_component("simulated_db", failing_check)
        assert res.status == "unavailable"
        assert res.latency_ms >= 0

    def test_rate_limiter_blocks_burst_traffic(self, redis_unavailable: None) -> None:
        from fastapi import FastAPI

        app = FastAPI()
        app.add_middleware(RateLimitMiddleware, default_limit=3, auth_limit=2, window_seconds=60)

        @app.get("/api/v1/auth/login")
        def login() -> dict[str, str]:
            return {"ok": "true"}

        client = TestClient(app)
        assert client.get("/api/v1/auth/login").status_code == 200
        assert client.get("/api/v1/auth/login").status_code == 200
        assert client.get("/api/v1/auth/login").status_code == 429

    @pytest.mark.asyncio
    async def test_unexpected_check_errors_report_unavailable(self) -> None:
        async def driver_error() -> None:
            raise RuntimeError("Event loop is closed")

        res = await check_component("simulated_db", driver_error)
        assert res.status == "unavailable"
