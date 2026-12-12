# Endgame Audit

Baseline audit of the repository at the start of the endgame cycle (branch `feat/endgame`,
base `main@d91e04a`). Findings are taken from the code and from commands actually run; where
older documents disagreed with the code, the code wins. This file replaces the earlier
one-off audit and report documents (see "Documentation cleanup" below).

This is a baseline snapshot. Backend findings fixed since then are listed in
[BACKEND_VERIFICATION.md](BACKEND_VERIFICATION.md); current status is in
[FEATURE_STATUS.md](FEATURE_STATUS.md).

## 1. Actual architecture

| Layer | Implementation |
| :--- | :--- |
| Backend | FastAPI modular monolith, `backend/src/kontexa/` (~17k lines). Routers in `api/`, business logic in `services/`, persistence in `database/`. |
| Database | PostgreSQL 16 + pgvector, SQLAlchemy 2.0 async (25 tables), 4 linear Alembic revisions (`20260811_0001` -> `20261130_0004`). |
| Redis | `database/redis.py`. Used for health pings and the rate limiter (in-memory fallback). `core/cache.py` exists but has no callers. |
| AI | `ai/gateway.py` with `mock`, `openai` and `gemini` providers (direct HTTP, no vendor SDK). Chat, embeddings, retry and error mapping. |
| Worker | `worker/main.py` - separate process with lifecycle and health checks; its loop does not process jobs yet. |
| Frontend | Next.js 16 App Router, React 19, Tailwind v4. 23 routes, one API client file per domain in `src/app/lib/`. |
| Infra | Docker Compose (pgvector, Redis, backend, worker, frontend), `render.yaml` (API + worker), `frontend/vercel.json`, GitHub Actions CI with Gitleaks. |

The modular monolith is the right shape for this project and is kept (see `docs/decision.md`).
Migrating the frontend away from Next.js gives no clear benefit: it already builds, deploys to
Vercel and has no SSR-specific complexity to remove. It stays.

## 2. Baseline validation (run on Windows, 2026-12-12)

| Check | Command | Result |
| :--- | :--- | :--- |
| Backend lint | `uv run ruff check .` | exit 0 |
| Backend format | `uv run ruff format --check .` | exit 0, 157 files |
| Backend types | `uv run mypy` | exit 0, 117 files |
| Migration heads | `uv run alembic heads` | exit 0, single head `20261130_0004` |
| Backend tests (before fix) | `uv run pytest` | **exit 2: 13 collected, 28 collection errors** |
| Backend tests (after fix) | `uv run pytest` | **287 passed**, 0 failed |
| Frontend lint | `npm run lint` | exit 0 |
| Frontend types | `npm run typecheck` | exit 0 |
| Frontend tests | `npm test` | Only runs `tsc --noEmit`; there are no frontend tests (`__tests__/` is empty). |
| Frontend build | `npm run build` | exit 0, 23 routes |
| Compose config | `docker compose -f infrastructure/docker/docker-compose.yml config --quiet` | exit 0 |
| Live migration upgrade | `alembic upgrade head` against PostgreSQL | **Not run** - no local database was started in this stage. Migration tests run offline. |
| Docker image builds | `docker compose build` | **Not run** in this stage. |

**Test isolation bug (fixed):** `Settings` read `backend/.env`, so a developer `.env` with
`APP_ENV=production` failed validation when the test modules were imported. With that worked
around, 14 more tests failed because real provider settings leaked in and tests attempted
network calls. Fixed in `fix(test): isolate pytest from the local backend .env file`
(`KONTEXA_ENV_FILE`, disabled by `tests/conftest.py`). Earlier reports claiming a passing suite
were only true on machines without a local `.env`.

## 3. Feature reality vs. earlier documentation

Summary only - the full matrix is in `docs/FEATURE_STATUS.md`.

- **Working and tested:** email/password auth with sessions and CSRF, workspaces and RBAC,
  persistent conversations, SSE streaming chat, AI gateway (mock/OpenAI/Gemini), document
  ingestion, hybrid retrieval with citations, code parsing and Q&A, developer workflows, tool
  approvals, security middleware, privacy export/purge.
- **Overstated before:**
  - *Agent sandbox* - `sandbox/runner.py::execute_test_command` never runs a command. It returns
    hard-coded pytest-like output (fails only if a file contains `FAIL_TEST_SIMULATION`). Agent
    "verification" and the "tests passed" status used to gate draft PRs are therefore not real.
  - *Agent task state* - kept in a class-level dict (`services/tasks.py::_tasks`); lost on restart
    and not shared between processes.
  - *Background worker* - the loop only sleeps. Repository sync runs inline inside the HTTP
    request (`api/repositories.py`), so large syncs can hit request timeouts.
  - *Connector OAuth* - frontend callback pages (`connectors/*/callback`) redirect to
    `/connectors` without sending `code`/`state` to the backend, so connecting GitHub/Linear from
    the UI does not complete.
  - *Redis cache* - `core/cache.py` is implemented but unused.
  - *Google login* - `id_token` claims are decoded without JWKS signature verification
    (mitigated, not removed, by the direct TLS token exchange).
- **Missing:** frontend tests of any kind.

## 4. Security and reliability findings

| ID | Severity | Finding | Evidence |
| :--- | :---: | :--- | :--- |
| SEC-01 | High | Simulated sandbox results can make an unverified patch look verified before a draft PR. | `sandbox/runner.py` |
| SEC-02 | Medium | Google `id_token` not signature-verified. | `services/oauth_login.py::_decode_jwt_payload_unverified` |
| SEC-03 | Medium | OAuth `state`/`nonce`/PKCE verifier kept in `sessionStorage` (readable by any script on the origin). | `frontend/src/app/login/page.tsx`, `auth/*/callback` |
| SEC-04 | Low | Command blocking in the sandbox is a substring deny-list; it is not a security boundary. | `sandbox/runner.py` |
| SEC-05 | Low | No dependency audit (`pip-audit`, `npm audit`) in CI. | `.github/workflows/` |
| REL-01 | High | Agent task state in process memory. | `services/tasks.py` |
| REL-02 | High | Worker does not consume `SyncJob` rows; sync is synchronous in the API. | `worker/main.py`, `api/repositories.py` |
| REL-03 | Medium | Metrics are per-process; rate limiter falls back to per-process memory when Redis is down. | `core/metrics.py`, `core/security_middleware.py` |
| TEST-01 | Medium | Tests depended on the local `.env` (fixed). | `tests/conftest.py` |

Controls verified present in code: PBKDF2 password hashing, hashed session tokens, HttpOnly
cookies (`SameSite=None; Secure` in production), HMAC double-submit CSRF, AES-256-GCM connector
token encryption, log secret redaction, SSRF URL guard, security headers, rate limiting, GitHub
webhook HMAC verification, plan-hash bound approvals, workspace-scoped queries with IDOR tests,
and production settings validation (rejects dev secrets, localhost DB, wildcard CORS).

## 5. Database and environment baseline

- Migrations are linear with one head; offline upgrade/downgrade is covered by
  `tests/integration/test_migrations.py`. A live upgrade was not run in this stage.
- PostgreSQL TLS: `DATABASE_SSL_MODE=require` plus `DATABASE_CA_CERT` (file path or inline PEM)
  builds an SSL context for asyncpg; `sslmode` is stripped from the asyncpg URL. A local CA file
  at `backend/certificates/` is git-ignored.
- Redis is optional at runtime: health reports it as unavailable and the rate limiter falls
  back to memory.
- Variables: see `docs/CONFIGURATION.md` and `docs/PRODUCTION_ENV_MATRIX.md`. Required in every
  environment: `DATABASE_URL`, `REDIS_URL`; additionally required in production: `CSRF_SECRET`,
  `CONNECTOR_ENCRYPTION_KEY`, secure cookie settings, explicit `CORS_ORIGINS`, and the API key
  of the selected AI provider.

## 6. Code quality observations

- Lint, format and type checks are clean.
- Large modules worth splitting only if they are touched anyway: `services/conversations.py`
  (669 lines), `services/context_graph.py` (544), and frontend pages `tools` (847), `workflows`
  (762), `chat` (761), `context-graph` (683).
- Each frontend `lib/*.ts` file re-declares `API_BASE_URL`; a shared fetch helper would remove
  duplication when the frontend is reworked.
- The sidebar has 11 entries; the product goal is chat-first with simple navigation.
- Deployment docs overlap (`CONFIGURATION.md`, `ENV_AUDIT.md`, `PRODUCTION_ENV_MATRIX.md`,
  several checklists). Left in place for Phase 05, which owns deployment docs.

## 7. Recommended implementation order

1. **Phase 02 (backend):** persist agent tasks in PostgreSQL; make the worker claim and run
   `SyncJob`s and enqueue sync from the API; replace the simulated sandbox with a real
   subprocess runner with timeouts, an allow-list and output limits (or mark agent execution
   unavailable); verify Google `id_token` signatures; wire the cache only where it pays off.
2. **Phase 03 (frontend):** chat-first layout and simpler navigation; finish connector OAuth
   callbacks; shared API client; loading/empty/error states; basic component tests.
3. **Phase 04:** end-to-end journeys against a real PostgreSQL/Redis, tenant-isolation and OAuth
   state tests, dependency audit in CI.
4. **Phase 05:** live migration and Docker builds, deployment config and doc consolidation,
   checks against real external services where credentials are available.

## 8. Documentation cleanup

Removed because they were stale, duplicated this audit or `FEATURE_STATUS.md`, or contained
claims the code does not support: `API_INTEGRATION_REPORT`, `ARCHITECTURE_AUDIT`,
`BROKEN_FEATURES`, `DEPLOYMENT_AUDIT`, `E2E_TEST_REPORT`, `FEATURE_GAP_MATRIX`, `FRONTEND_UX`,
`IMPLEMENTATION_ROADMAP`, `PRODUCT_AUDIT`, `PRODUCTION_READINESS_REPORT`,
`REDIS_AND_CACHE_AUDIT`, `SECURITY_AUDIT`, `SECURITY_TEST_REPORT`, `TECHNICAL_GUIDE`,
`UX_AUDIT`, `VALIDATION_REPORT` (all `.md`, all recoverable from git history).
`docs/DECISIONS.md` became `docs/decision.md`; `docs/development/*` became `docs/DEVELOPMENT.md`.
