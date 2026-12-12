# Kontexa

**Kontexa** is an AI Software Engineering Workspace designed to unify context across a developer's engineering ecosystem — code, documentation, communication, and project management — and assist engineers in understanding, investigating, and performing development tasks with evidence and human control.

> [!IMPORTANT]
> **Current status:** release candidate, ready with limitations.
> - **Working and tested**: auth, workspaces, streaming chat, knowledge retrieval with citations, code intelligence, developer workflows, repository sync through the background worker, and the GitHub/Linear connections.
> - **Verified locally**: the production containers.
> - **Partial**: agent patch execution.
> - **Not verified**: the live deployment on Render, Vercel and Aiven, and real Gemini, Google, GitHub and Linear calls.
>
> See [docs/FEATURE_STATUS.md](docs/FEATURE_STATUS.md) and [docs/FINAL_RELEASE_REPORT.md](docs/FINAL_RELEASE_REPORT.md).

---

## Feature Status

Features are labeled `Implemented`, `Partial`, `Missing` or `Blocked`, based on the code and
passing tests rather than on plans. See [docs/FEATURE_STATUS.md](docs/FEATURE_STATUS.md).

---

## Repository Structure

```text
kontexa/
├── backend/                 # FastAPI modular monolith API, models, migrations & tests
│   ├── migrations/          # Alembic schema migrations (source of truth for DB schema)
│   ├── src/kontexa/         # Core application package
│   │   ├── api/             # FastAPI routers
│   │   ├── services/        # Domain logic (auth, workspaces, chat, knowledge, agent, ...)
│   │   ├── ai/              # Provider gateway (mock, OpenAI, Gemini)
│   │   ├── core/            # Config, security, logging, middleware
│   │   ├── database/        # SQLAlchemy models (25 tables), session, Redis client
│   │   └── worker/          # Background worker process
│   └── tests/               # Pytest suite (unit & integration)
├── frontend/                # Next.js 16 App Router web interface (React 19, TypeScript, Tailwind CSS v4)
├── infrastructure/          # Docker & database provisioning assets
│   ├── database/            # Standalone SQL bootstrap script (Aiven reference)
│   └── docker/              # Dockerfiles and local Docker Compose stack
├── docs/                    # Complete product, architecture, and engineering documentation
└── scripts/                 # Developer support utilities
```

---

## Quick Start

### Prerequisites

- **Python 3.12+** with [`uv`](https://docs.astral.sh/uv/)
- **Node.js 20+** and **npm**
- **Docker** and **Docker Compose**
- _(Optional)_ GNU Make (on Linux/macOS)

### 1. Configure Environment

Copy example environment configuration files:

```bash
# On Linux / macOS
cp .env.example .env
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env

# On Windows (PowerShell)
Copy-Item .env.example .env
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.example frontend/.env
```

> In `backend/.env`, ensure `DATABASE_URL` is uncommented for local backend development (default: `postgresql+asyncpg://kontexa:kontexa_pass@localhost:5432/kontexa_db`).

### 2. Install Dependencies

```bash
# Using Make
make setup

# Or directly:
cd backend && uv sync
cd ../frontend && npm install
```

### 3. Start Local Containerized Services

```bash
# Start PostgreSQL (with pgvector), Redis, Backend, Worker, and Frontend
make up

# Or via Docker Compose directly:
docker compose -f infrastructure/docker/docker-compose.yml up -d
# (runs migrations once in the `migrate` service, then starts the API, worker and frontend)
```

### 4. Run Development Servers Locally

If running outside Docker:

```bash
# Backend (from backend directory)
cd backend
uv run uvicorn kontexa.main:app --reload --port 8000

# Frontend (from frontend directory)
cd frontend
npm run dev
```

### 5. Run Verification Checks

```bash
# Using Make
make check     # Full repository validation (lint, typecheck, test)
make lint      # Code style checks
make typecheck # Static type checks (mypy + tsc)
make test      # Pytest and frontend tests
make build     # Next.js production build

# Or directly:
# Backend
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest

# Frontend
cd frontend
npm run lint
npm run typecheck
npm run build
```

Full setup and verification details: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

---

## Documentation Index

Comprehensive documentation is maintained in the [`docs/`](docs/README.md) directory:

- **Product Specifications**:
    - [PRD (Product Requirements Document)](docs/PRD.md)
    - [Roadmap (28-Sprint Sequence)](docs/ROADMAP.md)
    - [Feature Status](docs/FEATURE_STATUS.md)
    - [Endgame Audit](docs/ENDGAME_AUDIT.md)
- **Architecture & System Design**:
    - [System Architecture](docs/ARCHITECTURE.md)
    - [System & Product Flows](docs/FLOW.md)
    - [Database Architecture & Schema](docs/DATABASE.md)
    - [Decision Log](docs/decision.md)
- **Engineering & Operations**:
    - [API Specification](docs/API.md)
    - [Code Rules & Standards](docs/CODE_RULES.md)
    - [Security Architecture & Threat Model](docs/SECURITY.md)
    - [Configuration Reference](docs/CONFIGURATION.md)
    - [Development Guide](docs/DEVELOPMENT.md)
    - [Production Deployment](docs/PRODUCTION_DEPLOYMENT.md)
    - [Operations Runbook](docs/OPERATIONS_RUNBOOK.md)
    - [Release Checklist](docs/RELEASE_CHECKLIST.md)
    - [Final Release Report](docs/FINAL_RELEASE_REPORT.md)

---

## License

Kontexa is licensed under the [Apache License 2.0](LICENSE).
