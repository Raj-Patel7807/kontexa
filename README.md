<div align="center">

<img src="docs/images/logo.svg" alt="Kontexa logo" width="72" height="72">

# Kontexa

**Understand a codebase, review it, and change it with an agent that asks first.**

![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![Next.js 16](https://img.shields.io/badge/next.js-16-black)
![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-green)

</div>

![Repository explorer with the file tree, highlighted source and symbol outline](docs/images/explorer.png)

## What Kontexa is

Kontexa is an AI-powered software development platform. You connect a GitHub repository; Kontexa
parses it into symbols and a call graph, makes it searchable, and builds its AI features on that
index:

- Answers point to files and line ranges that are checked against the indexed code.
- Findings, explanations and tests use the code around them, not only the pasted snippet.
- A coding agent plans a change, waits for approval, edits an isolated checkout, runs the tests in
  a container and opens a draft pull request.

### The problem

Reading unfamiliar code takes longer than changing it. General chat assistants see only what is
pasted into them, give no way to check their claims, and coding agents often act before anyone has
agreed to the plan. Kontexa works from the whole repository, shows its evidence, and puts a person
in front of every write.

## Features

| Area | What it does |
| :--- | :--- |
| **Repositories** | Connect public repositories by name, or private ones through GitHub OAuth. Incremental sync on demand or on push webhooks, with live progress and stop and resume. Browse files, symbols, callers and callees, branches, commits, pull requests and issues. |
| **Code search** | Hybrid search: vector similarity, PostgreSQL full-text, exact symbol and path matches, and call-graph neighbours. |
| **Chat** | Ask about the whole repository or one file. Streamed answers with citations; a citation that does not match the index is marked unverified. |
| **Explain** | Explanation of a file or symbol with its key parts and dependencies. |
| **Bugs** | Deterministic rules and model findings with severity, confidence, suggested fix and an "Investigate" step that gathers more evidence. |
| **Tests** | Generated unit tests in the repository's own framework and style, checked for syntax. |
| **Review** | Review of a pull request, commit or pasted diff. Can be posted to GitHub, and can run automatically on pull requests. |
| **Agent tasks** | Plan → approval → isolated execution → tests → bounded repair → verification → draft pull request. |
| **Workspaces** | Roles (viewer, member, admin, owner), strict tenant isolation, live activity, AI token usage. |

## Screenshots

The chat, review and task pictures show sample answers from a scripted model on a small demo
repository. The explorer above shows [`pallets/itsdangerous`](https://github.com/pallets/itsdangerous).

| Repository chat | Code review |
| :---: | :---: |
| ![Chat answer with cited code](docs/images/chat.png) | ![Review findings next to the diff](docs/images/review.png) |
| **Agent task** | **Sign-in** |
| ![Agent task with plan, test runs and patch](docs/images/task.png) | ![Sign-in page](docs/images/login.png) |

## Architecture

```mermaid
flowchart LR
    Browser["Browser<br/>Next.js app"]
    API["API<br/>FastAPI"]
    Worker["Worker<br/>same codebase"]
    PG[("PostgreSQL 16 + pgvector<br/>data, vectors, job queue, events")]
    Redis[("Redis<br/>rate limits, search cache")]
    AI["Gemini / OpenAI-compatible"]
    GH["GitHub"]
    Box["Test containers<br/>(optional)"]

    Browser -- "JSON + SSE" --> API
    GH -- webhooks --> API
    API --> PG & Redis & AI & GH
    Worker --> PG & AI & GH
    Worker --> Box
```

The API answers requests and streams; everything slow (indexing, analyses, agent tasks) is a job in
PostgreSQL that a worker claims. Jobs survive restarts, and several workers can run side by side.
Details are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), the reasons in
[docs/DECISIONS.md](docs/DECISIONS.md).

| Layer | Technology |
| :--- | :--- |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4, TanStack Query, highlight.js |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2 (async), Pydantic 2, Alembic |
| Code analysis | Tree-sitter |
| Data | PostgreSQL 16 with pgvector and full-text search, Redis |
| AI | Gemini or any OpenAI-compatible API, called over HTTP without vendor SDKs |
| Tooling | uv, Ruff, mypy, pytest, ESLint, Docker, GitHub Actions |

## How it works

### Indexing

1. The worker fetches the branch's latest commit into a temporary checkout, without history.
2. Files are listed with their git blob ids and filtered (ignored folders, binaries, generated and
   oversized files). Only files whose blob id differs from the index are read and processed.
3. Tree-sitter extracts symbols, calls, imports and base classes. Code is split along symbol
   boundaries, other text in overlapping windows.
4. References are resolved to edges between symbols and files, and the changes replace the old
   index in one transaction. The code is now searchable by keyword.
5. New chunks are embedded in provider-sized batches, a few requests at a time. Rate limits are
   waited out; if the provider keeps failing, the repository stays usable with a warning, and the
   next sync continues where this one stopped.

Each run reports its stage and real counts (files parsed, sections embedded), which the interface
shows live and keeps across reloads. A run can be stopped at any point and resumed later: the
previous index stays in place until the new one is saved, and finished embeddings are kept.

Python, JavaScript, TypeScript, Go, Rust, Java, C, C++, C#, Ruby and PHP are parsed
structurally. Other text files are searchable as text.

### Answering a question

The question runs through the search legs above. Reciprocal Rank Fusion merges the rankings and a
reranker orders the result by word matches in the code and its location, use in the call graph, and
whether it is test code. The model
receives the best excerpts as delimited, untrusted data with line numbers, and every citation in
its answer is checked against the index.

### Agent tasks

```mermaid
stateDiagram-v2
    [*] --> planning
    planning --> plan_review: plan written
    plan_review --> planning: changes requested
    plan_review --> executing: admin approves
    executing --> ready: tests and checks pass
    executing --> failed: patch did not pass
    failed --> executing: retry
    failed --> planning: changes requested
    ready --> planning: changes requested
    ready --> publishing: admin approves the patch
    publishing --> completed: draft PR opened
    publishing --> ready: publishing failed
```

- Approval is bound to the hash of the plan, and later of the patch. If either changes, the approval
  no longer applies.
- The agent may only touch files named in the plan. Secrets in a patch block it.
- Tests run in a container without network access, credentials or host mounts. After a failure the
  agent gets up to three repair attempts.
- The result is always a draft pull request on a new branch. Nothing is merged.

## Project structure

```text
kontexa/
├── backend/
│   ├── src/kontexa/       Application code; see docs/ARCHITECTURE.md for each package
│   ├── migrations/        Alembic migrations, the source of truth for the schema
│   └── tests/             unit/ (no services) and integration/ (PostgreSQL)
├── frontend/
│   └── src/               app/ (routes), components/, lib/ (API client, queries), tests/
├── infrastructure/docker/ Dockerfiles and Compose files
├── docs/                  Architecture, decisions, development, deployment
├── render.yaml            API and worker on Render
└── Makefile               Shortcuts for the commands below
```

## Getting started

### With Docker

```bash
docker compose -f infrastructure/docker/docker-compose.yml up -d --build
```

Open http://localhost:3000, register, and connect a public repository such as
`pallets/itsdangerous`. The API is at http://localhost:8000 with OpenAPI documentation at `/docs`.
Migrations run before the API starts.

Browsing and code search work without any key. Chat, analyses and tasks need a model provider, and
private repositories need a GitHub OAuth app. Set the variables in the shell before starting:

```bash
export AI_DEFAULT_PROVIDER=gemini GEMINI_API_KEY=...
export GITHUB_CLIENT_ID=... GITHUB_CLIENT_SECRET=...
```

To let agent tasks run tests in containers, add the overlay. It gives the worker the Docker socket,
which is equivalent to root on the host, so use it only on a development or dedicated machine:

```bash
docker compose -f infrastructure/docker/docker-compose.yml \
  -f infrastructure/docker/docker-compose.sandbox.yml up -d --build
```

### From source

You need Python 3.12 with [uv](https://docs.astral.sh/uv/), Node.js 22, git and Docker for the
databases.

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
docker compose -f infrastructure/docker/docker-compose.yml up -d postgres redis

cd backend
uv sync
uv run alembic upgrade head                              # create or update the schema
uv run uvicorn kontexa.main:app --reload --port 8000     # API
uv run python -m kontexa.worker.main                     # worker, in a second terminal

cd ../frontend                                           # third terminal
npm install
npm run dev
```

More detail and troubleshooting: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Configuration

The example files document every variable. The ones you are most likely to change:

| Variable | Purpose |
| :--- | :--- |
| `DATABASE_URL`, `REDIS_URL` | Where PostgreSQL and Redis are |
| `CSRF_SECRET`, `CONNECTOR_ENCRYPTION_KEY` | Secrets; the latter encrypts GitHub tokens |
| `AI_DEFAULT_PROVIDER` | `gemini`, `openai` or `mock` (no AI features) |
| `GEMINI_API_KEY`, `OPENAI_API_KEY`, `OPENAI_API_BASE` | Model provider |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | GitHub OAuth app; its callback URL is the frontend origin |
| `GITHUB_WEBHOOK_SECRET` | Verifies deliveries to `/api/v1/webhooks/github` |
| `SANDBOX_MODE` | `docker` runs repository tests in containers; `disabled` reports them as not run |
| `NEXT_PUBLIC_API_URL` | API address, built into the frontend |

## Testing

```bash
make check            # lint, format, types and all tests
make build            # production build of the frontend
```

Integration tests run when `KONTEXA_TEST_DATABASE_URL` names a disposable database; they use a fake
GitHub and a scripted model, so no keys are needed. See
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md#verify).

## Deployment

The repository contains configuration for Render (API and worker), Vercel (frontend) and a managed
PostgreSQL, and the images run on any container host. Production settings are validated at start-up.
Agent tasks can run tests only where the worker has a Docker daemon, which Render does not offer.
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) covers setup, upgrades, operations and recovery.

## Status and limits

- Automated tests cover the backend workflows against a real PostgreSQL with a fake GitHub and a
  scripted model. The quality of real model output depends on the provider and is not measured.
- Indexing is limited to 5,000 files per repository and 500 KB per file by default.
- The test sandbox supports Python, Node.js, Go, Rust and Maven projects whose tests need no
  external services.
- There are no per-user AI quotas, only rate limits.

Security model and known gaps: [SECURITY.md](SECURITY.md). Contributions:
[CONTRIBUTING.md](CONTRIBUTING.md).

## License

[Apache License 2.0](LICENSE)
