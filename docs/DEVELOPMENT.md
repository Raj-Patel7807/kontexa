# Development Guide

How to set up, run and verify Kontexa locally.

## 1. Prerequisites

- Python 3.12+ and [`uv`](https://docs.astral.sh/uv/)
- Node.js 22+ and npm (frontend tests use Node's built-in TypeScript type stripping)
- Docker with Docker Compose
- GNU Make (optional; every target has a direct command below)

## 2. Environment

```bash
cp .env.example .env
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

On Windows PowerShell use `Copy-Item` with the same paths. The examples work as-is with the
Compose database and `AI_DEFAULT_PROVIDER=mock`, so no API keys are needed to start.
Variable reference: [CONFIGURATION.md](CONFIGURATION.md).

`KONTEXA_ENV_FILE` can point the backend at a different dotenv file; an empty value disables
dotenv loading (the test suite does this).

## 3. Install

```bash
make setup
# or: cd backend && uv sync ; cd frontend && npm install
```

## 4. Run

**Everything in Docker:**

```bash
make up        # docker compose -f infrastructure/docker/docker-compose.yml up -d
make down
```

**Services on the host, databases in Docker:**

```bash
docker compose -f infrastructure/docker/docker-compose.yml up -d postgres redis
make db-upgrade                                   # cd backend && uv run alembic upgrade head
cd backend && uv run uvicorn kontexa.main:app --reload --port 8000
cd backend && uv run python -m kontexa.worker.main  # separate terminal
cd frontend && npm run dev                          # separate terminal
```

- API: http://localhost:8000 (health `/health`, docs `/docs`)
- Frontend: http://localhost:3000

## 5. Verify

| What | Make | Direct |
| :--- | :--- | :--- |
| Everything | `make check` | lint + format-check + typecheck + test |
| Backend lint | `make lint` | `cd backend && uv run ruff check .` |
| Backend format | `make format-check` | `cd backend && uv run ruff format --check .` |
| Backend types | `make typecheck` | `cd backend && uv run mypy` |
| Backend tests | `make test-backend` | `cd backend && uv run pytest` |
| Migration heads | `make db-check` | `cd backend && uv run alembic heads` |
| Frontend lint | `make lint` | `cd frontend && npm run lint` |
| Frontend types | `make typecheck` | `cd frontend && npm run typecheck` |
| Frontend tests | - | `cd frontend && npm test` |
| Frontend build | `make build` | `cd frontend && npm run build` |

Notes:

- Backend tests do not need a running PostgreSQL or Redis; connections are mocked and
  migrations are checked offline. They never read `backend/.env`.
- `npm test` runs the unit tests in `frontend/src/tests/` with `node --test` (no extra
  dependencies).
- `NEXT_PUBLIC_API_URL` is read at build time. `next build` loads `frontend/.env.production`, so
  for a local production build set it explicitly, e.g.
  `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000 npm run build`.
- Database commands: `make db-upgrade`, `db-downgrade`, `db-revision MSG="..."`, `db-current`,
  `db-history`, `db-stamp`. Never point these at a production database from a laptop.

## 6. CI

`.github/workflows/ci.yml` runs on pushes and pull requests to `main`:

1. Gitleaks secret scan.
2. Backend: `uv sync --locked`, ruff check, ruff format check, mypy, `alembic heads`, pytest.
3. Frontend: `npm ci`, lint, typecheck, `npm test`, build.
4. Infrastructure: Compose config and image build, migrations on a clean PostgreSQL, container
   start-up and HTTP health probes.
