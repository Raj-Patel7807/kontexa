# Contributing

Thanks for your interest in Kontexa. Setup, commands and troubleshooting are in
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md); this page covers how changes should be made.

## Workflow

1. Fork and clone the repository, then follow [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).
2. Create a branch from `main`.
3. Make one focused change, with tests for success, failure and edge cases.
4. Run `make check` and `make build` (or the direct commands in the development guide).
5. Update the docs when behavior changes: features and setup in [README.md](README.md), design in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
   and significant choices in [docs/DECISIONS.md](docs/DECISIONS.md).
6. Open a pull request against `main` and make sure CI passes.

Report security problems privately, as described in [SECURITY.md](SECURITY.md).

## Principles

- **Simplify first.** Ask whether the code needs to exist, whether the standard library or the
  project already solves it, and whether there is a design with fewer moving parts. Some
  duplication is better than the wrong abstraction.
- **Be truthful about status.** Document a feature only when users can reach it and tests cover it.
- **Keep the monolith.** API and worker share one codebase. Do not split out services without a
  measured need.

## Backend (Python)

- Python 3.12+, dependencies managed only with `uv` (never `pip install` into the project).
- Ruff for linting and formatting, 100-character lines; mypy for types.
- Type hints on public functions using modern syntax (`list[str]`, `str | None`).
- Pydantic v2 schemas for every request and response body.
- Layers:
  - `api/` handlers parse input, check access through dependencies, call a service and return a
    schema. No business logic in handlers.
  - Domain packages (`repositories/`, `analysis/`, `tasks/`, …) hold the rules and the queries.
  - Slow work is a job for the worker, enqueued in the transaction that needs it.
  - `database/` holds models and sessions; settings live only in `core/config.py`.
  - AI providers stay behind `ai/gateway.py`; vendor types do not leak into services.
- No bare `except:` or `except Exception: pass`. Catch specific errors and log or raise.
- Use `logging`, never `print()`. Do not return database errors, secrets or internal addresses to
  clients.
- Every schema change is an Alembic migration with a working downgrade.

## Frontend (TypeScript)

- Next.js 16 App Router, React 19, TypeScript in strict mode, ESLint, 2-space indentation.
- All API calls go through `src/lib/api.ts`.
- Never put secrets in `NEXT_PUBLIC_` variables; they are shipped to the browser.
- Do not render model output as raw HTML.

## Security rules

- Check authorization on the backend; hiding a page in the frontend is not access control.
- Scope every tenant-owned row and query by `workspace_id`.
- Use the ORM or bound parameters; never build SQL from strings.
- Treat repository content as untrusted input, and never execute it outside the sandbox.
- Writes by the agent require human approval.
- Never commit `.env` files, keys, tokens or credentials.

## Comments and commits

- Comments explain why, not what. Public functions and classes get a short docstring.
- No sprint, phase or task numbers in code.
- Use [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`, `docs:`,
  `refactor:`, `test:`, `chore:`, `ci:`, `build:`. For example
  `fix(retrieval): ignore empty queries`.
