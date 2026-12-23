# Development Guide

How to set up, run, test and change Kontexa locally. Code style and commit rules are in
[CONTRIBUTING.md](../CONTRIBUTING.md).

## Prerequisites

- Python 3.12+ and [uv](https://docs.astral.sh/uv/)
- Node.js 22+ and npm (the frontend tests use Node's built-in TypeScript type stripping)
- git (the worker calls it) and Docker with Docker Compose
- GNU Make (optional; every target has a direct command below)

## Configuration

| File | Used by | Reference |
| :--- | :--- | :--- |
| `backend/.env` | API, worker and Alembic run on the host | [`backend/.env.example`](../backend/.env.example) documents every variable |
| `frontend/.env.local` | `npm run dev` | [`frontend/.env.example`](../frontend/.env.example) |
| `infrastructure/docker/docker-compose.yml` | The Compose stack | Sets its own values; no `.env` file is needed |

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

On Windows PowerShell use `Copy-Item` with the same paths. The examples work as they are with
the Compose database and `AI_DEFAULT_PROVIDER=mock`, so no API keys are needed to start. To use
real models set `AI_DEFAULT_PROVIDER=gemini` and `GEMINI_API_KEY`. With `mock`, connecting public
repositories, browsing and search work; chat, analyses and tasks answer that no provider is
configured.

Optional features:

- **Private repositories, GitHub sign-in, publishing**: create a GitHub OAuth app whose callback URL
  is `http://localhost:3000` (the origin, no path) and set `GITHUB_CLIENT_ID` and
  `GITHUB_CLIENT_SECRET`.
- **Running repository tests in agent tasks**: set `SANDBOX_MODE=docker` for the worker. It uses the
  `docker` command, so Docker must be running.
- **Webhooks**: GitHub must reach the API, for example through a tunnel. Set
  `GITHUB_WEBHOOK_SECRET` and follow [DEPLOYMENT.md](DEPLOYMENT.md#before-the-first-deploy).

Notes:

- `KONTEXA_ENV_FILE` points the backend at a different dotenv file; an empty value disables
  dotenv loading. The test suite does this, so tests never read `backend/.env`.
- `NEXT_PUBLIC_API_URL` is built into the frontend bundle at build time and must not contain
  secrets.
- With `APP_ENV=production` the backend refuses to start with development secrets, short
  secrets, the mock AI provider, `DEBUG=true`, a local or non-TLS database, or localhost CORS
  origins. See [DEPLOYMENT.md](DEPLOYMENT.md#configuration).

## Install

```bash
make setup
# or: cd backend && uv sync ; cd frontend && npm install
```

## Run

**Everything in Docker** (PostgreSQL, Redis, migrations, API, worker and the production frontend):

```bash
make up        # docker compose -f infrastructure/docker/docker-compose.yml up -d
make logs
make down      # keeps the database volume; add -v to the compose command to wipe it
```

Shell variables such as `AI_DEFAULT_PROVIDER`, `GEMINI_API_KEY` and `GITHUB_CLIENT_ID` are passed to
the containers. Add `-f infrastructure/docker/docker-compose.sandbox.yml` to let the worker run
repository tests; on Linux also set `DOCKER_GID` to the group that owns the Docker socket. The
overlay gives the worker control over Docker, which is equivalent to root on the host.

`make up` builds the images the first time but does not rebuild them; run `make docker-build`
after code changes, or add `--build` to the compose command.

**Services on the host, databases in Docker** (hot reload):

```bash
docker compose -f infrastructure/docker/docker-compose.yml up -d postgres redis
make db-upgrade                                       # cd backend && uv run alembic upgrade head
cd backend && uv run uvicorn kontexa.main:app --reload --port 8000
cd backend && uv run python -m kontexa.worker.main    # separate terminal
cd frontend && npm run dev                            # separate terminal
```

- Frontend: http://localhost:3000
- API: http://localhost:8000 (readiness `/ready`, OpenAPI docs `/docs`)

Indexing, analyses and agent tasks wait until a worker runs. `make dev` starts API, worker and
frontend together.

## Verify

| What | Make | Direct |
| :--- | :--- | :--- |
| Everything | `make check` | lint + format-check + typecheck + test |
| Backend lint | `make lint` | `cd backend && uv run ruff check .` |
| Backend format | `make format-check` | `cd backend && uv run ruff format --check .` |
| Backend types | `make typecheck` | `cd backend && uv run mypy` |
| Backend tests | `make test-backend` | `cd backend && uv run pytest` |
| Backend coverage | `make coverage` | `cd backend && uv run pytest --cov=kontexa --cov-report=term-missing` |
| Models match migrations | `make db-check` | `cd backend && uv run alembic check` |
| Frontend lint | `make lint` | `cd frontend && npm run lint` |
| Frontend types | `make typecheck` | `cd frontend && npm run typecheck` |
| Frontend tests | `make test-frontend` | `cd frontend && npm test` |
| Frontend build | `make build` | `cd frontend && npm run build` |

- Unit tests need no running services.
- Integration tests cover the API, worker, indexing, analyses, tasks and webhooks with a local git
  repository, a fake GitHub and a scripted model. They run when `KONTEXA_TEST_DATABASE_URL` points at a
  disposable, migrated PostgreSQL + pgvector database (CI does this with a service container):

  ```bash
  docker run -d --name kontexa-test-pg -e POSTGRES_USER=kontexa -e POSTGRES_PASSWORD=kontexa \
    -e POSTGRES_DB=kontexa_test -p 55432:5432 pgvector/pgvector:pg16
  export DATABASE_URL=postgresql+asyncpg://kontexa:kontexa@127.0.0.1:55432/kontexa_test
  export KONTEXA_TEST_DATABASE_URL=$DATABASE_URL
  cd backend && uv run alembic upgrade head && uv run pytest
  ```

- `npm test` runs the unit tests in `frontend/src/tests/` with `node --test`.
- For a local production build of the frontend set the API URL explicitly, because
  `next build` loads `frontend/.env.production` if it exists:
  `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000 npm run build`.
- Dependency audits: `npm audit --omit=dev` in `frontend/`, and in `backend/`
  `uv export --frozen --no-hashes --no-emit-project > req.txt && uvx pip-audit -r req.txt`.

## Database changes

1. Change the models in `backend/src/kontexa/database/models/`.
2. `make db-revision MSG="describe the change"` and review the generated file in
   `backend/migrations/versions/`. Write a working `downgrade()`.
3. `make db-upgrade`, then `make db-downgrade` and `make db-upgrade` again to check both
   directions.
4. `make db-check` must report no difference.

Other targets: `db-current`, `db-history`, `db-stamp`. Never run them against a production
database from a laptop.

## CI

`.github/workflows/ci.yml` runs on pushes and pull requests to `main`:

1. Gitleaks secret scan.
2. Backend (`backend.yml`): `uv sync --locked`, ruff check, ruff format check, mypy,
   `alembic check`, pytest with a PostgreSQL service.
3. Frontend (`frontend.yml`): `npm ci`, dependency audit, lint, typecheck, `npm test`, build.
4. Infrastructure (`infrastructure.yml`): Compose config, image builds including `sandbox-worker`, migrations on a clean
   PostgreSQL, container start-up and HTTP health probes.

## Troubleshooting

| Symptom | Cause and fix |
| :--- | :--- |
| `/ready` returns 503 | PostgreSQL or Redis is not reachable. Start them with the compose command above and check `DATABASE_URL` and `REDIS_URL`. |
| Port 5432, 6379, 8000 or 3000 already in use | Another service holds the port. Stop it or change the port mapping in the compose file. |
| `relation ... does not exist` | Migrations have not run: `make db-upgrade`. |
| Requests fail with CORS errors | `CORS_ORIGINS` in `backend/.env` must list the frontend origin exactly, e.g. `["http://localhost:3000"]`. |
| Writes fail with 403 after signing in again elsewhere | The CSRF token belongs to the old session. Reload the page. |
| Signed in but every request returns 401 | The session cookie is not sent. Open the frontend and API on the same host name (`localhost` for both, not `127.0.0.1` for one). |
| The frontend calls the wrong API | `NEXT_PUBLIC_API_URL` is fixed at build time. Rebuild after changing it. |
| `tsc` errors mention `.next/types` | Stale build output after removing a page. Delete `frontend/.next` and rerun. |
| Indexing, an analysis or a task stays queued | The worker is not running; the index panel then says so. Start it, or set `WORKER_EMBEDDED=true` for the API, and check `/worker/health` and the log. |
| "No AI provider is configured" | `AI_DEFAULT_PROVIDER` is `mock`. Set a provider and its key on the API and the worker. |
| Tests of a task are "not run" | `SANDBOX_MODE` is `disabled`, or no test command was detected. Set one in the repository settings. |
| "Docker is not available to the worker" | The worker has no `docker` command or may not use the socket. Use the sandbox overlay and check `DOCKER_GID`. |
| Semantic search is missing after a sync | The embedding provider failed; the repository shows a warning. Fix the key and sync again. |
