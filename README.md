<div align="center">

<img src="docs/images/logo.svg" alt="Kontexa logo" width="80" height="80">

# Kontexa

**Ask questions about your team's documents and code, and get answers that cite their sources.**

![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![Next.js 16](https://img.shields.io/badge/next.js-16-black)
![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-green)

</div>

![Kontexa landing page](docs/images/landing.png)

## Overview

Engineering knowledge is scattered across repositories, issue trackers and documents. Kontexa
brings a team's documents and GitHub repositories into one workspace, answers questions about them
with citations to the exact passage or file and line, and lets an AI agent propose code changes,
only after a person approves the exact plan.

It is built for developers and small teams who want an assistant that works from their own
material and shows where each answer came from. Kontexa is a student project: a complete,
tested application that runs locally with Docker, but it has not been deployed or used in
production.

## Features

Only features that are implemented and covered by tests are listed here. The full status table,
including partial and missing items, is in [docs/PRD.md](docs/PRD.md#feature-status).

- **Accounts and workspaces**: email/password plus Google and GitHub sign-in; workspaces with
  projects, members and roles (viewer, member, admin, owner); strict tenant isolation.
- **Chat**: persistent conversations with streamed replies (Server-Sent Events), stop, retry,
  rename, delete and Markdown rendering.
- **Knowledge**: upload or paste Markdown, text, PDF, code, CSV, JSON or YAML; hybrid retrieval
  (vector + full-text); answers list the chunks they cite.
- **GitHub and Linear**: OAuth connections with encrypted tokens; repository sync in a background
  worker, also triggered by signed push webhooks.
- **Developer tools**: code search and Q&A with file and line citations; workflows to explain code
  or architecture, investigate a bug, suggest tests and review a diff; a context graph linking
  Linear issues to GitHub pull requests.
- **Agent tasks**: plan → approve (bound to the plan's hash) → patch with syntax checks → draft
  pull request. Generated code is never executed on the server.
- **Privacy**: workspace export and permanent deletion.
- **Interface**: responsive app with a command menu (Ctrl/Cmd+K), a client-side data cache, its
  own logo and app icons, link previews, per-page titles, and branded 404 and error pages.

## Screenshots

Taken from the Docker Compose stack running locally with the mock AI provider, so the answer text
is a placeholder echo rather than a model reply. There is no public demo.

| Knowledge: an answer with its cited source | Chat |
| :---: | :---: |
| ![Knowledge page with a cited answer](docs/images/knowledge.png) | ![Chat page](docs/images/chat.png) |
| **Connections** | **Workflows** |
| ![Connections page](docs/images/connections.png) | ![Developer workflows page](docs/images/workflows.png) |

The link preview card used when a Kontexa page is shared:

![Kontexa social preview card](docs/images/social-card.png)

## Tech stack

| Layer | Technology | Role |
| :--- | :--- | :--- |
| Frontend | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4 | Client-side web app; one API client, in-memory query cache |
| API | Python 3.12, FastAPI, Pydantic 2, uvicorn | REST + SSE API, auth, business logic |
| Data | PostgreSQL 16 + pgvector, SQLAlchemy 2 (async), Alembic | All persistent state, including 1536-dimension embeddings |
| Cache | Redis 7 | Rate-limit counters |
| Worker | Same Python codebase | Polls a job table and syncs repositories |
| AI | Gemini or OpenAI over HTTP (`httpx`), plus a mock provider | Chat completions and embeddings behind one gateway |
| Tooling | uv, Ruff, mypy, pytest, ESLint, `node:test` | Dependencies, linting, types, tests |
| Delivery | Docker, Docker Compose, GitHub Actions; Render, Vercel and Aiven configs | Local stack, CI and the intended hosting |

## Architecture

```mermaid
flowchart LR
    Browser["Browser<br/>Next.js app"] -- "HTTPS, cookie + CSRF<br/>JSON and SSE" --> API["FastAPI API"]
    API --> PG[("PostgreSQL 16<br/>+ pgvector")]
    API --> Redis[("Redis<br/>rate limits")]
    API --> AI["AI provider<br/>Gemini / OpenAI / mock"]
    API --> GH["GitHub API"]
    API --> LIN["Linear API"]
    Worker["Worker"] -- "claims sync_jobs" --> PG
    Worker --> GH
    Worker --> AI
    GH -- "push webhook" --> API
```

The API and the worker are one modular monolith: route handlers check access and call domain
services, which own the queries. There is no message broker and no separate vector database.
Details are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), and the reasons behind each choice are
in [docs/DECISIONS.md](docs/DECISIONS.md).

## Project structure

```text
kontexa/
├── backend/
│   ├── src/kontexa/        FastAPI app: api/, services/, database/, ai/, knowledge/, code/,
│   │                       connectors/, tools/, sandbox/, worker/, core/
│   ├── migrations/         Alembic migrations (schema source of truth)
│   ├── tests/              pytest unit and integration tests
│   └── .env.example        Every backend setting, documented
├── frontend/
│   ├── src/app/            Pages (App Router) and lib/ (API client, cache, Markdown, SSE)
│   ├── src/components/     App shell, feature components, UI primitives
│   ├── src/tests/          node:test unit tests
│   └── .env.example
├── infrastructure/
│   ├── docker/             Dockerfiles and docker-compose.yml
│   └── database/           schema.sql bootstrap reference
├── docs/                   Architecture, product, decisions, development, deployment
├── .github/workflows/      CI: secret scan, backend, frontend, infrastructure
├── render.yaml             Render blueprint (API + worker)
└── Makefile                Shortcuts for setup, tests, lint, database and Docker
```

## Getting started

### Prerequisites

- Python 3.12+ and [uv](https://docs.astral.sh/uv/)
- Node.js 22+ and npm
- Docker with Docker Compose
- GNU Make (optional; each target's direct command is in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md))

### Option A: everything in Docker

The quickest way to try Kontexa. No configuration or API keys are needed; it uses the mock AI
provider.

```bash
git clone https://github.com/Raj-Patel7807/kontexa.git
cd kontexa
docker compose -f infrastructure/docker/docker-compose.yml up -d --build
```

This starts PostgreSQL, Redis, a one-shot `migrate` service (`alembic upgrade head`), the API, the
worker and the production frontend.

- App: <http://localhost:3000>
- API readiness: <http://localhost:8000/ready>
- OpenAPI docs: <http://localhost:8000/docs>

Stop it with `docker compose -f infrastructure/docker/docker-compose.yml down` (add `-v` to delete
the database volume).

### Option B: run the services on your machine

Use this for development with hot reload.

```bash
# 1. Configuration
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local

# 2. Dependencies
make setup                     # or: (cd backend && uv sync) && (cd frontend && npm install)

# 3. PostgreSQL and Redis
docker compose -f infrastructure/docker/docker-compose.yml up -d postgres redis

# 4. Database schema
make db-upgrade                # or: cd backend && uv run alembic upgrade head

# 5. API, worker and frontend, each in its own terminal
cd backend && uv run uvicorn kontexa.main:app --reload --port 8000
cd backend && uv run python -m kontexa.worker.main
cd frontend && npm run dev
```

Open <http://localhost:3000>, create an account, a workspace and a project, then add a document in
**Knowledge** and ask a question about it. The worker is only needed for repository syncs.

## Configuration

- [`backend/.env.example`](backend/.env.example) documents every backend setting. The defaults
  work locally with the mock AI provider.
- [`frontend/.env.example`](frontend/.env.example) documents the frontend settings.
  `NEXT_PUBLIC_API_URL` is built into the bundle and is public.
- To use a real model, set `AI_DEFAULT_PROVIDER=gemini` and `GEMINI_API_KEY` (or `openai` and
  `OPENAI_API_KEY`).
- Google/GitHub sign-in and the GitHub/Linear connections need OAuth apps; their callback URLs are
  listed in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#before-the-first-deploy).

Never commit `.env` files. With `APP_ENV=production` the backend refuses to start with
development secrets or unsafe settings.

## How it works

**Chat.** The frontend posts a message to `/conversations/{id}/messages/stream`. The API stores it,
builds context from recent messages and streams tokens from the AI gateway as Server-Sent Events;
the finished reply and its token usage are saved.

**Knowledge ingestion.** An upload is validated (type, 25 MB limit, executable check), converted to
text, deduplicated by content hash, split into ~2000-character chunks with ~200 characters of
overlap, embedded and stored in `document_chunks`.

**Retrieval and answers.** A question is embedded, then a cosine-similarity search and a PostgreSQL
full-text search run within the project. The rankings are merged with Reciprocal Rank Fusion. The
best chunks are given to the model as delimited, untrusted context, and the response lists the
cited chunks so the UI can open the exact passage.

**Integrations.** OAuth tokens for GitHub and Linear are encrypted with AES-256-GCM. Pressing
**Sync** on a linked repository, or a push to its default branch, queues a job; the worker claims
it with `FOR UPDATE SKIP LOCKED`, indexes the changed files into code chunks and symbols, and
retries failures with backoff. Linear issues are linked to GitHub pull requests by branch name in
the context graph.

**Agent.** The agent proposes a plan and returns its hash. Approval must quote that hash, so the
developer approves exactly what they saw. The agent then writes new contents for the planned files
only, checks Python and JSON syntax, and shows the diff. A draft pull request is opened on a new
branch only on request.

## Testing

```bash
make check          # backend: ruff, format check, mypy, pytest; frontend: eslint, tsc, node:test
make build          # frontend production build
```

- Backend: 330 pytest tests run without any services; with `KONTEXA_TEST_DATABASE_URL` pointing at
  PostgreSQL + pgvector, 9 integration tests also run, for 339 in total (see
  [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md#verify)).
- Frontend: 26 unit tests for the API client, SSE parser, Markdown renderer, redirects and query
  cache.
- CI (`.github/workflows/ci.yml`): Gitleaks secret scan, the backend suite with a PostgreSQL
  service, the frontend checks and build, and a Docker Compose start-up with health probes.

## Deployment

**Kontexa is not deployed.** The repository contains the configuration for the intended setup
(the frontend on Vercel, the API and worker on Render via [`render.yaml`](render.yaml), PostgreSQL
on Aiven), and the production images have been built and run locally. None of it has been run on
the hosted services. The steps, environment variables, health checks, backups and rollback are in
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Limitations and status

Kontexa is a working student project, not a production-ready product.

- Not deployed, and no live call to Gemini, Google, GitHub or Linear has been verified. All
  end-to-end checks used the mock AI provider.
- Chat does not use the uploaded documents; cited answers come from Knowledge and Code.
- Retrieval has no relevance floor, so an unrelated question still cites the nearest chunk.
- PDF extraction is basic and only reads uncompressed text.
- Agent patches are syntax-checked only; tests are never run.
- Documents are processed inside the upload request, and vector search is an exact scan without
  an index; fine for small projects only.
- Linear has no team selection, stored sync or webhooks.
- The frontend has unit tests but no component or browser tests.
- Known security gaps (no CSP, no AI quota, unauthenticated `/metrics`) are listed in
  [SECURITY.md](SECURITY.md#known-gaps).

## Roadmap

Planned, not started: citations in chat, a calibrated relevance threshold, Linear sync and
webhooks, background document ingestion, a vector index for large projects, per-workspace AI
quotas, frontend browser tests and a Content-Security-Policy. See
[docs/PRD.md](docs/PRD.md#roadmap).

## Documentation

| Document | Contents |
| :--- | :--- |
| [docs/PRD.md](docs/PRD.md) | Goals, users, requirements, feature status, roadmap |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, data model, flows, API surface |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Key technical decisions and their trade-offs |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Local setup, commands, testing, troubleshooting |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Production setup and operations |
| [SECURITY.md](SECURITY.md) | Security model, known gaps, reporting a vulnerability |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Workflow and code standards |

## License and acknowledgements

Licensed under the [Apache License 2.0](LICENSE); see also [NOTICE](NOTICE).

Built with [FastAPI](https://fastapi.tiangolo.com/), [Next.js](https://nextjs.org/),
[PostgreSQL](https://www.postgresql.org/) with [pgvector](https://github.com/pgvector/pgvector),
[SQLAlchemy](https://www.sqlalchemy.org/), [Alembic](https://alembic.sqlalchemy.org/),
[Redis](https://redis.io/), [Tailwind CSS](https://tailwindcss.com/) and
[uv](https://docs.astral.sh/uv/).
