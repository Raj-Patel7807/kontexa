# Architecture

How Kontexa is built and how its parts work together. The reasons behind the main choices are in
[DECISIONS.md](DECISIONS.md); operations are in [DEPLOYMENT.md](DEPLOYMENT.md).

## Processes

| Process | Runs | Responsibility |
| :--- | :--- | :--- |
| Frontend | `frontend/`, Next.js | Client-rendered app that calls the API directly |
| API | `uvicorn kontexa.main:app` | JSON endpoints, chat streaming, live events, webhooks |
| Worker | `python -m kontexa.worker.main` | Indexing, analyses, agent tasks |
| PostgreSQL 16 + pgvector | | All persistent state: data, vectors, job queue, events |
| Redis | | Rate-limit counters and cached searches; safe to lose |

API and worker share one codebase and image. Both are stateless, so each can run several instances.

## Backend packages

```text
backend/src/kontexa/
├── main.py         Application factory: middleware, routers, error handlers
├── api/            Route handlers and dependencies (session, workspace role, CSRF)
├── schemas/        Request and response models shared by handlers
├── services/       Accounts, GitHub sign-in, workspaces and members
├── github/         GitHub REST client, workspace connection, webhook handling
├── repositories/   Connecting, git checkouts, indexer, file and symbol queries
├── codeintel/      Language grammars, parser, chunker, reference graph, file filters
├── retrieval/      Hybrid search and citation checks
├── ai/             Gateway, providers, retries, structured output
├── agent/          Read-only repository tools and the exploration loop
├── chat/           Conversations and grounded answers
├── analysis/       Explain, bugs, tests, review, investigation, static rules
├── tasks/          State machine, planner, executor, publisher
├── sandbox/        Test command detection and locked-down containers
├── worker/         Job queue, handlers, worker process
├── database/       Models, sessions, Redis client
└── core/           Settings, security, logging, metrics, events, errors
```

Handlers check access and translate between HTTP and domain packages; rules and queries live in the
domain packages. `codeintel` has no database or network access, which keeps it easy to test.

## Data model

Every row that belongs to a tenant carries a `workspace_id` or hangs off a row that does.

| Area | Tables |
| :--- | :--- |
| Access | `users`, `user_sessions`, `workspaces`, `workspace_members`, `github_connections` |
| Code index | `repositories`, `repository_files`, `code_symbols`, `code_edges`, `code_chunks` |
| Chat | `conversations`, `messages`, `project_memories` |
| Analyses | `analysis_runs`, `analysis_findings` |
| Agent tasks | `tasks`, `task_plans`, `task_approvals`, `task_executions` |
| Platform | `jobs`, `events`, `webhook_deliveries`, `ai_usage`, `audit_logs` |

`code_chunks` holds both search representations: a `vector(1536)` embedding and a full-text vector.
Deleting a repository removes its index, conversations, analyses and tasks.

Databases created by earlier versions keep their old product tables in the schema `legacy`; nothing
reads them. See [DEPLOYMENT.md](DEPLOYMENT.md#upgrading-from-the-earlier-product).

## Authentication and authorization

- Sign-in by email and password or GitHub. The session is a random token in an `HttpOnly` cookie;
  the database stores only its hash.
- Every state-changing request needs an HMAC-signed `X-CSRF-Token`; a test fails if a route lacks
  the check.
- A dependency resolves the caller's role before the handler runs, and lookups filter by workspace,
  so another tenant's id answers 404.

| Role | May |
| :--- | :--- |
| viewer | Read everything in the workspace |
| member | Connect and sync repositories, chat, run analyses, create tasks, ask for a new plan |
| admin | Approve plans, publish patches and reviews, manage repository settings, GitHub and members |
| owner | Everything, including deleting the workspace |

Repository access uses a separate GitHub OAuth consent per workspace. The token is encrypted with
AES-256-GCM and handed to git through its environment, never through arguments or a config file.

## Jobs

```mermaid
sequenceDiagram
    participant API
    participant PG as PostgreSQL
    participant W as Worker
    API->>PG: change + job in one transaction
    W->>PG: claim (FOR UPDATE SKIP LOCKED), 60 s lease
    loop while running
        W->>PG: renew lease
        W->>PG: append events
    end
    W->>PG: result, or retry with backoff
    API->>PG: read new events
    API-->>API: stream them to browsers (SSE)
```

- Job kinds: `index`, `analysis`, `investigate`, `task.plan`, `task.execute`, `task.publish`.
- If a worker dies, its lease expires and another worker takes the job. Handlers can be repeated.
- Jobs with the same deduplication key are queued once and never run in parallel, so ten pushes in a
  row cause one or two syncs of a repository.
- Transient errors are retried with exponential backoff, at most three attempts. Permanent errors
  are shown to the user at once.

Progress is written to `events`. The browser keeps one `EventSource` per workspace and
refreshes the affected queries when an event arrives; `Last-Event-ID` closes gaps after a reconnect.

## Indexing

`repositories/indexer.py` brings the index up to date with the head of the selected branch:

1. Fetch the latest commit without history into a temporary directory.
2. Collect indexable text files, up to the configured limits.
3. Compare content hashes with `repository_files`; parse and chunk only new and changed files.
4. `codeintel/parser.py` walks the Tree-sitter syntax tree and returns symbols with signature,
   documentation and line range, plus raw references: calls, imports and base classes.
5. `codeintel/graph.py` resolves references to targets. Same-file and imported definitions win over
   others with the same name; names with too many candidates are left unresolved.
6. Files, symbols, edges and chunks are committed together.
7. Chunks without a vector are embedded and committed batch by batch. A provider failure leaves a
   warning on the repository and does not fail the sync.

## Retrieval

```mermaid
flowchart LR
    Q[Question] --> V[Vector similarity]
    Q --> L[Full-text]
    Q --> E[Symbols and paths<br/>named in the question]
    V & L & E --> F[Weighted RRF]
    F --> G[Add call-graph<br/>neighbours]
    G --> R[Rerank]
    R --> D[Drop overlaps]
    D --> X[Excerpts with reasons]
```

All legs are restricted to one repository. Without a working embedding provider, the search
continues on the other legs and reports itself as degraded. Results are cached in Redis under a key
that includes the repository's index version, so a sync invalidates them.

`retrieval/grounding.py` checks every citation of an answer against the indexed files. Citations to
unknown files or lines are shown as unverified.

## AI gateway

`ai/gateway.py` is the only way to a model, for text, streams and embeddings. It retries transient
failures, limits the prompt size and records tokens per workspace and feature in `ai_usage`.
`ai/structured.py` builds on it to return JSON that validates against a Pydantic model, with one
repair attempt.

A provider implements the interface in `ai/interfaces.py`; `gemini` and `openai` exist, the latter
for any compatible endpoint. `mock` serves development without keys: it produces word-hash vectors,
and refuses structured output instead of inventing results.

## Analyses

| Kind | Input | Method |
| :--- | :--- | :--- |
| Explain | File or symbol | Source plus its dependencies and callers |
| Bugs | File or symbol | Static rules and model findings, merged |
| Tests | File or symbol | Existing tests as style reference; output must parse |
| Review | Pull request, commit or diff | Static rules on added lines, then the model with surrounding code |
| Investigate | One finding | Bounded exploration with read-only tools, then a verdict |

Findings must point to existing lines and, in a review, to lines of the diff. Low-confidence findings
are dropped. With `auto_review` enabled, pull request webhooks start reviews.

## Agent tasks

`tasks/state.py` defines the states (diagram in the [README](../README.md#agent-tasks)) and changes
them with a conditional update, so two requests cannot act on the same state.

1. **Plan**: the explorer reads the repository with read-only tools (search, read, list, symbols and references),
   then writes steps, files, risks and acceptance criteria. The plan records its base commit.
2. **Approve**: an admin approves the plan's hash.
3. **Execute**: a temporary checkout of the base commit. Each step returns search-and-replace edits
   that must match exactly once, limited to files in the plan.
4. **Test**: install and test commands come from the repository settings or are detected. Failures
   go back to the model, at most three times.
5. **Verify**: syntax of changed files, a secret scan and the acceptance criteria.
6. **Publish**: an admin approves the patch's hash. A draft pull request is opened on a new branch.

### Test sandbox

Repository code never runs in the worker process. With `SANDBOX_MODE=docker`, the source is copied
into a throwaway volume and each command runs in a container that has:

- an unprivileged user, no capabilities, no privilege escalation and a read-only root filesystem;
- limits on memory, CPU, processes and time;
- network access only for dependency installation, and none while tests run;
- no host mounts, credentials or environment of the worker.

`SANDBOX_RUNTIME` selects a stronger runtime such as gVisor. With `SANDBOX_MODE=disabled`, the task
continues and the patch is marked as not tested.

## API

Everything is under `/api/v1`; `/docs` on a running server lists every endpoint.

| Group | Paths |
| :--- | :--- |
| Auth | `/auth/{register,login,logout,me,csrf}`, `/auth/github/{init,callback}` |
| Workspaces | `/workspaces`, `/workspaces/{ws}`, `.../members`, `.../overview`, `.../usage`, `.../events` |
| GitHub | `/workspaces/{ws}/github`, `.../github/{authorize,callback}`, `/webhooks/github` |
| Repositories | `/workspaces/{ws}/repositories`, `.../{id}`, `.../{id}/{sync,files,file,symbols,search,branches,commits,pulls,issues,memories}` |
| Chat | `.../repositories/{id}/{chat,conversations}` |
| Analyses | `.../repositories/{id}/analyses`, `.../findings/{id}`, `.../findings/{id}/investigate` |
| Tasks | `/workspaces/{ws}/tasks`, `.../{id}/{approve-plan,request-changes,retry,cancel,publish}` |
| Health | `/live`, `/ready`, `/health` (also at the root), and at the root `/worker/health`, `/metrics` |

Errors have the shape `{"detail", "code", "request_id"}`.

## Frontend

```text
frontend/src/
├── app/            Routes: (auth) sign-in, (app)/(main) workspace pages,
│                   (app)/repositories/[id] repository studio
├── components/     ui/ primitives, shell/, studio/, analysis/, tasks/, settings/, auth/
├── lib/            API client, SSE reader, query hooks, types, Markdown and diff parsers
└── tests/          Unit tests for lib/
```

- `lib/api.ts` is the only place that calls `fetch`: base URL, cookies, CSRF token, typed errors.
- TanStack Query holds server state; live events invalidate it.
- Model output is rendered by a Markdown renderer that produces no raw HTML.

## Observability

- Log lines carry the request id that is also returned as `x-request-id`. Tokens, keys and
  passwords are redacted.
- `/worker/health` reports due and running jobs and how long the oldest one has waited.
- `/metrics` exposes Prometheus counters of the API process.
- `audit_logs` records approvals, publishing and changes to connections and repositories.
