"""Bounded, tenant-scoped Redis caching utility with hit/miss telemetry."""

import hashlib
import json
import logging
from typing import Any

from kontexa.core.metrics import metrics_registry

logger = logging.getLogger(__name__)

DEFAULT_CACHE_TTL_SECONDS = 300
MAX_CACHE_TTL_SECONDS = 3600


def build_cache_key(namespace: str, workspace_id: str, raw_key: str) -> str:
    """Build a deterministic, tenant-scoped, bounded-length Redis cache key."""
    digest = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:24]
    return f"cache:{namespace}:{workspace_id}:{digest}"


async def cache_get_json(key: str) -> Any | None:
    """Retrieve and deserialize a JSON value from Redis, recording hit/miss metrics."""
    try:
        from kontexa.database.redis import redis_client

        raw = await redis_client.get(key)
        if raw is None:
            metrics_registry.inc("cache_misses_total", {"namespace": key.split(":")[1]})
            return None
        metrics_registry.inc("cache_hits_total", {"namespace": key.split(":")[1]})
        return json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
    except Exception as exc:
        logger.debug("Redis cache_get_json fallback for %s: %s", key, type(exc).__name__)
        return None


async def cache_set_json(
    key: str, value: Any, ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS
) -> bool:
    """Serialize and store a JSON value in Redis with a mandatory bounded TTL."""
    bounded_ttl = max(1, min(ttl_seconds, MAX_CACHE_TTL_SECONDS))
    try:
        from kontexa.database.redis import redis_client

        payload = json.dumps(value, default=str).encode("utf-8")
        await redis_client.set(key, payload, ex=bounded_ttl)
        return True
    except Exception as exc:
        logger.debug("Redis cache_set_json fallback for %s: %s", key, type(exc).__name__)
        return False


async def cache_delete(key: str) -> None:
    """Delete a single cache key from Redis if present."""
    try:
        from kontexa.database.redis import redis_client

        await redis_client.delete(key)
    except Exception as exc:
        logger.debug("Redis cache_delete fallback for %s: %s", key, type(exc).__name__)
