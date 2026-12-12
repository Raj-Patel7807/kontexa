# Architecture Decision Records (ADRs)

This document records the foundational architecture and engineering decisions established for Kontexa.

---

## ADR-001: Modular Monolith Backend Architecture

- **Status**: Accepted
- **Context**: The product requires complex coordination across authentication, conversations, document retrieval, and external connectors. Splitting into microservices introduces distributed transactions, RPC overhead, complex deployment, and network failure modes.
- **Decision**: Build the Kontexa backend as a single FastAPI modular monolith (`backend/src/kontexa/`). Domain modules (auth, workspaces, chat, rag, connectors, agent) maintain explicit interfaces and layers.
- **Consequences**:
    - _Positive_: Simple local development, single database transaction boundary, unified migration history, easy deployment on single container host (Render / Railway).
    - _Negative_: Developers must enforce internal boundaries strictly to prevent circular dependencies.

---

## ADR-002: PostgreSQL 16 with pgvector for Relational and Vector Data

- **Status**: Accepted
- **Context**: Kontexa requires relational tables for users, workspaces, projects, and conversations, along with vector similarity search for document and code chunks. Using a standalone vector database (e.g. Pinecone, Qdrant) requires dual-database transactions and data synchronization.
- **Decision**: Use PostgreSQL 16 with the `pgvector` extension for both relational records and embedding vectors.
- **Consequences**:
    - _Positive_: Atomic transactions across relational entities and vector chunks, ACID guarantees, single backup and restore pipeline (Aiven managed PostgreSQL).
    - _Negative_: Large-scale vector indexing requires tuning PostgreSQL memory parameters (`maintenance_work_mem`, IVFFlat/HNSW lists).

---

## ADR-003: Targeted Redis Utilization

- **Status**: Accepted
- **Context**: A fast in-memory store is needed for short-lived operational concerns, but persisting critical application state in Redis introduces data loss risks.
- **Decision**: Restrict Redis to short-lived caching, session token storage, rate-limiting counters, and job queues. PostgreSQL remains the sole permanent system of record.
- **Consequences**:
    - _Positive_: Clean separation between volatile cache and durable storage; Redis can be flushed or restarted without data loss.

---

## ADR-004: Monorepo Layout with Next.js 16 and FastAPI

- **Status**: Accepted
- **Context**: Frontend (web client) and Backend (API) evolve tightly together during rapid iterative feature sprints.
- **Decision**: Maintain both in a single repository: `frontend/` (Next.js 16 App Router, React 19, TypeScript, Tailwind CSS v4) and `backend/` (FastAPI, Python 3.12+, uv).
- **Consequences**:
    - _Positive_: Atomic cross-stack commits, unified PR review, simplified Docker Compose orchestration.
    - _Negative_: Tooling must accommodate both Node.js and Python ecosystems.

---

## ADR-005: Provider-Independent AI Gateway Boundary

- **Status**: Accepted
- **Context**: Hardcoding vendor SDKs (e.g. `openai` or `anthropic`) directly into conversation or retrieval domain logic couples the codebase to specific model providers and prevents seamless failover or local testing.
- **Decision**: Isolate all LLM and embedding invocations behind an internal gateway abstraction (`AIGateway` interface). Domain modules receive typed responses without knowing the underlying vendor.
- **Consequences**:
    - _Positive_: Enables switching models via configuration, mockable test providers for CI, and multi-provider load balancing.
    - _Negative_: Internal abstraction must normalize streaming events and token usage formats across vendors.

---

## ADR-006: Alembic Migrations as Sole Database Source of Truth

- **Status**: Accepted
- **Context**: Static SQL scripts can drift from SQLAlchemy ORM models if maintained separately.
- **Decision**: Alembic migrations under `backend/migrations/versions/` are the sole authoritative source of truth for the database schema. `infrastructure/database/schema.sql` is strictly for bootstrapping empty instances and must be verified against Alembic.
- **Consequences**:
    - _Positive_: Version-controlled, reversible schema evolution tested in CI.
    - _Negative_: Every schema change requires generating and verifying an Alembic migration.

---

## ADR-007: Strict Truthfulness & Status Classification Policy

- **Status**: Accepted
- **Context**: Complex AI projects frequently suffer from "documentation debt" where documentation claims features exist when only database tables or dummy UI screens are present.
- **Decision**: Enforce four strict status labels across all documentation: **`Implemented`**, **`Partial`**, **`Planned`**, and **`Deprecated`**. Never label a feature as `Implemented` unless it has functional user-reachable code and automated test coverage.
- **Consequences**:
    - _Positive_: Eliminates ambiguity for developers, contributors, and reviewers; ensures complete transparency.
    - _Negative_: Requires disciplined updates to docs during every sprint.

---

## ADR-008: Human-in-the-Loop Control for Agent Write Actions

- **Status**: Accepted
- **Context**: Autonomous AI agents modifying code or external systems without human review introduce security risks, repository corruption, and unintended side effects.
- **Decision**: All agent actions are read-only by default. Any write action (editing code, pushing git branches, creating draft pull requests, updating tickets) requires an explicit human approval step cryptographically bound to an immutable plan hash.
- **Consequences**:
    - _Positive_: Prevents hallucinated commands or unauthorized mutations; safe for sensitive repositories.
    - _Negative_: Requires UI approval flows and prevents 100% hands-off automation.

---

## ADR-009: Phased Connector Strategy with GitHub as Deep MVP Connector

- **Status**: Accepted
- **Context**: The long-term product vision encompasses a wide ecosystem (code, chat, email, project management, wikis, and observability). Attempting to build 10+ connectors simultaneously in the first release would result in shallow, fragile integrations that provide minimal developer value.
- **Decision**: Focus first-release engineering strictly on GitHub as a deep connector (repository sync, AST symbol extraction, commit history, file/line citations, and draft PR creation), accompanied by exactly one secondary connector (Linear or Jira) to demonstrate cross-source context correlation. Defer Slack, Discord, Notion, Confluence, Gmail, Outlook, Sentry, Datadog, and additional VCS providers to subsequent phases.
- **Consequences**:
    - _Positive_: Delivers a cohesive, high-utility developer experience for code intelligence before expanding integration breadth; limits security attack surface and OAuth management complexity.
    - _Negative_: Users requesting communication or observability connectors must wait for subsequent phases.

---

## ADR-010: Server-Sent Events (SSE) for Real-Time Streaming

- **Status**: Accepted
- **Context**: The conversational assistant requires real-time token streaming to deliver responsive UX with minimal time-to-first-token. Transport candidates include WebSockets, Server-Sent Events (SSE), and HTTP chunked transfer.
- **Decision**: Adopt Server-Sent Events (SSE) via `text/event-stream` over standard HTTP.
- **Consequences**:
    - _Positive_: Works out-of-the-box over standard HTTP/2, corporate firewalls, and Vercel proxy rewrites; passes standard HttpOnly session cookies without custom handshake auth; native browser reconnect handling via `EventSource`; half-duplex nature matches the request-response conversational pattern.
    - _Negative_: Unidirectional from server to client; client cancellations require an explicit HTTP cancellation request or socket drop.

---

## ADR-011: HttpOnly Secure Cookie-Based Session Architecture with Redis Lookup

- **Status**: Accepted
- **Context**: Authentication tokens stored in browser `localStorage` or `sessionStorage` are vulnerable to exfiltration via Cross-Site Scripting (XSS). Pure stateless JWTs cannot be revoked immediately upon logout or compromise.
- **Decision**: Issue random, cryptographically secure 256-bit session tokens stored in `HttpOnly`, `SameSite=Lax`, `Secure` browser cookies. Cache session profiles in Redis (900-second sliding TTL) with PostgreSQL backup.
- **Consequences**:
    - _Positive_: Complete immunity against JavaScript-based token theft (XSS); instant session revocation via `redis.delete()`; sub-millisecond session validation on hot requests.
    - _Negative_: Requires stateful session management and Redis availability.

---

## ADR-012: Decoupled Worker Process for Background Tasks

- **Status**: Accepted
- **Context**: Operations such as repository synchronization, AST symbol parsing, document embedding, and sandboxed test execution require significant CPU and wall-clock time (10s to 5 minutes). Running these inside FastAPI async request handlers blocks event loops and triggers HTTP gateway timeouts.
- **Decision**: Run a dedicated background worker process sharing the codebase, PostgreSQL database, and Redis task queue. The web API enqueues tasks; the worker executes them asynchronously.
- **Consequences**:
    - _Positive_: Web API maintains sub-100ms response times; workers can be scaled independently on Render/Railway based on queue depth; sandbox execution failures cannot crash the web API.
    - _Negative_: Requires running and monitoring a secondary container process in deployment.

---

## ADR-013: Hybrid Vector and Lexical Retrieval Strategy with RRF

- **Status**: Accepted
- **Context**: Pure vector search struggles with exact code identifiers, class names, and error strings (e.g. `test_models_initialization`). Pure lexical search fails on conceptual queries (e.g. "how are session tokens verified").
- **Decision**: Implement hybrid retrieval combining `pgvector` cosine similarity search with PostgreSQL trigram (`pg_trgm`) and full-text search (`tsvector`), merged via Reciprocal Rank Fusion (RRF).
- **Consequences**:
    - _Positive_: Superior recall and precision across both conceptual questions and exact code symbol inquiries; all search operations remain within the single PostgreSQL database.
    - _Negative_: Requires creating and maintaining both vector IVFFlat indexes and GIN/trigram text indexes.

---

## ADR-014: Two-Phase Hash-Bound Agent Approval Model

- **Status**: Accepted
- **Context**: Allowing autonomous AI agents to modify code, execute terminal commands, or push git branches without human review creates intolerable risks of hallucination, accidental deletion, or prompt injection exploitation.
- **Decision**: Enforce a mandatory two-phase workflow for all mutating agent tasks:
    1. _Planning Phase_: The agent generates an execution manifest (diff hunks, file targets, shell commands) and computes `plan_hash = SHA256(canonical_manifest)`.
    2. _Execution Phase_: Execution is rejected unless the developer submits a signed approval containing the identical `plan_hash`.
- **Consequences**:
    - _Positive_: Cryptographically guarantees that what the developer saw and approved is strictly what executes; prevents unauthorized drift or command injection.
    - _Negative_: Requires an interactive UI approval step, preventing fully autonomous unattended execution.

---

## ADR-015: URL Path-Based API Versioning (`/api/v1/`)

- **Status**: Accepted
- **Context**: System contracts must evolve predictably without breaking web clients or integrations.
- **Decision**: Prefix all domain, entity, and product endpoints with `/api/v1/`. Health checks retain `/health` and `/api/v1/health`.
- **Consequences**:
    - _Positive_: Explicit contract boundaries, straightforward router modularity in FastAPI, clear deprecation path for future breaking changes.
    - _Negative_: URL paths include explicit version segments.

---

## ADR-016: Tests Never Load the Local `.env`

- **Status**: Accepted (2026-12-12)
- **Context**: `Settings` reads `backend/.env`. A developer `.env` with production values made every test module fail at import, and real provider keys made tests attempt network calls.
- **Decision**: `KONTEXA_ENV_FILE` sets the dotenv path (default `.env`; empty disables it). `tests/conftest.py` sets it to empty, so tests depend only on code defaults and explicit test values.
- **Consequences**:
    - _Positive_: The suite gives the same result on every machine and in CI, and never uses real credentials.
    - _Negative_: A test that needs a setting must pass it explicitly.

---

## ADR-017: Keep Next.js and the Modular Monolith for the Endgame

- **Status**: Accepted (2026-12-12)
- **Context**: The endgame audit asked whether to move the frontend to React/Vite or to split the backend.
- **Decision**: Keep both. The Next.js app already builds and deploys on Vercel, and a migration would cost time without fixing any identified problem. The backend's issues (in-memory task state, idle worker, simulated sandbox) are fixed inside the monolith.
- **Consequences**:
    - _Positive_: Effort goes into real gaps instead of rewrites.
    - _Negative_: None significant at this project's scale.

---

## ADR-018: One Audit Document Instead of Per-Topic Reports

- **Status**: Accepted (2026-12-12)
- **Context**: Sixteen small audit/report files overlapped and several claimed results the code does not support.
- **Decision**: Keep the verified baseline in `docs/ENDGAME_AUDIT.md` and feature truth in `docs/FEATURE_STATUS.md`. Do not add new report files per sprint.
- **Consequences**:
    - _Positive_: Fewer places to keep in sync; less stale information.
    - _Negative_: Historical reports are only available from git history.

---

## ADR-019: OAuth Transaction State in a Signed HttpOnly Cookie

- **Status**: Accepted (2026-12-12)
- **Context**: Login callbacks received `state`, `expected_state`, nonce and PKCE verifier from the browser, so the state check compared the client's values with themselves. Google ID tokens were decoded without signature checks.
- **Decision**: `/init` stores state, nonce and verifier in an HMAC-signed, 10-minute HttpOnly cookie scoped to `/api/v1/auth`; `/callback` reads and clears it. Google ID tokens are verified RS256 against Google's JWKS (cached one hour) with `cryptography`, which was already a dependency. Connector OAuth uses the same signed-value helper for its `state`. Redis was not used because it is optional at runtime and a cookie needs no extra infrastructure.
- **Consequences**:
    - _Positive_: Login CSRF and forged connector state are rejected; no secrets in `sessionStorage`.
    - _Negative_: The cookie must reach the API cross-site, so it follows the session cookie's `SameSite`/`Secure` settings.

---

## ADR-020: Canned Integration Responses Only in `APP_ENV=test`

- **Status**: Accepted (2026-12-12)
- **Context**: Connectors and OAuth login returned fabricated tokens, repositories, files and issues whenever credentials were missing, a code started with `mock_`, or (Linear) in every development run. Production could do the same.
- **Decision**: Canned responses are allowed only when `APP_ENV=test`, which production validation can never be. Elsewhere a missing provider configuration returns `503 CONNECTOR_NOT_CONFIGURED` and missing workspace credentials return `422`. Production also rejects `AI_DEFAULT_PROVIDER=mock`. The test suite runs with `APP_ENV=test`.
- **Consequences**:
    - _Positive_: The UI can no longer show fake data as if it were real.
    - _Negative_: Local development needs real OAuth apps to use connectors. The real HTTP paths are only covered where tests inject an HTTP transport.

---

## ADR-021: Database-Backed Job Queue with `SKIP LOCKED`

- **Status**: Accepted (2026-12-12)
- **Context**: Repository sync ran inside the HTTP request and the worker did nothing. ADR-003 reserved Redis for queues, but Redis is optional here and the `sync_jobs` table already existed.
- **Decision**: The API inserts `pending` SyncJobs; the worker claims them with `SELECT ... FOR UPDATE SKIP LOCKED`, retries with exponential backoff using a new `run_after` column, dead-letters after three attempts, and resets `running` jobs whose lease (10 minutes) expired. No Celery or Redis queue is added. This supersedes the "job queues" part of ADR-003.
- **Consequences**:
    - _Positive_: Durable, transactional, no new infrastructure; several workers are safe.
    - _Negative_: Polling (2 s idle interval). A sync running longer than the lease could run twice; indexing is incremental, so the second run is harmless but wasted.

---

## ADR-022: Agent Patches Are Generated and Statically Checked, Never Executed

- **Status**: Accepted (2026-12-12)
- **Context**: Agent execution wrote placeholder files and returned hard-coded test output. Running a repository's test command on the API host would execute untrusted code with the server's network and secrets, and the deployment has no container sandbox.
- **Decision**: On approval the agent generates full new contents for the planned files from the indexed originals, rejects any other path, builds unified diffs, and syntax-checks Python and JSON files by parsing them (bounded repair attempts). The test command is reported as not run. Draft PRs commit the patch to a new branch, and the repository's CI runs the tests there. Task state is persisted in `agent_runs`.
- **Consequences**:
    - _Positive_: Nothing untrusted executes on the server; every reported result is real.
    - _Negative_: No pre-PR test signal. Running tests would need an isolated runner (for example a separate container service), which is out of scope for this project.

---

## ADR-023: Keep Next.js; Signed-in Pages Share One Client Layout

- **Status**: Accepted (2026-12-12)
- **Context**: The frontend phase asked whether to move from Next.js to Vite. Every page is a client component that talks to the FastAPI backend, and each one fetched the session, workspaces and projects separately.
- **Decision**: Stay on Next.js 16. A Vite migration would change routing, the build and the Vercel setup with no user-facing gain. Signed-in pages move into an `(app)` route group. Its client layout provides the session, workspace and project once through `WorkspaceProvider`, and the shell keys pages by workspace and project. Dashboard, RAG and Repositories redirect to Chat, Knowledge and Connections.
- **Consequences**:
    - _Positive_: One loading and error path. Switching workspace or project resets page state. Old links keep working.
    - _Negative_: Rendering is client-side only; no server components are used for data.

---

## ADR-024: One Typed API Client with Automatic CSRF

- **Status**: Accepted (2026-12-12)
- **Context**: The 13 domain clients each built URLs and headers. Nine of them used a relative `/api/v1` that the rewrite mangled, so they got 404s. Error handling differed from page to page.
- **Decision**: `src/app/lib/api.ts` is the only place that calls `fetch`. It builds `${NEXT_PUBLIC_API_URL}/api/v1…` and sends cookies. It caches the CSRF token and attaches it to mutating requests, refreshing once on a CSRF 403. It turns error bodies into `ApiError(message, status, code, requestId)`. On a 401 it dispatches `kontexa:unauthorized`, and the session provider redirects to login. SSE uses the same client and a small incremental parser.
- **Consequences**:
    - _Positive_: Consistent, readable errors; no page handles CSRF itself.
    - _Negative_: The API URL is a build-time variable.

---

## ADR-025: Markdown Rendered Without HTML

- **Status**: Accepted (2026-12-12)
- **Context**: Model output and retrieved documents are untrusted, and replies need tables and code blocks. A Markdown library plus a sanitizer adds dependencies, and any slip in the sanitizer becomes an XSS hole.
- **Decision**: A small parser (`lib/markdown.ts`) produces an AST covering headings, lists, quotes, tables, code fences, inline code, emphasis and links. `components/markdown.tsx` renders it as React elements, so raw HTML is shown as text. Links are limited to http(s) and mailto.
- **Consequences**:
    - _Positive_: No HTML injection path and no new dependency; unit tested.
    - _Negative_: Only a common subset of Markdown is supported (no nested lists or footnotes).

---

## ADR-026: Frontend Unit Tests on the Node Test Runner

- **Status**: Accepted (2026-12-12)
- **Context**: `npm test` only ran `tsc`. Adding Vitest or Jest would bring new dependencies and configuration for a handful of pure modules.
- **Decision**: Tests in `src/tests/*.test.ts` run with `node --test`, using Node 22 type stripping. They cover the API client, the SSE parser, Markdown and the post-login redirect check. CI uses Node 22.
- **Consequences**:
    - _Positive_: No dependency, fast, runs in CI.
    - _Negative_: There are no component or browser tests; journeys are checked by hand (`docs/FRONTEND_UX_REPORT.md`).

---

## ADR-027: CSRF Coverage Is Enforced by a Route-Walking Test

- **Status**: Accepted (2026-12-12)
- **Context**: CSRF was added route by route, and 15 state-changing routes were missed. Production uses `SameSite=None`, so the token is the only CSRF defence.
- **Decision**: Every session-authenticated POST/PUT/PATCH/DELETE route depends on `require_csrf`. `test_csrf_coverage.py` walks the application's routes and fails if one does not. Routes that run before a session exists (register, login, OAuth callbacks), the signed GitHub webhook and pure template rendering are listed as explicit exceptions. A bearer token skips CSRF only when no session cookie is present.
- **Consequences**:
    - _Positive_: A new route cannot silently ship without CSRF.
    - _Negative_: Route tests that fake the user must also override `require_csrf`.

---

## ADR-028: Rate-Limit Buckets Follow Credential Use

- **Status**: Accepted (2026-12-12)
- **Context**: Every `/auth/*` path shared a 20-per-minute bucket, so session reads made on each page load locked users out.
- **Decision**: The strict bucket covers only login, register and OAuth init/callback, the routes where guessing or abuse happens. Everything else, including `/auth/me` and `/auth/csrf`, uses the general per-IP limit. Counters live in Redis, with a per-process memory fallback; Redis calls have 2 s timeouts.
- **Consequences**:
    - _Positive_: Brute-force protection stays in place without affecting normal use.
    - _Negative_: Limits are per client IP, which is only correct once the platform's proxy addresses are trusted (see SECURITY_REVIEW O1).

---

## ADR-029: CI Runs the PostgreSQL Integration Tests

- **Status**: Accepted (2026-12-12)
- **Context**: Tests that need PostgreSQL + pgvector were always skipped in CI, so tenant isolation, worker claiming and retrieval were only checked on developer machines.
- **Decision**: The backend job starts a `pgvector/pgvector:pg16` service, applies, rolls back and re-applies the migrations, and runs the full pytest suite with `KONTEXA_TEST_DATABASE_URL`. Redis is not provided, so the no-Redis fallbacks are what CI exercises. Both jobs also audit dependencies (pip-audit; `npm audit --omit=dev --audit-level=high`).
- **Consequences**:
    - _Positive_: Integration tests and migration reversibility are checked on every change.
    - _Negative_: A slower backend job; audits need network access and may fail on newly published advisories, which is intended.

## ADR-030: Current Gemini Models, 1536-Dimension Embeddings

- **Status**: Accepted (2026-12-12)
- **Context**:
    - The defaults named `gemini-2.0-flash` and `text-embedding-004`, which Google has shut down.
    - With `AI_DEFAULT_PROVIDER=gemini`, the generic defaults sent OpenAI model ids to Gemini.
    - `gemini-embedding-2` returns 3072 dimensions by default, but the vector column is `vector(1536)`.
- **Decision**:
    - Default to `gemini-3.6-flash` for chat and `gemini-embedding-2` for embeddings, and request `outputDimensionality=1536`.
    - Normalise the vectors, and reject any vector of the wrong length.
    - When the provider is Gemini and no model is set explicitly, use the Gemini model settings.
- **Consequences**:
    - _Positive_: embeddings fit the existing column, so no migration is needed. A retired model is a one-variable change.
    - _Negative_: Google retires models on a schedule, so the defaults need checking against its deprecations page. Live calls are not verified in tests.

## ADR-031: Exact Cosine Search Without a Vector Index

- **Status**: Accepted (2026-12-12)
- **Context**:
    - The only vector index was `ivfflat … vector_l2_ops`, built on an empty table.
    - Retrieval orders by cosine distance, so PostgreSQL never used that index; this was confirmed with `EXPLAIN`.
    - An approximate index would filter by workspace and project only after the nearest-neighbour search, so a small tenant in a large table could get no results.
- **Decision**:
    - Drop the index (migration `20261212_0006`, reversible) and keep the exact scan.
    - When a project grows to tens of thousands of chunks, add `hnsw (embedding vector_cosine_ops)` together with pgvector iterative scans.
- **Consequences**:
    - _Positive_: results are correct for every tenant, and inserts are cheaper.
    - _Negative_: search cost grows linearly with a project's chunk count.

## ADR-032: Slim Runtime Image and a One-Shot Migration Step

- **Status**: Accepted (2026-12-12)
- **Context**:
    - The backend image ran as root with dev dependencies, and `uv run` was PID 1.
    - There was no `.dockerignore`, so host `node_modules` and `.env` files entered the build context.
    - Compose started the API and worker without running migrations first.
- **Decision**:
    - Use a multi-stage build that installs the locked runtime dependencies into `/opt/venv`, then a `python:3.12-slim` runtime as uid 1001.
    - Commands call `uvicorn`, `alembic` and `python -m kontexa.worker.main` directly.
    - Compose runs a `migrate` service that the API and worker wait for. Render runs migrations as the pre-deploy command.
- **Consequences**:
    - _Positive_: the image is smaller (466 MB to 343 MB) and runs non-root, and signals reach the server. The schema is always migrated before the app starts.
    - _Negative_: commands inside the container no longer go through uv, so anything that used `uv run` in the image had to change. Local development still uses uv.

## ADR-033: In-House Client Query Cache

- **Status**: Accepted (2026-12-12)
- **Context**:
    - Navigation was already client-side, but every page refetched its lists on each visit and showed skeletons again.
    - The app reads a handful of list endpoints and needs no server-state library features beyond caching.
- **Decision**:
    - Add a small module-level cache (`app/lib/query-cache.ts`) with a `useQuery` hook: stale-while-revalidate (30 s default), in-flight dedup, local writes that a late response cannot overwrite, prefix invalidation and refetch on focus.
    - Sidebar links prefetch their page's data on hover or focus. The cache is cleared on sign-out and when the session is lost.
    - No new dependency.
- **Consequences**:
    - _Positive_: revisiting a page renders at once; mutations update lists without a reload.
    - _Negative_: no garbage collection or retry policy; entries live until sign-out. Adopt a library such as TanStack Query if those become necessary.
