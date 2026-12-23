# Technical Decisions

The decisions that shape Kontexa, with the reason for each and what it costs. Numbers are stable;
a decision that replaces another says so.

## 1. One FastAPI modular monolith

- **Decision**: All backend domains live in one application under `backend/src/kontexa/`, one package
  per domain. A second process, the worker, runs from the same codebase.
- **Reason**: One transaction boundary, one migration history and one deployable. The project has no
  scaling need that would justify network calls between services.
- **Alternatives**: Microservices, rejected for the operational cost.
- **Consequences**: Module boundaries are kept by convention: handlers stay thin, and `codeintel`
  stays free of database and network access.

## 2. PostgreSQL with pgvector for everything persistent

- **Decision**: PostgreSQL 16 stores relational data, embeddings (`pgvector`), full-text vectors, the
  job queue and the event stream. Alembic migrations are the only source of truth for the schema.
- **Reason**: A file, its symbols and its chunks change in one transaction, and there is one backup.
- **Alternatives**: A separate vector database, rejected to avoid keeping two stores in sync.
- **Consequences**: Search performance depends on PostgreSQL (see decision 14).

## 3. Redis holds only disposable data

- **Decision**: Redis holds rate-limit counters and cached searches. When it is unreachable, rate
  limits fall back to process memory and searches run uncached.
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

- **Decision**: GitHub sign-in stores state and the PKCE verifier in an HMAC-signed, 10-minute cookie
  that the callback reads and clears. Connecting repositories is a second consent whose signed state
  names the workspace and user.
- **Reason**: The callback can verify that the same browser started the flow. Signing in must not
  grant access to private code.

## 9. No invented results outside tests

- **Decision**: Without an AI provider, AI features fail with `AI_NOT_CONFIGURED`; without GitHub
  settings, connecting answers that it is not configured. Fake GitHub and scripted models exist only
  in the test suite.
- **Reason**: The interface must never present made-up data as real.
- **Consequences**: Trying the AI features locally needs a provider key.

## 10. Server-Sent Events for streaming and live updates

- **Decision**: Chat streams from a POST endpoint; workspace events stream from a GET endpoint that
  reads the `events` table and resumes from `Last-Event-ID`.
- **Reason**: Plain HTTP that carries the session cookie and works with several API instances,
  because the database is the hand-over point between worker and API.
- **Alternatives**: WebSockets, unnecessary for one-directional data. Redis pub/sub, rejected because
  missed messages cannot be replayed.
- **Consequences**: Each open stream polls every 1.5 seconds.

## 11. Hybrid retrieval with rank fusion and feature reranking

- **Decision**: Vector, full-text and exact symbol/path rankings are merged with weighted Reciprocal
  Rank Fusion. Call-graph neighbours are added as context. A reranker built from simple features
  orders the result.
- **Reason**: Vector search misses exact identifiers, keyword search misses paraphrases, and the
  scores of the two are not comparable while ranks are.
- **Alternatives**: A model as reranker, rejected for its added latency and cost on every search.
- **Consequences**: The result for a query is reproducible and can be tested.

## 12. Database-backed job queue

- **Decision**: Jobs are rows claimed with `FOR UPDATE SKIP LOCKED` under a 60-second lease that a
  heartbeat renews. Deduplication applies to queued jobs only, and jobs with the same key never run
  in parallel.
- **Reason**: A job is created in the same transaction as the change that needs it, with no extra
  infrastructure. A running sync may have read the old commit, so a new push must still queue one.
- **Alternatives**: Celery or a Redis queue, rejected as extra moving parts; threads in the API,
  rejected because work would be lost on every restart.
- **Consequences**: Workers poll once per second when idle, and handlers must be repeatable.

## 13. Superseded by decision 21

Earlier versions never executed changes proposed by the agent, because there was no sandbox.

## 14. Exact cosine search without a vector index

- **Decision**: Searches scan the chunks of one repository exactly.
- **Reason**: An approximate index filters by repository only after the nearest-neighbour step, which
  loses results, and one repository is small enough to scan.
- **Consequences**: Cost grows with the size of a repository, which `INDEX_MAX_FILES` bounds. Add an
  HNSW index with iterative scans before raising that limit substantially.

## 15. Next.js client app with one API client

- **Decision**: Keep Next.js 16 (App Router) with client components. `src/lib/api.ts` is the only
  place that calls `fetch`.
- **Reason**: Routing, layouts and deployment already work. A move to Vite would change hosting and
  routing without a benefit for users: all data sits behind a login, so neither server rendering nor
  its absence matters.
- **Consequences**: `NEXT_PUBLIC_API_URL` is fixed at build time.

## 16. TanStack Query for server state

- **Decision**: TanStack Query caches server data; live events invalidate it. It replaced an
  in-house cache.
- **Reason**: Polling, invalidation and mutations are central now, and that is what the library does.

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

## 20. Tree-sitter for code analysis

- **Decision**: One parser driven by per-language tables of node types handles every language.
- **Reason**: It tolerates syntax errors, and a new language is a table entry instead of a parser.
- **Alternatives**: Language servers, rejected because they need each project's toolchain and
  dependencies installed.
- **Consequences**: References are resolved by name and import, not by types. Names that are too
  common stay unresolved instead of being guessed.

## 21. Agent changes run only in a locked-down container

- **Decision**: Plans and patches are approved separately, each bound to its hash. Tests run only with
  `SANDBOX_MODE=docker`, in containers without network, capabilities, credentials or host mounts. The
  source is copied into a volume.
- **Reason**: Repository code and generated code are untrusted, and an untested patch is of little
  use. Copying instead of mounting keeps the host out of reach and works with remote Docker daemons.
- **Alternatives**: A plain subprocess, rejected because it would expose the worker's secrets.
- **Consequences**: The worker needs a Docker daemon, which not every platform offers. Without one,
  patches are marked as not tested. Install commands do have network access.

## 22. Old product data is parked, not dropped

- **Decision**: Migration `20261220_0007` moves the tables of the earlier product to the schema
  `legacy` and creates the new ones. Accounts, workspaces and members are kept.
- **Reason**: The move is instant and reversible, and nobody's data disappears during a deploy.
- **Consequences**: An operator drops the schema when the data is no longer needed. GitHub has to be
  connected again, because the stored tokens belonged to a different consent.

## 23. Index runs are tracked on the repository row

- **Decision**: The state and progress of the current index run live in `repositories.index_status`
  and `repositories.index_progress`. A stop request is a status change that the worker reads back at
  each checkpoint.
- **Reason**: Progress has to survive reloads and reconnects and be cheap to read in lists. A
  repository has at most one run that matters, and checking a status needs no signalling between
  processes.
- **Alternatives**: A separate runs table, rejected because nothing reads run history; cancelling
  through Redis or the job row only, rejected because the interface reads the repository.
- **Consequences**: A stop takes effect at the next checkpoint, normally within a second, but a
  single slow provider call is not interrupted. Progress events are throttled to one per second.

## 24. Change detection by git blob id

- **Decision**: The indexer lists files with `git ls-files --stage` and stores the blob id as the
  file's content hash.
- **Reason**: Git already knows which files changed, so a sync reads only those files instead of
  hashing the whole checkout.
- **Consequences**: The first sync after upgrading re-parses every file once, because the stored
  hashes were computed differently. Embeddings are reused, as they are keyed by chunk content.

## 25. Optional worker inside the API process

- **Decision**: `WORKER_EMBEDDED=true` starts the job worker in the API's lifespan.
- **Reason**: Some hosting plans have no background workers, and without a worker every job waits
  forever. Workers report a heartbeat so this situation is visible in `/worker/health` and in the
  interface.
- **Consequences**: Jobs compete with requests for the same CPU and memory, and a deploy restarts
  both. A separate worker service remains the recommended setup.
