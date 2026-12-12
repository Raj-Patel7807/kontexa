# Feature Status

Status of each major feature, checked against the code and the test suite on 2026-12-12
(see `docs/ENDGAME_AUDIT.md` for the baseline). Update this file whenever behavior changes.

- **Implemented** - reachable through the API or UI and covered by passing tests.
- **Partial** - real code exists, but part of the workflow is missing, simulated or not wired.
- **Missing** - not built.
- **Blocked** - cannot be completed or verified without an external dependency or decision.

"Tests" means the backend pytest suite (287 passing). There are no frontend tests, so
frontend items are verified only by lint, typecheck and build.

| Area | Feature | Status | Evidence / gap |
| :--- | :--- | :---: | :--- |
| Foundation | App factory, settings validation, logging, error handlers | Implemented | `main.py`, `core/`; `test_config.py`, `test_errors.py` |
| Foundation | Health, live, ready, worker health, metrics | Implemented | `api/health.py`, `core/metrics.py`; `test_health.py`. Metrics are per process. |
| Auth | Email/password, sessions, CSRF, logout | Implemented | `api/auth.py`, `core/security.py`; `test_auth.py`, `test_security.py` |
| Auth | Google and GitHub login | Partial | `services/oauth_login.py`; `test_oauth_login.py`. Google `id_token` signature not verified against JWKS; OAuth state kept in `sessionStorage`. Live providers not verified. |
| Tenancy | Workspaces, projects, members, RBAC | Implemented | `services/workspaces.py`; `test_workspaces.py` incl. cross-tenant IDOR tests |
| Chat | Persistent conversations | Implemented | `services/conversations.py`; `test_conversations.py` |
| Chat | SSE streaming, stop generation | Implemented | `api/conversations.py`, `chat/page.tsx`; `test_chat_streaming.py` |
| AI | Gateway with mock, OpenAI and Gemini providers | Implemented | `ai/gateway.py`, `ai/providers/`; `test_ai_gateway.py`, `test_gemini_provider.py` (mocked HTTP). Live Gemini calls not verified. |
| Knowledge | Document upload, extraction, chunking, dedup | Implemented | `services/knowledge.py`; `test_knowledge_ingestion.py` |
| Knowledge | Embeddings, hybrid retrieval, citations | Implemented | `knowledge/hybrid.py`, `services/rag.py`; `test_rag.py`. pgvector search is not run against a real database in tests. |
| Knowledge | Redis query cache | Partial | `core/cache.py` exists; nothing calls it. |
| Connectors | GitHub/Linear OAuth (backend) | Implemented | `services/connectors.py`, AES-256-GCM tokens; `test_connectors.py` |
| Connectors | GitHub/Linear connect from the UI | Partial | Callback pages redirect without posting `code`/`state` to the backend, so the connection never completes. |
| Connectors | GitHub webhooks | Implemented | HMAC signature check in `api/connectors.py` |
| Repositories | Repository sync and incremental indexing | Partial | `services/sync.py`; `test_repository_sync.py`. Runs inline in the HTTP request, not in the worker. |
| Code | Parsing, symbol index, code Q&A with line citations | Implemented | `code/`, `services/code.py`; `test_code_intelligence.py` |
| Workflows | Explain code/architecture, investigate bug, suggest tests, review diff | Implemented | `services/workflows.py`; `test_developer_workflows.py` |
| Context graph | GitHub + Linear graph and queries | Implemented | `services/context_graph.py`; `test_context_graph.py` |
| Agent | Tool registry, risk tiers, plan-hash approvals, audit log | Implemented | `tools/`, `services/tools.py`; `test_tools_and_approvals.py` |
| Agent | Task planning and approval | Partial | `services/tasks.py`; `test_agent_tasks.py`. Task state is in process memory and lost on restart. |
| Agent | Sandboxed execution and verification | Partial | `sandbox/runner.py` returns simulated test output; no command is run. Path traversal and sensitive-file guards are real. |
| Agent | Draft PR creation with approval | Partial | `services/pull_requests.py`; `test_github_pull_requests.py`. Gated on the simulated verification above. Not verified against live GitHub. |
| Worker | Background job processing | Partial | `worker/main.py` lifecycle and `worker/reliability.py` helpers are tested, but the loop does not claim or run jobs. |
| Security | Headers, rate limiting, SSRF guard, log redaction | Implemented | `core/security_middleware.py`, `core/security.py`, `core/logging.py`; `test_security_hardening.py` |
| Privacy | Workspace export and purge | Implemented | `services/privacy.py`; `test_security_hardening.py`. No UI. |
| Frontend | App shell, auth pages, domain pages | Implemented | 23 routes build cleanly. Navigation has 11 items; not chat-first yet. |
| Frontend | Automated tests | Missing | `npm test` only runs `tsc`. |
| Infra | Docker Compose, CI, Render and Vercel config | Implemented | Compose config validates; CI defined. Image builds and live deploys not verified in this stage. |
| Deployment | Production on Render/Vercel/Aiven | Blocked | Needs access to the hosted services and credentials. |
