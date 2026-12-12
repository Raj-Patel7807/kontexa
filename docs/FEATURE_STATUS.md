# Feature Status

Status of each major feature, checked against the code and the test suite (last updated
2026-12-12 after the production-readiness phase; baseline in `docs/ENDGAME_AUDIT.md`,
evidence in `docs/BACKEND_VERIFICATION.md`, `docs/FRONTEND_UX_REPORT.md`, `docs/E2E_TEST_MATRIX.md`
and `docs/SECURITY_REVIEW.md`). Update this file whenever behavior changes.

- **Implemented** - reachable through the API or UI and covered by passing tests.
- **Partial** - real code exists, but part of the workflow is missing, simulated or not wired.
- **Missing** - not built.
- **Blocked** - cannot be completed or verified without an external dependency or decision.

"Tests" means the backend pytest suite (341 passing without services; 350 with
`KONTEXA_TEST_DATABASE_URL` against PostgreSQL 16 + pgvector and Redis, including the HTTP journey
tests in `tests/integration/test_e2e_journeys_postgres.py`) and the frontend unit tests (18
passing; pure modules only). UI journeys were also exercised in a browser against the production
Docker images (`docs/FINAL_RELEASE_REPORT.md`) with the mock AI provider. No live external provider
(Google, GitHub, Linear, Gemini) was called.

| Area | Feature | Status | Evidence / gap |
| :--- | :--- | :---: | :--- |
| Foundation | App factory, settings validation, logging, error handlers | Implemented | `main.py`, `core/`; `test_config.py`, `test_errors.py` |
| Foundation | Health, live, ready, worker health, metrics | Implemented | `api/health.py`, `core/metrics.py`; `test_health.py`. Metrics are per process. |
| Auth | Email/password, sessions, CSRF, logout | Implemented | `api/auth.py`, `core/security.py`; `test_auth.py`, `test_security.py` |
| Auth | Google and GitHub login | Implemented | `services/oauth_login.py`, `api/auth.py`; `test_oauth_login.py` (JWKS signature, claims, signed state cookie, route round trip). Live providers not verified. |
| Tenancy | Workspaces, projects, members, RBAC | Implemented | `services/workspaces.py`; `test_workspaces.py` incl. cross-tenant IDOR tests |
| Chat | Persistent conversations | Implemented | `services/conversations.py`; `test_conversations.py` |
| Chat | SSE streaming, stop generation | Implemented | `api/conversations.py`, `(app)/chat/page.tsx`; `test_chat_streaming.py`, `sse.test.ts`. Stop was not exercised live (mock replies finish at once). |
| Chat | History, rename/delete, retry, Markdown, mobile | Implemented | `(app)/chat/page.tsx`, `components/chat/`; `markdown.test.ts`; checked in a browser |
| Chat | Citations in chat | Missing | The conversation endpoint does not retrieve; sources are shown in Knowledge → Ask only. |
| AI | Gateway with mock, OpenAI and Gemini providers | Implemented | `ai/gateway.py`, `ai/providers/`; `test_ai_gateway.py`, `test_gemini_provider.py` (mocked HTTP). Gemini defaults are `gemini-3.6-flash` and `gemini-embedding-2` at 1536 dimensions (ADR-030). Live Gemini calls not verified. |
| Knowledge | Document upload, extraction, chunking, dedup | Implemented | `services/knowledge.py`; `test_knowledge_ingestion.py` |
| Knowledge | Embeddings, hybrid retrieval, citations | Implemented | `knowledge/hybrid.py`, `services/rag.py`; `test_rag.py`, `test_e2e_journeys_postgres.py` (PostgreSQL). Fused scores are normalised so the default `min_score` can be met; before `41a57e2` no answer could cite a source. Exact cosine scan (ADR-031). Limitation: there is no semantic-similarity floor, so an unrelated question still cites the nearest chunk. That needs calibrating with real embeddings. |
| Knowledge | Upload, ask with sources, delete (UI) | Implemented | `(app)/knowledge/page.tsx`, `components/knowledge/`; text upload, ungrounded notice and a cited source checked in a browser against the production images. |
| Knowledge | Redis query cache | Partial | `core/cache.py` exists; nothing calls it. Not needed at current scale. |
| Connectors | GitHub/Linear OAuth (backend) | Implemented | `services/connectors.py`, AES-256-GCM tokens; `test_connectors.py` |
| Connectors | GitHub/Linear connect from the UI | Implemented | `components/connector-callback.tsx` posts code/state to the backend; signed state in `services/connectors.py`. Not verified against live providers. |
| Connectors | GitHub webhooks | Implemented | Signature required (empty secret rejects); pushes to the default branch queue a sync. `test_connectors.py`, `test_repository_sync.py` |
| Repositories | Repository sync and incremental indexing | Implemented | `services/sync.py`; queued (202) and run by the worker; stale chunks and removed files cleaned up (`test_sync_postgres.py`). Connections lists linked repositories (`GET .../repositories`) with status, last sync and Sync now; not verified with a real repository. |
| Code | Parsing, symbol index, code Q&A with line citations | Implemented | `code/`, `services/code.py`; `test_code_intelligence.py` |
| Workflows | Explain code/architecture, investigate bug, suggest tests, review diff | Implemented | `services/workflows.py`; `test_developer_workflows.py` |
| Context graph | GitHub + Linear graph and queries | Implemented | `services/context_graph.py`; `test_context_graph.py` |
| Agent | Tool registry, risk tiers, plan-hash approvals, audit log | Implemented | `tools/`, `services/tools.py`; `test_tools_and_approvals.py` |
| Agent | Task planning and approval | Implemented | `services/tasks.py`; persisted in `agent_runs`, plan-hash bound, single approval. `test_agent_tasks.py` |
| Agent | Patch generation and verification | Partial | Real LLM patches with unified diffs and Python/JSON syntax checks (`test_agent_tasks.py`). Test commands are intentionally not executed (ADR-022). |
| Agent | Draft PR creation with approval | Implemented | Commits patch to a new branch via the Git data API, then opens a draft PR (`test_github_pull_requests.py` with a mocked transport). Not verified against live GitHub. |
| Worker | Background job processing | Implemented | `worker/jobs.py`: SKIP LOCKED claims, backoff via `run_after`, dead letter, lease recovery, survives DB errors. `test_worker.py`, `test_worker_postgres.py` |
| Security | Headers, rate limiting, CSRF on all session mutations, log redaction | Implemented | `core/security_middleware.py`, `api/deps.py`, `core/logging.py`; `test_security_hardening.py`, `test_csrf_coverage.py`. Rate limiting needs a trusted proxy setting in production (SECURITY_REVIEW O1). SSRF guard exists but no user-supplied URL is fetched. |
| Connectors | Linear team selection and sync | Missing | Linear issues are fetched only for the context graph; no team selection, stored sync or Linear webhook route. |
| Quality | End-to-end journeys and cross-tenant denial | Implemented | `test_e2e_journeys_postgres.py` (runs in CI with a PostgreSQL service); `docs/E2E_TEST_MATRIX.md` |
| Privacy | Workspace export and purge | Implemented | `services/privacy.py`; `test_security_hardening.py`. Settings → Data (admin export, owner delete). |
| Settings | Workspace, projects, members and roles (UI) | Implemented | `(app)/settings/page.tsx`, `components/settings/`; backend `test_workspaces.py`; checked in a browser |
| Frontend | App shell, auth pages, navigation | Implemented | `(app)/layout.tsx`, `app-shell.tsx`: Chat, Knowledge, Connections, Settings plus a Developer tools group; 23 routes build. Developer tool pages only checked by lint/typecheck/build. |
| Frontend | Client data cache and hover prefetch | Implemented | `app/lib/query-cache.ts`, `use-query.ts`, `queries.ts` (ADR-033): stale-while-revalidate, request dedup, cleared on sign-out. `query-cache.test.ts`; revisits made no API calls in a browser check |
| Frontend | Design system, command menu, redesigned screens | Implemented | `globals.css` tokens and motion (reduced-motion respected), `components/ui/` (toast, icons, card), `command-palette.tsx` (Ctrl/Cmd+K), landing, auth, chat, knowledge (drag-and-drop upload), connections, settings. Checked in a browser at 1440 px and 375 px and on a production build; no component tests |
| Frontend | Automated tests | Partial | `npm test`: 26 node:test unit tests (API client, SSE, Markdown, redirects, query cache). No component or end-to-end tests. |
| Infra | Docker Compose, CI, Render and Vercel config | Implemented | Images built and the Compose stack run locally: migrate service, `/ready`, worker start, non-root (uid 1001), clean SIGTERM shutdown. CI is defined but has not run on GitHub; live deploys are not verified. |
| Deployment | Production on Render/Vercel/Aiven | Blocked | Needs access to the hosted services and credentials. |
