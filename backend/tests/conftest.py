"""Shared pytest configuration for backend tests."""

import os

import pytest

# Settings is a module-level singleton. All env vars it requires must be present
# before any test module is imported, even when tests mock the actual connections.
# Integration tests use the database in KONTEXA_TEST_DATABASE_URL and are skipped without it.
if os.environ.get("KONTEXA_TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["KONTEXA_TEST_DATABASE_URL"]
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test_db")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")

# Never load the developer's backend/.env during tests: it may hold production values
# (APP_ENV=production, real provider keys) that break collection or trigger network calls.
os.environ["KONTEXA_ENV_FILE"] = ""

os.environ["APP_ENV"] = "test"

# Isolate test collection from any DEBUG value set in the developer's shell.
os.environ["DEBUG"] = "false"


@pytest.fixture
def redis_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    """Force code that uses the shared Redis client onto its no-Redis fallback."""
    from unittest.mock import AsyncMock, MagicMock

    down = MagicMock()
    down.incr = AsyncMock(side_effect=ConnectionError("redis down"))
    down.expire = AsyncMock(side_effect=ConnectionError("redis down"))
    monkeypatch.setattr("kontexa.database.redis.redis_client", down)
