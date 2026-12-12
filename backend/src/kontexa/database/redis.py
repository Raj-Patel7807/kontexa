"""Redis client lifecycle and connectivity operations."""

from redis.asyncio import Redis

from kontexa.core.config import settings

# Redis is optional at runtime: bound every wait so an unreachable server fails fast and
# callers (rate limiting, cache) fall back instead of hanging the request.
redis_client: Redis = Redis.from_url(
    settings.redis_url,
    decode_responses=False,
    socket_connect_timeout=2,
    socket_timeout=2,
)


async def check_redis_connection() -> None:
    """Verify Redis responds to a PING command using the application client."""
    await redis_client.ping()


async def close_redis_connection() -> None:
    """Close Redis connections during application shutdown."""
    await redis_client.aclose()
