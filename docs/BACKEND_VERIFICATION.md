# Backend Verification

Results of the backend completion phase (branch `feat/endgame`, 2026-12-12, Windows host,
PostgreSQL 16 + pgvector in a disposable Docker container). Only what is listed as run was run.

## 1. Commands and results

| Check | Command (from `backend/`) | Result |
| :--- | :--- | :--- |
| Lint | `uv run ruff check .` | exit 0 |
| Format | `uv run ruff format --check .` | exit 0, 161 files |
| Types | `uv run mypy` | exit 0, 118 files |
| Migration head | `uv run alembic heads` | single head `20261212_0005` (Phase 04; `20261212_0006` after Phase 05) |
| Unit + integration tests | `uv run pytest` | **320 passed, 3 skipped** (PostgreSQL tests) |
| With PostgreSQL | `KONTEXA_TEST_DATABASE_URL=postgresql+asyncpg://...:55432/kontexa_test uv run pytest` | **323 passed** |
| Live migrations | `alembic upgrade head`, `downgrade 20261130_0004`, `upgrade head` on the container | all exit 0 |
| Frontend | `npm run lint`, `npm run typecheck`, `npm run build` (from `frontend/`) | exit 0, 23 routes |

The PostgreSQL database was started with:

```bash
docker run -d --rm --name kontexa-phase2-pg -p 55432:5432 \
  -e POSTGRES_USER=kontexa -e POSTGRES_PASSWORD=kontexa_test -e POSTGRES_DB=kontexa_test \
  pgvector/pgvector:pg16
DATABASE_URL=postgresql+asyncpg://kontexa:kontexa_test@localhost:55432/kontexa_test \
  KONTEXA_ENV_FILE= APP_ENV=test uv run alembic upgrade head
```

The suite now takes ~40 s instead of ~150 s: tests no longer make real network calls.

## 2. What was fixed or completed, with evidence

| Area | Problem found | Change | Tests |
| :--- | :--- | :--- | :--- |
| Login | `code=mock_...` produced a logged-in fake user in any environment | Removed; provider always called | `test_oauth_login.py::test_mock_prefixed_code_gets_no_special_treatment` |
| Login | Client sent `expected_state`, nonce and PKCE verifier | Signed HttpOnly transaction cookie | `TestOAuthTransactionCookie`, `TestOAuthRoutes` |
| Login | Google ID token decoded without signature check | RS256 against Google JWKS + claims | `TestGoogleIdTokenVerification` (tampered, wrong key, kid, alg, iss, aud, exp, nonce) |
| Connectors | State `ws:user:nonce` forgeable | Signed, expiring, bound to ws/user/provider | `test_connector_oauth_rejects_forged_or_foreign_state` |
| Connectors | Fake tokens/repos/files/issues when unconfigured or in development | Canned data only in `APP_ENV=test`; 503 otherwise | connector suite under `APP_ENV=test` |
| Connectors | UI callback never completed the connection | Shared callback component posts code/state | lint, typecheck, build |
| Database | `get_db` never committed; flush-only services lost writes | Commit on success, rollback on error | `test_get_db_commits_on_success_and_rolls_back_on_error` |
| Worker | Loop only slept; sync ran in the request | Queue + SKIP LOCKED claim, backoff, dead letter, lease recovery | `test_worker.py`, `test_worker_postgres.py` |
| Sync | Old chunks and deleted files stayed searchable | Prune old version chunks, delete removed files | `test_sync_postgres.py` |
| Webhooks | Empty secret accepted forged signatures; events ignored | Reject without secret; push queues sync | `test_github_push_webhook_route_queues_sync`, `test_push_webhook_queues_each_linked_copy_once` |
| Agent | Placeholder files, fake test output, in-memory state | Persisted tasks, real LLM patches + diffs, syntax checks | `test_agent_tasks.py` |
| Agent | Sandbox containment used `startswith` | `Path.is_relative_to` | `test_sibling_directory_prefix_is_not_inside_root` |
| Draft PR | Never created a branch or commit; mock token fallbacks | Git data API: tree, commit, ref, draft PR | `test_dispatch_commits_patch_to_new_branch_then_opens_draft_pr` |
| Config | Production accepted the mock AI provider | Rejected | `test_production_rejects_mock_ai_provider` |
| Deploy | Render worker lacked settings required to start | Added to `render.yaml` | YAML parsed; not deployed |

## 3. Reviewed and left as is

- Email/password auth, session hashing, CSRF and logout: existing tests pass; no defects found.
- Tenant scoping: every query on tenant tables in `services/` filters by `workspace_id` or
  verifies the project first; existing IDOR tests pass.
- Chat streaming, conversation idempotency, AI gateway retries and error mapping: existing tests
  pass. Gemini is exercised only through mocked HTTP.
- Document ingestion limits and chunking: existing tests pass.

## 4. Limitations and not verified

- **No live external services were called**: Google, GitHub and Linear OAuth, GitHub API writes,
  Linear API, Gemini chat/embeddings. These need real credentials and must be checked in a
  deployed or staging environment.
- Agent test commands are not executed (ADR-022). Verification is static only.
- Redis-dependent behavior (rate limiter, cache) was not run against a live Redis.
- pgvector similarity queries were not exercised against PostgreSQL in tests.
- A sync running longer than the 10-minute lease can be picked up twice (harmless, wasted).
- `docs/API.md` section 3 is outdated; see its section 2a and `/openapi.json`.
- The repositories page in the frontend sends the GitHub remote id instead of the linked
  repository id, so sync cannot be triggered from the UI yet (frontend phase).

## 5. Credentials and services still required

| Need | Used for |
| :--- | :--- |
| `GEMINI_API_KEY` | Chat, planning, patch generation, embeddings |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | Google login |
| `GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET` | GitHub login and connector |
| `GITHUB_WEBHOOK_SECRET` | Push-triggered sync |
| `LINEAR_CLIENT_ID` / `LINEAR_CLIENT_SECRET` | Linear connector |
| Aiven PostgreSQL URL + CA, Redis URL | Production data stores |
