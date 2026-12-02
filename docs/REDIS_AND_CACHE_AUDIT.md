# Redis & Cache Audit — Kontexa

## 1. Current Redis Usage
Inspected `backend/src/kontexa/database/redis.py` and all callers:
- `redis_client = Redis.from_url(settings.redis_url, decode_responses=False)`
- Currently used **only** for `check_redis_connection()` (`PING`) in `/health`, `/ready`, `/worker/health`, and `WorkerService.start()`, plus `close_redis_connection()` on shutdown.
- **No** Celery broker, **no** unbounded keys, and **no** key collisions currently exist.

## 2. Bounded Caching & 1 GB Storage Strategy

| Key Prefix | Purpose | Max TTL | Eviction / Bounds |
| :--- | :--- | :---: | :--- |
| `rl:{ip}:{bucket}` | Distributed rate limiting | `60s` | Fixed `EXPIRE 60` per key |
| `oauth:tx:{state}` | OAuth state/nonce/PKCE | `300s` | Single-use `GETDEL` + `300s` TTL |
| `rag:q:{ws_id}:{hash}` | Hybrid RAG query cache | `300s` | Max 512 MB `allkeys-lru` policy for cache DB/prefix |
| `job:lease:{job_id}` | Worker job lease lock | `600s` | Released on completion or `600s` TTL |
