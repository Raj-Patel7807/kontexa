# Feature Status

Status of each major feature, checked against the code and the test suite (last updated
2026-12-12 after the backend phase; baseline in `docs/ENDGAME_AUDIT.md`, evidence in
`docs/BACKEND_VERIFICATION.md`). Update this file whenever behavior changes.

- **Implemented** - reachable through the API or UI and covered by passing tests.
- **Partial** - real code exists, but part of the workflow is missing, simulated or not wired.
- **Missing** - not built.
- **Blocked** - cannot be completed or verified without an external dependency or decision.

"Tests" means the backend pytest suite (320 passing; 3 PostgreSQL tests run when
`KONTEXA_TEST_DATABASE_URL` is set and passed against PostgreSQL 16 + pgvector). There are no
frontend tests, so frontend items are verified only by lint, typecheck and build. No live
external provider (Google, GitHub, Linear, Gemini) was called.

| Area | Feature | Status | Evidence / gap |
| :--- | :--- | :---: | :--- |
| Foundation | App factory, settings validation, logging, error handlers | Implemented | `main.py`, `core/`; `test_config.py`, `test_errors.py` |
| Foundation | Health, live, ready, worker health, metrics | Implemented | `api/health.py`, `core/metrics.py`; `test_health.py`. Metrics are per process. |
| Auth | Email/password, sessions, CSRF, logout | Implemented | `api/auth.py`, `core/security.py`; `test_auth.py`, `test_security.py` |
| Auth | Google and GitHub login | Implemented | `services/oauth_login.py`, `api/auth.py`; `test_oauth_login.py` (JWKS signature, claims, signed state cookie, route round trip). Live providers not verified. |
| Tenancy | Workspaces, projects, members, RBAC | Implemented | `services/workspaces.py`; `test_workspaces.py` incl. cross-tenant IDOR tests |
| Chat | Persistent conversations | Implemented | `services/conversations.py`; `test_conversations.py` |
| Chat | SSE streaming, stop generation | Implemented | `api/conversations.py`, `chat/page.tsx`; `test_chat_streaming.py` |
| AI | Gateway with mock, OpenAI and Gemini providers | Implemented | `ai/gateway.py`, `ai/providers/`; `test_ai_gateway.py`, `test_gemini_provider.py` (mocked HTTP). Live Gemini calls not verified. |
| Knowledge | Document upload, extraction, chunking, dedup | Implemented | `services/knowledge.py`; `test_knowledge_ingestion.py` |
| Knowledge | Embeddings, hybrid retrieval, citations | Implemented | `knowledge/hybrid.py`, `services/rag.py`; `test_rag.py`. pgvector queries are not exercised against a real database in tests. |
| Knowledge | Redis query cache | Partial | `core/cache.py` exists; nothing calls it. Not needed at current scale. |
| Connectors | GitHub/Linear OAuth (backend) | Implemented | `services/connectors.py`, AES-256-GCM tokens; `test_connectors.py` |
| Connectors | GitHub/Linear connect from the UI | Implemented | `components/connector-callback.tsx` posts code/state to the backend; signed state in `services/connectors.py`. Not verified against live providers. |
| Connectors | GitHub webhooks | Implemented | Signature required (empty secret rejects); pushes to the default branch queue a sync. `test_connectors.py`, `test_repository_sync.py` |
| Repositories | Repository sync and incremental indexing | Implemented | `services/sync.py`; queued (202) and run by the worker; stale chunks and removed files cleaned up (`test_sync_postgres.py`). Repositories page in the UI still passes the wrong id (Phase 03). |
| Code | Parsing, symbol index, code Q&A with line citations | Implemented | `code/`, `services/code.py`; `test_code_intelligence.py` |
| Workflows | Explain code/architecture, investigate bug, suggest tests, review diff | Implemented | `services/workflows.py`; `test_developer_workflows.py` |
| Context graph | GitHub + Linear graph and queries | Implemented | `services/context_graph.py`; `test_context_graph.py` |
| Agent | Tool registry, risk tiers, plan-hash approvals, audit log | Implemented | `tools/`, `services/tools.py`; `test_tools_and_approvals.py` |
| Agent | Task planning and approval | Implemented | `services/tasks.py`; persisted in `agent_runs`, plan-hash bound, single approval. `test_agent_tasks.py` |
| Agent | Patch generation and verification | Partial | Real LLM patches with unified diffs and Python/JSON syntax checks (`test_agent_tasks.py`). Test commands are intentionally not executed (ADR-022). |
| Agent | Draft PR creation with approval | Implemented | Commits patch to a new branch via the Git data API, then opens a draft PR (`test_github_pull_requests.py` with a mocked transport). Not verified against live GitHub. |
| Worker | Background job processing | Implemented | `worker/jobs.py`: SKIP LOCKED claims, backoff via `run_after`, dead letter, lease recovery, survives DB errors. `test_worker.py`, `test_worker_postgres.py` |
| Security | Headers, rate limiting, SSRF guard, log redaction | Implemented | `core/security_middleware.py`, `core/security.py`, `core/logging.py`; `test_security_hardening.py` |
| Privacy | Workspace export and purge | Implemented | `services/privacy.py`; `test_security_hardening.py`. No UI. |
| Frontend | App shell, auth pages, domain pages | Implemented | 23 routes build cleanly. Navigation has 11 items; not chat-first yet. |
| Frontend | Automated tests | Missing | `npm test` only runs `tsc`. |
| Infra | Docker Compose, CI, Render and Vercel config | Implemented | Compose config validates; CI defined. Image builds and live deploys not verified in this stage. |
| Deployment | Production on Render/Vercel/Aiven | Blocked | Needs access to the hosted services and credentials. |
