# Architecture Audit — Kontexa

## 1. Current Architecture
- **Backend**: FastAPI modular monolith (`backend/src/kontexa/`), SQLAlchemy 2.0 async ORM, Alembic (`20260811_0001` -> `20261130_0004`), `AIGateway` (`mock`, `openai`, `gemini`).
- **Frontend**: Next.js 16 App Router (`frontend/src/app/`), TypeScript, Tailwind CSS v4.
- **Data**: PostgreSQL 16 (`pgvector`) + Redis 7.

## 2. Architectural Issues & Solutions

| ID | Severity | File / Module | Root Cause | Proposed Solution | Acceptance Criteria |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **ARCH-01** | **High** | `backend/src/kontexa/core/security_middleware.py` | `RateLimitMiddleware` stores hit timestamps in an in-memory `defaultdict(list)`, which does not share state across multiple Render instances. | Back rate-limit counters with Redis `INCR` + `EXPIRE` (with in-memory fallback if Redis is unavailable). | Rate limits are enforced consistently across multi-worker/multi-instance deployments. |
| **ARCH-02** | **Medium** | `backend/src/kontexa/core/metrics.py` | `MetricsRegistry` is process-local in-memory. | Export per-worker metrics or aggregate via Redis/Prometheus scrape targets. | `/metrics` reflects accurate per-instance telemetry. |
| **ARCH-03** | **Low** | `backend/src/kontexa/services/tasks.py` | `AgentTaskExecutionService` stores active task state in an in-memory dictionary `_tasks` rather than a dedicated DB table. | Persist `AgentTask` state in PostgreSQL so tasks survive API/worker restarts. | Tasks remain inspectable after process restart. |
