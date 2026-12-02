"""Unit tests for bounded, tenant-scoped Redis caching and hit/miss metrics."""

from unittest.mock import AsyncMock, patch

import pytest

from kontexa.core.cache import (
    MAX_CACHE_TTL_SECONDS,
    build_cache_key,
    cache_get_json,
    cache_set_json,
)


class TestRedisCache:
    """Verify tenant-scoped key generation, TTL bounds, and graceful fallback."""

    def test_build_cache_key_isolates_workspaces(self) -> None:
        k1 = build_cache_key("rag", "ws-1", "how does auth work?")
        k2 = build_cache_key("rag", "ws-2", "how does auth work?")
        assert k1.startswith("cache:rag:ws-1:")
        assert k2.startswith("cache:rag:ws-2:")
        assert k1 != k2

    @pytest.mark.asyncio
    async def test_cache_set_enforces_max_ttl_and_get_returns_payload(self) -> None:
        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value=b'{"hits": 3}')
        mock_redis.set = AsyncMock()

        with patch("kontexa.database.redis.redis_client", mock_redis):
            ok = await cache_set_json("cache:rag:ws-1:abc", {"hits": 3}, ttl_seconds=99999)
            assert ok is True
            mock_redis.set.assert_awaited_once()
            _, kwargs = mock_redis.set.call_args
            assert kwargs["ex"] == MAX_CACHE_TTL_SECONDS

            val = await cache_get_json("cache:rag:ws-1:abc")
            assert val == {"hits": 3}

    @pytest.mark.asyncio
    async def test_cache_gracefully_handles_redis_outage(self) -> None:
        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(side_effect=ConnectionError("Redis down"))
        mock_redis.set = AsyncMock(side_effect=ConnectionError("Redis down"))

        with patch("kontexa.database.redis.redis_client", mock_redis):
            assert await cache_get_json("cache:rag:ws-1:abc") is None
            assert await cache_set_json("cache:rag:ws-1:abc", {"x": 1}) is False
