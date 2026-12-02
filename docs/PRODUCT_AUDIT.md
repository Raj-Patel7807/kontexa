# Product Audit — Kontexa

## 1. Executive Summary
Kontexa is a FastAPI + Next.js 16 + PostgreSQL (`pgvector`) + Redis modular monolith with 25 ORM tables, 4 linear Alembic migrations, and 23 Next.js routes. Core authentication, multi-tenant workspaces, chat/SSE, knowledge ingestion, hybrid RAG, GitHub/Linear connectors, context graph, sandboxed agent tasks, and gated draft PRs are implemented.

## 2. Key Product Findings

| ID | Severity | File / Module | Root Cause | Proposed Solution | Acceptance Criteria |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **PROD-01** | **High** | `frontend/src/app/connectors/*/callback/page.tsx` | Connector callback pages currently validate `code`/`state` and redirect to `/connectors` without posting the `code` to `/api/v1/workspaces/{id}/connectors/{provider}/oauth/callback`. | Store `kontexa_connector_ws` in `sessionStorage` on OAuth init and forward `code` + `state` to the backend callback endpoint. | Connecting GitHub or Linear from `/connectors` persists an encrypted `Integration` row. |
| **PROD-02** | **Medium** | `backend/src/kontexa/worker/main.py` | Worker polls in a heartbeat loop (`asyncio.sleep(1.0)`) without dequeuing `SyncJob` rows from Redis/DB. | Wire `WorkerService.run()` to claim pending `SyncJob` rows and execute `RepositorySyncService` / `recover_stuck_jobs`. | Background sync jobs execute asynchronously in the worker process. |
| **PROD-03** | **Medium** | `frontend/src/app/tasks/page.tsx`, `workflows/page.tsx` | Authenticated pages use inconsistent spacing/headers compared to `PageHeader` in `components/ui/page-header.tsx`. | Adopt `PageHeader`, `CodeBlock`, and `Toast` consistently across all authenticated routes. | All authenticated pages share uniform layout, breadcrumbs, and toast feedback. |
