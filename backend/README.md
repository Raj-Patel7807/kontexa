# Kontexa Backend

Python 3.12 FastAPI application (`src/kontexa/`) and the background worker that shares its code.
The API is served under `/api/v1`, with OpenAPI docs at `/docs`. The layout and request flow are
described in [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md).

## Run locally

Copy `.env.example` to `.env`; its defaults match the Compose PostgreSQL and Redis and the mock
AI provider.

```bash
uv sync
uv run alembic upgrade head
uv run uvicorn kontexa.main:app --reload --port 8000
uv run python -m kontexa.worker.main   # separate terminal, for repository syncs
```

Run from the `backend/` directory. For the complete environment setup, see
[docs/DEVELOPMENT.md](../docs/DEVELOPMENT.md).

## Database changes

Alembic migrations in `migrations/` are the schema source of truth. See
[docs/DEVELOPMENT.md](../docs/DEVELOPMENT.md#database-changes) for how to add one.

`../infrastructure/database/schema.sql` is an equivalent bootstrap script intended only for a new,
empty Aiven PostgreSQL service. Do not use it to update an existing application database.

## Verification

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```
