# Architecture

How Kontexa is built and how its parts talk to each other. Reasons behind the main choices are in
[DECISIONS.md](DECISIONS.md); feature status is in [PRD.md](PRD.md#feature-status).

## Overview

```mermaid
flowchart LR
    Browser["Browser<br/>Next.js client app"]
    subgraph Backend["Backend (one codebase)"]
        API["FastAPI API<br/>uvicorn"]
        Worker["Worker<br/>python -m kontexa.worker.main"]
    end
    PG[("PostgreSQL 16<br/>+ pgvector")]
    Redis[("Redis<br/>rate limits")]
    AI["AI provider<br/>Gemini / OpenAI / mock"]
    GH["GitHub API"]
    LIN["Linear API"]

    Browser -- "HTTPS, cookie + CSRF<br/>JSON and SSE" --> API
    API --> PG
    API --> Redis
    API --> AI
    API --> GH
    API --> LIN
    Worker -- "claims sync_jobs" --> PG
    Worker --> GH
    Worker --> AI
    GH -- "push webhook" --> API
```

| Part | Code | Runs as |
| :--- | :--- | :--- |
| Frontend | `frontend/` | Next.js 16 app. Every page is a client component that calls the API directly. |
| API | `backend/src/kontexa/` | FastAPI on uvicorn, port 8000. |
| Worker | `backend/src/kontexa/worker/` | Separate process from the same image; runs repository syncs. |
| Database | `backend/migrations/` | PostgreSQL 16 with `pgvector`. Holds all persistent state. |
| Redis | `core/security_middleware.py` | Rate-limit counters only. |

There is no message broker, no separate vector database and no server-side rendering of data.

## Backend layout

```text
backend/src/kontexa/
├── main.py           App factory: middleware, routers, exception handlers
├── api/              Route handlers (one file per area) and shared dependencies (deps.py)
├── services/         Business logic, one service per domain
├── schemas/          Pydantic request and response models
├── database/         SQLAlchemy models, async session, Redis client
├── core/             Settings, security helpers, logging, middleware, metrics, errors
├── ai/               AI gateway, providers, retries, prompt templates
├── chat/             Conversation context window and SSE event helpers
├── knowledge/        Text extraction, chunking, file validation, storage, hybrid retrieval
├── code/             Source parsing (Python AST, regex for JS/TS) and code chunking
├── connectors/       GitHub and Linear clients, token encryption, file filters
├── tools/            Tool registry and plan hashing
├── sandbox/          Temporary workspace for agent patches (syntax checks only)
└── worker/           Job polling, job handlers, retry and lease recovery
```

Route handlers parse input, check access through dependencies and call a service. Services own
the queries and the rules. The API is served under `/api/v1`; the same routers are also mounted
without the prefix for backward compatibility.

## Authentication and tenancy

- **Sessions**: `POST /api/v1/auth/login` sets an `HttpOnly` session cookie holding a random
  token. The database stores only its SHA-256 hash (`user_sessions`). Passwords are hashed with
  PBKDF2-HMAC-SHA256, 600,000 iterations.
- **Google and GitHub login**: `auth/{provider}/init` returns the provider URL and stores state,
  nonce and PKCE verifier in a signed, short-lived cookie. The frontend callback page posts the
  `code` back to `auth/{provider}/callback`. Google ID tokens are verified against Google's keys.
- **CSRF**: every state-changing request with a session needs `X-CSRF-Token`, an HMAC-signed token
  from `GET /auth/csrf`. A test fails if any such route lacks the check.
- **Workspaces**: users belong to workspaces with a role: `viewer` < `member` < `admin` <
  `owner`. Projects sit inside a workspace and group documents, repositories and tasks.
- **Isolation**: every tenant-owned row has a `workspace_id`. The `api/deps.py` dependencies
  resolve the caller's membership and required role before a handler runs, and every service
  query filters by workspace (and project where relevant). Cross-tenant requests are covered by
  integration tests.
- **Production cookies**: the frontend and API are on different origins, so cookies are
  `Secure; SameSite=None` in production.

## Request flow

1. The browser calls `${NEXT_PUBLIC_API_URL}/api/v1/...` through `frontend/src/app/lib/api.ts`,
   which sends cookies and attaches the CSRF token to writes.
2. Middleware adds a request id, security headers and rate limiting (per client IP, stricter for
   login, registration and OAuth).
3. Dependencies load the session user, check workspace membership and role, and verify CSRF.
4. The service runs its queries in one database session, committed at the end of the request.
5. Errors are returned as JSON with `detail`, `code` and `request_id`; the frontend shows the
   message and redirects to login on 401.

## Database

Alembic migrations in `backend/migrations/versions/` define the schema (one linear chain of six
revisions). The ORM has 25 tables:

| Area | Tables |
| :--- | :--- |
| Users and access | `users`, `user_sessions`, `workspaces`, `workspace_members`, `workspace_invitations`, `projects` |
| Chat | `conversations`, `messages`, `message_parts`, `memory_entries` |
| Knowledge | `documents`, `document_versions`, `document_chunks` (with `vector(1536)` embeddings) |
| Integrations | `integrations` (encrypted OAuth tokens), `repositories`, `sync_jobs` |
| Context graph | `context_nodes`, `context_edges` |
| Agent and tools | `tools`, `approvals`, `agent_runs` |
| AI accounting and audit | `ai_providers`, `ai_models`, `ai_usage`, `audit_logs` |

Every migration has a downgrade, and CI applies, rolls back and re-applies them on PostgreSQL.

## AI gateway

`ai/gateway.py` is the single entry point for completions, streaming and embeddings. It picks the
provider from `AI_DEFAULT_PROVIDER`, retries transient failures with backoff, enforces a prompt
size limit and records token usage in `ai_usage`.

| Provider | Use |
| :--- | :--- |
| `gemini` | Production default: `gemini-3.6-flash` for chat, `gemini-embedding-2` (1536 dimensions) for embeddings. |
| `openai` | Alternative provider over the same interface. |
| `mock` | Deterministic replies and embeddings for development and tests. Refused in production. |

Providers call the vendor HTTP APIs with `httpx`; no vendor SDK is installed.

## Chat

1. The frontend creates a conversation, then posts the user message to
   `conversations/{id}/messages/stream`.
2. The API saves the message, builds the context from recent messages (bounded by message count
   and characters), and streams tokens from the gateway as Server-Sent Events.
3. When the stream finishes, the assistant message and token usage are saved. If the user stops
   the reply, the user message stays saved and the partial reply is not.

Chat answers from the model and the conversation only. Answers that cite documents come from
Knowledge (below).

## Knowledge ingestion and retrieval

```mermaid
flowchart LR
    U["Upload or paste text"] --> V["Validate type and size"]
    V --> E["Extract text<br/>(Markdown, text, PDF, code, CSV, JSON, YAML)"]
    E --> H{"Same content hash<br/>already indexed?"}
    H -- yes --> D["Return existing document"]
    H -- no --> C["Chunk ~2000 chars<br/>with ~200 overlap"]
    C --> M["Embed chunks<br/>(AI gateway)"]
    M --> S[("document_chunks")]
```

- Ingestion runs inside the upload request; the `sync_jobs` row it writes is a record, not a
  queued job. Files are limited to 25 MB.
- **Retrieval** (`knowledge/hybrid.py`): the question is embedded, then a cosine-similarity search
  and a PostgreSQL full-text search run within the project. The two rankings are merged with
  Reciprocal Rank Fusion and normalised to 0–1.
- **Answering** (`services/rag.py`): chunks above `min_score` are passed to the model as clearly
  delimited, untrusted context with an instruction to cite them. The response lists the cited
  chunks so the UI can open the exact passage. If nothing matches, the answer is marked as not
  grounded.

## GitHub and Linear

- **Connecting**: a workspace admin starts OAuth from Connections. The provider redirects to the
  frontend callback page, which posts `code` and the signed `state` to the API. Tokens are
  encrypted with AES-256-GCM (`CONNECTOR_ENCRYPTION_KEY`) before they are stored.
- **Repositories**: linking a GitHub repository to a project and pressing Sync queues a
  `github_repo_sync` job. The worker downloads the files, skips ignored and binary files, parses
  code into symbols and chunks, embeds them and removes chunks for deleted files. Syncs are
  incremental.
- **Webhook**: `POST /api/v1/webhooks/github` checks the `X-Hub-Signature-256` HMAC; a push to
  the default branch queues a sync.
- **Code search and Q&A**: `code/search` and `code/query` retrieve indexed code chunks and answer
  with file and line citations. Developer workflows (explain code or architecture, investigate a
  bug, suggest tests, review a diff) reuse the same retrieval with task-specific prompts.
- **Context graph**: `context-graph/sync-linear-github` reads Linear issues and links each one to
  the GitHub pull request on its branch. Nodes and edges are stored per workspace and can be
  queried and browsed.

## Agent tasks and approvals

```mermaid
sequenceDiagram
    actor Dev as Developer
    participant API
    participant AI as AI gateway
    participant GH as GitHub
    Dev->>API: POST tasks/plan (goal)
    API->>AI: plan files to change
    API-->>Dev: plan + plan_hash
    Dev->>API: POST tasks/{id}/approve (plan_hash)
    API->>AI: new contents for planned files
    API->>API: diffs + Python/JSON syntax checks
    API-->>Dev: patch and check results
    Dev->>API: POST pull-requests/create-draft
    API->>GH: branch, commit, draft PR
```

- The plan hash binds the approval to exactly what the developer saw; any change to the plan
  invalidates it. Task state is stored in `agent_runs`.
- Patches touch only the planned files, inside a temporary directory with path-traversal checks.
  Test commands are never executed on the server.
- The tool registry (`tools/`) classifies tools by risk; write tools need an approval before they
  run, and executions are written to `audit_logs`.

## Background worker

- Polls `sync_jobs` every 2 seconds when idle and claims one due job with
  `FOR UPDATE SKIP LOCKED`, so several workers can run safely.
- Failed jobs are retried with exponential backoff and jitter (2 s base, 300 s cap) and
  dead-lettered after three attempts; the repository is then marked `error`.
- A job left `running` for more than 10 minutes (for example after a crash) is reset to
  `pending`.
- On SIGTERM the worker finishes its current job and exits.

## API surface

The interactive OpenAPI documentation is served at `/docs` on the API. Main route groups, all
under `/api/v1`:

| Group | Paths |
| :--- | :--- |
| Health | `/live`, `/ready`, `/health` (also at the root, with `/worker/health` and `/metrics`) |
| Auth | `/auth/register`, `/auth/login`, `/auth/logout`, `/auth/me`, `/auth/csrf`, `/auth/{google,github}/{init,callback}` |
| Workspaces | `/workspaces`, `/workspaces/{ws}`, `/workspaces/{ws}/members`, `/workspaces/{ws}/projects` |
| Chat | `/workspaces/{ws}/conversations`, `.../{id}/messages`, `.../{id}/messages/stream` |
| Knowledge | `/workspaces/{ws}/projects/{p}/documents` (list, create, upload, chunks, delete), `.../rag/retrieve`, `.../rag/query` |
| Connectors | `/workspaces/{ws}/connectors`, `.../{provider}/oauth/{init,callback}`, `.../{provider}/repositories`, `.../repositories/link` |
| Repositories | `/workspaces/{ws}/projects/{p}/repositories`, `.../{id}/sync`, `.../{id}/jobs` |
| Code and workflows | `.../projects/{p}/code/{search,query}`, `.../projects/{p}/workflows/*` |
| Agent | `.../projects/{p}/tasks`, `.../tasks/plan`, `.../tasks/{id}/approve`, `.../tools`, `.../tools/approvals`, `.../pull-requests/*` |
| Context graph | `/workspaces/{ws}/context-graph/{nodes,query,sync-linear-github}` |
| Privacy | `/workspaces/{ws}/privacy/export`, `/workspaces/{ws}/privacy/purge` |
| AI | `/ai/models`, `/ai/health`, `/ai/completions`, `/ai/embeddings`, `/ai/templates` |
| Webhooks | `/webhooks/github` |

## Frontend

```text
frontend/src/
├── app/
│   ├── page.tsx, login/, register/   Public pages
│   ├── auth/*/callback               OAuth login callbacks
│   ├── (app)/                        Signed-in pages: chat, knowledge, connectors, settings,
│   │                                 code, tasks, pull-requests, workflows, context-graph, tools
│   └── lib/                          API client, domain clients, query cache, Markdown, SSE parser
├── components/                       App shell, command menu, brand/ (logo), feature components,
│                                     ui/ primitives
└── tests/                            node:test unit tests
```

- `(app)/layout.tsx` wraps signed-in pages in `WorkspaceProvider` (session, workspaces, projects,
  role) and `AppShell` (sidebar, switchers, Ctrl/Cmd+K command menu).
- Navigation is client-side; list data is cached in memory and refreshed in the background.
- Model output and documents are rendered by an HTML-free Markdown renderer.

## Observability

- Logs are plain text with a request id on every line; tokens, keys and passwords are redacted.
- `/metrics` exposes per-process Prometheus counters for background jobs.
- `/ready` checks PostgreSQL and Redis and is the platform health check.
