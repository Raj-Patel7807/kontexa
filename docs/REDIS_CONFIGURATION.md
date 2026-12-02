# Redis Configuration — Kontexa (1 GB Budget)

- **Connection**: Configured via `REDIS_URL` (`rediss://...` in production).
- **Key Namespaces & Bounded TTLs**:
  - `rl:{ip}:{bucket}`: Rate limiting (`EXPIRE 60s`).
  - `cache:{namespace}:{workspace_id}:{hash}`: Disposable application/RAG cache (`DEFAULT_CACHE_TTL_SECONDS=300`, `MAX_CACHE_TTL_SECONDS=3600`).
- **Outage Resilience**: Both `RateLimitMiddleware` and `core/cache.py` fall back gracefully if Redis is unreachable.
