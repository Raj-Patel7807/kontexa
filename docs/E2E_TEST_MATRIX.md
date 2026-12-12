# End-to-End Test Matrix

What each user journey is checked by, where it ran and what happened (2026-12-12).

**Status**
- **PASS:** ran and passed.
- **FAIL:** ran and failed.
- **BLOCKED:** cannot run without external credentials or infrastructure.
- **NOT RUN:** possible here, but not done.

## Environments

| Id | Environment |
| :- | :--- |
| U | Backend unit tests with no services: `cd backend && uv run pytest` (PostgreSQL tests skip). Windows 11, Python 3.12, uv 0.13.7. |
| P | Same suite against disposable `pgvector/pgvector:pg16` and `redis:7-alpine` containers, migrated to head: `KONTEXA_TEST_DATABASE_URL=… DATABASE_URL=… REDIS_URL=… uv run pytest` |
| B | Production frontend build (`next start`) and a local backend (`APP_ENV=development`, mock AI, the same containers), driven in Chromium with Playwright |
| F | Frontend unit tests: `cd frontend && npm test` (Node 22 `node --test`) |
| CI | `.github/workflows/backend.yml` and `frontend.yml`. Defined but **not run on GitHub**, because nothing was pushed; the steps were reproduced locally. |

The mock AI provider produces fixed text and pseudo-random embeddings. Nothing calls Google, GitHub, Linear or Gemini.

## Journeys

| Journey | Test / method | Env | Status | Limitations |
| :--- | :--- | :-: | :-: | :--- |
| Register, login, logout, session expiry | `test_e2e_journeys_postgres.py::test_session_lifecycle_login_logout_and_expiry`; `test_auth.py` | P, U | PASS | — |
| Session expiry in the UI | Expire the session in the DB, open `/settings`: redirected to `/login?next=/settings`, then back to Settings after sign-in | B | PASS | The "session expired" notice only appears when a 401 arrives mid-session, not on a fresh page load |
| Workspace creation, switching, membership and roles | `::test_membership_roles_and_switching`; `test_workspaces.py` | P, U | PASS | — |
| Chat create, stream, persist, idempotent retry | `::test_chat_streams_persists_and_replays_retries`; `test_chat_streaming.py` | P, U | PASS | — |
| Chat in the UI: multiline send, stream, reload by `?c=` | Playwright script | B | PASS | — |
| Stream cancellation / client disconnect | `test_client_disconnect_keeps_prompt_and_drops_partial_reply` | U | PASS | Service level; the Stop button was not exercised live (the mock replies at once) |
| Stream denied for non-members before 200 | `test_stream_denial_is_a_status_code_not_a_broken_stream`; E2E cross-tenant | U, P | PASS | — |
| Document upload, ingestion, embedding stored | `::test_documents_ingest_embed_retrieve_and_reject` (checks `embedding IS NOT NULL` in pgvector) | P | PASS | Mock embeddings |
| Processing failure (unsupported file) | Same test: 422 and no document stored; `test_knowledge_ingestion.py` | P, U | PASS | — |
| Hybrid retrieval and citation correctness | Same test: citations point only at the right document and project, and include the matched snippet | P | PASS | Lexical match; semantic ranking with real embeddings not verified |
| GitHub OAuth, repository selection, sync | `test_connectors.py`, `test_repository_sync.py`, `test_sync_postgres.py` (mocked GitHub transport) | U, P | PASS | Live GitHub **BLOCKED** (needs an OAuth app and credentials) |
| Linear OAuth | `test_connectors.py` (mocked) | U | PASS | Live Linear **BLOCKED** |
| Linear team selection and synchronization | — | — | NOT RUN | **Not implemented:** issues are fetched only for the context graph; there is no team selection, stored sync or Linear webhook route |
| Webhook verification and duplicate delivery | `test_github_webhook_hmac_signature_validation`, `test_push_webhook_queues_each_linked_copy_once` | U | PASS | Concurrent duplicates can queue twice (SECURITY_REVIEW O6) |
| Worker claiming, retry, dead letter, lease recovery | `test_worker_postgres.py`, `test_worker.py`, `test_observability_reliability.py` | P, U | PASS | — |
| Worker start/stop and database outage | `test_worker_start_and_stop_lifecycle`, `test_worker_survives_database_outage` | U | PASS | Process signals on the real platform not tested |
| Agent plan, approval, rejection, sandbox, patch checks | `test_agent_tasks.py`, `test_tools_and_approvals.py` | U | PASS | Patches are syntax-checked, never executed (ADR-022) |
| Cross-tenant denial for every workspace resource | `::test_cross_tenant_access_is_denied`: 13 reads, 6 writes and mixed-id paths | P | PASS | — |
| CSRF on every session mutation | `test_csrf_coverage.py` (walks all routes) | U | PASS | — |
| Google / GitHub login | `test_oauth_login.py` (JWKS, state cookie, PKCE) | U | PASS | Live providers **BLOCKED** |

## Reliability and failure

| Check | Method | Env | Status |
| :--- | :--- | :-: | :-: |
| Fresh migration, full downgrade, re-upgrade | `alembic upgrade head && alembic downgrade base && alembic upgrade head` on an empty database | P | PASS |
| Upgrade from the previous schema with data | Downgrade to 0004, insert a workspace and a pending job, upgrade: the row is kept and the job stays claimable (`run_after` NULL) | P | PASS |
| Transaction rollback | `test_get_db_commits_on_success_and_rolls_back_on_error`; E2E CSRF refusal stores nothing | U, P | PASS |
| Database / Redis unavailable | Health reports unavailable (`test_dependency_timeout_reports_unavailable`, `test_unexpected_check_errors_report_unavailable`); the rate limiter falls back to memory; the suite passes with no services | U | PASS |
| Duplicate jobs, expired leases, retry limits, dead letter | `test_worker_postgres.py`, `test_failed_job_is_retried_with_backoff_then_dead_lettered` | P, U | PASS |
| Provider timeout, rate limit, malformed reply | `test_ai_gateway_retry_on_transient_error`, `test_openai_adapter_error_mapping`, `test_malformed_json_raises_provider_error`, `test_stream_message_error_handling_safe_message` | U | PASS |
| Token revocation and provider API failure | `test_connector_service_oauth_and_disconnect_lifecycle` (mocked) | U | PASS |
| API unreachable from the browser | Requests to the API aborted: "Cannot reach the Kontexa API", and Try again recovers | B | PASS |

## Frontend quality (environment B, 2026-12-12)

| Check | Result |
| :--- | :--- |
| 23 full page loads across all 10 app pages and 3 redirects | No console errors, page errors or hydration warnings |
| Keyboard | The first Tab reaches the skip link, which now moves focus into `main` (fixed in `c2fa5d1`). Visible focus outline. Dialog traps focus, closes on Escape and returns focus to its opener. Enter submits login. |
| Reduced motion | Transitions drop to ~0 s with `prefers-reduced-motion: reduce` |
| Responsive (390 px) | No horizontal overflow on Chat, Knowledge, Connections, Settings and Tools. The navigation drawer opens and closes on Escape. |
| Offline | The banner appears when offline and clears when back online |
| Production build | `npm run build`: 23/23 pages; `npm test`: 18/18; lint and typecheck clean |
| Rate limit under browsing | Found and fixed `/auth/me` being limited at 20/min (`8c577cb`). About 30 scripted full page loads in under a minute still reach the general limit of 120 requests/min, which needs a far faster pace than people browse. |

## Not covered

- Live external providers (Google, GitHub, Linear, Gemini) are **BLOCKED** without credentials.
- Deployed infrastructure (Render, Vercel, Aiven) is **BLOCKED** until the deployment phase.
- The GitHub Actions workflows have **NOT RUN** on GitHub, because nothing was pushed.
- There is no automated browser test suite. The browser checks above were scripted by hand and are not in the repository.
- No load, soak or penetration testing.
