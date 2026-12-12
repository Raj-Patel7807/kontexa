# Technical Decisions

The decisions that shape Kontexa, with the reason for each and what it costs. Numbers are stable;
a decision that replaces another says so.

## 1. One FastAPI modular monolith

- **Decision**: All backend domains (auth, workspaces, chat, knowledge, connectors, code, agent)
  live in one FastAPI application under `backend/src/kontexa/`. A second process, the worker,
  runs from the same codebase.
- **Reason**: One database transaction boundary, one migration history and one deployable. The
  project has no scaling need that would justify network calls between services.
- **Alternatives**: Microservices, rejected for the operational cost.
- **Consequences**: Module boundaries are kept by convention: route handlers stay thin and
  business logic lives in `services/`.

## 2. PostgreSQL with pgvector for everything persistent

- **Decision**: PostgreSQL 16 stores relational data and embeddings (`pgvector`). Alembic
  migrations in `backend/migrations/` are the only source of truth for the schema.
  `infrastructure/database/schema.sql` is a bootstrap reference that a test keeps in step with
  the models.
- **Reason**: Chunks and their documents change in one transaction, and there is one backup.
- **Alternatives**: A separate vector database (Pinecone, Qdrant), rejected to avoid keeping two
  stores in sync.
- **Consequences**: Vector search performance depends on PostgreSQL (see decision 14).

## 3. Redis only for rate-limit counters

- **Decision**: Redis holds rate-limit counters. Sessions, jobs and all other state are in
  PostgreSQL. When Redis is unreachable, rate limiting falls back to per-process memory.
- **Reason**: Redis can be flushed or lost without losing data.
- **Consequences**: `/ready` still reports Redis, so a production deployment needs it.

## 4. Provider-independent AI gateway

- **Decision**: Every completion, stream and embedding goes through `ai/gateway.py`. Providers
  (`mock`, `openai`, `gemini`) implement one interface and call their HTTP APIs with `httpx`; no
  vendor SDK is used.
- **Reason**: Models can change through configuration, and tests run against a deterministic mock.
- **Consequences**: The gateway normalises streaming and token usage across providers. Production
  refuses the mock provider.

## 5. Gemini defaults with 1536-dimension embeddings

- **Decision**: Chat uses `gemini-3.6-flash`; embeddings use `gemini-embedding-2` requested at
  1536 dimensions to match the `vector(1536)` column.
- **Reason**: The earlier model ids had been shut down, and the vector column size is fixed by
  the schema.
- **Consequences**: Changing the embedding model requires the same dimension or a migration and
  re-indexing.

## 6. HttpOnly cookie sessions stored in PostgreSQL

- **Decision**: Login issues a random 256-bit token in an `HttpOnly` cookie; only its SHA-256 hash
  is stored in `user_sessions`. Passwords use PBKDF2-HMAC-SHA256 with 600,000 iterations.
- **Reason**: Tokens cannot be read by JavaScript, and sessions can be revoked at once.
- **Alternatives**: Stateless JWTs, rejected because they cannot be revoked before they expire.
- **Consequences**: The frontend and API are on different origins in production, so the cookie is
  `Secure; SameSite=None` and CSRF tokens are required (decision 7).

## 7. CSRF tokens on every session write, enforced by a test

- **Decision**: Every session-authenticated POST/PUT/PATCH/DELETE route depends on
  `require_csrf` (HMAC-signed token in `X-CSRF-Token`). `test_csrf_coverage.py` walks all routes
  and fails if one is missing it; register, login, OAuth callbacks and the signed GitHub webhook
  are listed exceptions.
- **Reason**: With `SameSite=None` the token is the only CSRF defence, and routes added one by one
  had been missed.

## 8. OAuth state in a signed HttpOnly cookie

- **Decision**: OAuth `init` stores state, nonce and PKCE verifier in an HMAC-signed, 10-minute
  cookie; `callback` reads and clears it. Google ID tokens are verified against Google's JWKS.
  Connector OAuth signs its `state` the same way.
- **Reason**: The browser previously supplied both the state and its expected value.

## 9. Canned integration responses only in tests

- **Decision**: Connectors and OAuth return fake data only when `APP_ENV=test`. Elsewhere a missing
  provider configuration returns `503 CONNECTOR_NOT_CONFIGURED`.
- **Reason**: The UI must never show fabricated data as real.
- **Consequences**: Using connectors locally requires real OAuth apps.

## 10. Server-Sent Events for streaming

- **Decision**: Chat replies stream over `text/event-stream` from a POST endpoint; the frontend
  parses the stream with a small incremental parser.
- **Reason**: Plain HTTP that carries the session cookie; the conversation is one-directional per
  reply.
- **Alternatives**: WebSockets, rejected as unnecessary for request/response streaming.

## 11. Hybrid retrieval with Reciprocal Rank Fusion

- **Decision**: Retrieval combines pgvector cosine similarity with PostgreSQL full-text search
  (`to_tsvector` / `ts_rank`) and merges the rankings with RRF (k = 60). Fused scores are
  normalised to 0–1 so the default `min_score` threshold is meaningful.
- **Reason**: Vector search misses exact identifiers; keyword search misses paraphrases.
- **Consequences**: There is no semantic-similarity floor, so an unrelated question can still
  cite the nearest chunk.

## 12. Database-backed job queue

- **Decision**: The API inserts `pending` rows into `sync_jobs`; the worker claims them with
  `SELECT … FOR UPDATE SKIP LOCKED`, retries with exponential backoff (`run_after`), dead-letters
  after three attempts and requeues jobs whose 10-minute lease expired.
- **Reason**: Durable and transactional with no extra infrastructure; several workers are safe.
- **Alternatives**: Celery or a Redis queue, rejected as extra moving parts.
- **Consequences**: The worker polls (2 s when idle).

## 13. Human-approved agent changes that are never executed

- **Decision**: An agent task produces a plan bound to `plan_hash = SHA-256(canonical plan)`.
  Approval must quote the same hash. On approval the agent writes new file contents for the
  planned files only, builds unified diffs and syntax-checks Python and JSON by parsing them. Test
  commands are reported as not run. A draft pull request is opened only on request; nothing is
  merged.
- **Reason**: Running a repository's tests on the API host would execute untrusted code with the
  server's network and secrets, and the deployment has no container sandbox.
- **Consequences**: There is no pre-PR test signal; the repository's own CI runs the tests on the
  draft PR.

## 14. Exact cosine search without a vector index

- **Decision**: The unused `ivfflat` index was dropped (migration `20261212_0006`); searches scan
  one project's chunks exactly.
- **Reason**: Retrieval orders by cosine distance, which the L2 index never served, and an
  approximate index filters by tenant only after the nearest-neighbour step.
- **Consequences**: Cost grows linearly with a project's chunks. Add an HNSW cosine index with
  iterative scans when a project reaches tens of thousands of chunks.

## 15. Next.js client app with one API client

- **Decision**: Keep Next.js 16 (App Router) with client components. Signed-in pages share one
  layout that loads the session, workspace and project once. `src/app/lib/api.ts` is the only
  place that calls `fetch`: it adds the API base URL, cookies and CSRF, and turns errors into
  `ApiError`.
- **Reason**: The app already built and deployed on Vercel; a move to Vite would change routing
  and hosting for no user-facing gain.
- **Consequences**: `NEXT_PUBLIC_API_URL` is fixed at build time.

## 16. In-house client query cache

- **Decision**: A small module (`app/lib/query-cache.ts`, `use-query.ts`) caches list reads with
  stale-while-revalidate, request de-duplication and refetch on focus. Sidebar links prefetch on
  hover. The cache is cleared on sign-out.
- **Reason**: Revisiting a page should not refetch and show skeletons; the app needs no more
  than this.
- **Alternatives**: TanStack Query, worth adopting if retries or garbage collection are needed.

## 17. Markdown rendered without HTML

- **Decision**: A small parser turns Markdown into React elements; raw HTML is shown as text and
  links are limited to http(s) and mailto.
- **Reason**: Model output and documents are untrusted; this avoids an HTML sanitizer.
- **Consequences**: Only common Markdown is supported (no nested lists or footnotes).

## 18. Tests never read the local `.env`

- **Decision**: `KONTEXA_ENV_FILE` sets the dotenv path; the test suite sets it to empty. Frontend
  unit tests run on Node's built-in test runner with no extra dependency.
- **Reason**: A developer's `.env` with real keys must not change test results or make network
  calls.

## 19. Slim runtime image and a one-shot migration step

- **Decision**: The backend image installs locked runtime dependencies in a builder stage and
  runs on `python:3.12-slim` as uid 1001, with uvicorn as PID 1. Compose runs a `migrate` service
  before the API and worker; Render runs `alembic upgrade head` as the pre-deploy command.
- **Reason**: A smaller non-root image, and the schema is always migrated before the app starts.
