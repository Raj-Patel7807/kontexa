# Security Review

Code review and targeted testing done during the integration and security phase, and updated in the
production phase (2026-12-12).
**This is not a formal penetration test.** No external scanner, fuzzing campaign or third-party
assessment was run. Findings come from reading the code, automated tests, local browser testing
and dependency audits.

Severity: **Critical** (remote compromise), **High** (a missing control on a sensitive path, or
secret exposure), **Medium** (a weakness that needs an unlikely precondition or that limits
availability), **Low** (hardening or hygiene).

## 1. Fixed

| # | Severity | Finding | Fix | Evidence |
| :- | :---: | :--- | :--- | :--- |
| F1 | Critical | `next` 16.3.0 was in the range of advisories for 16.0.0–16.4.4, including remote code execution on Windows hosts and in image optimization. | Upgraded to 16.4.6 (same major version) | `cffe6ec`; `npm audit` reports 0 vulnerabilities |
| F2 | High | `sharp` (libheif, librsvg) and `source-map-js` advisories, pulled in by Next and PostCSS. | `npm audit fix` | `cffe6ec` |
| F3 | High | 15 authenticated POST routes had no CSRF check: tool execution, approval requests and decisions, task plan and approve, draft PR creation, developer workflows, AI completions and embeddings. Any `Authorization: Bearer …` header also switched CSRF off while the cookie still authenticated the request. Production uses `SameSite=None`, so the token is the only CSRF defence there. These routes all require a JSON body, and FastAPI rejects `text/plain` and form bodies with 422, so a simple cross-site request could not reach them; that held only while CORS stayed strict. | `require_csrf` on every such route. The bearer skip now applies only when no session cookie is present. A test walks all routes and fails on any session mutation without CSRF. | `d0c919d`; `test_csrf_coverage.py`, `test_bearer_header_does_not_skip_csrf_for_cookie_sessions` |
| F4 | High | The Gemini API key was sent as `?key=` in the URL. httpx logs every request URL at INFO, the root logger runs at INFO, and redaction ignored non-string log arguments such as `httpx.URL` and did not recognise Google keys. Production logs would have held the key in clear. | Key sent in the `x-goog-api-key` header. Redaction covers `AIza…` keys, `key=` query parameters and non-string arguments. httpx and httpcore log at WARNING. | `3ce2aaa`; `TestGeminiCredentialHandling`, `test_google_keys_and_url_objects_are_redacted` |
| F5 | Medium | Passwords were hashed with PBKDF2-SHA256 at 100k iterations, synchronously on the event loop. Unknown emails skipped hashing, which created a timing difference. Deactivated accounts were revealed before the password was checked. | 600k iterations (old hashes still verify), hashing in a worker thread, a dummy hash for unknown emails, and the password checked before the account status. | `dca2265`; `test_login_hides_unknown_and_deactivated_accounts`, `test_hashes_with_older_iteration_counts_still_verify` |
| F6 | Medium | The SSE chat stream checked access inside the generator, after a 200 had been sent. Non-members got a broken stream rather than 403/404. No data leaked and nothing was written. | Checks run before `StreamingResponse` is returned. | `68487c6`; `test_stream_denial_is_a_status_code_not_a_broken_stream`, E2E cross-tenant test |
| F7 | Medium | Every `/auth/*` path shared the 20-per-minute bucket, including `/auth/me` and `/auth/csrf`, which run on every page load. Ordinary browsing locked users out with 429. | The strict bucket applies only to login, register and OAuth init/callback. | `8c577cb`; found in a browser run, `test_session_reads_use_the_general_limit` |
| F8 | Low | The rate limiter's `try` also wrapped the handler, so a handler error called `call_next` again. Current Starlette refuses to run it twice, so the handler ran once. The Redis client had no timeouts, so an unreachable Redis could stall requests. | Only the Redis calls are guarded; 2 s connect and read timeouts. | `6b3da0d` |
| F9 | Low | Rejected uploads (bad type, oversize, empty, executable signature, unreadable) returned 500. | 422 | `8f8c268`; E2E documents test |
| F10 | Low | Health probes raised on unexpected driver errors (500) instead of reporting a dependency as unavailable. | Any failing check is reported as unavailable. | `1df354a` |
| F11 | Low | `backend/data/` (user uploads from the local storage adapter) was not git-ignored. | Ignored. | `a597a45` |
| F12 | Low | `certifi` PYSEC-2026-4320. | Upgraded in the lockfile only. | `f33034d`; pip-audit reports no known vulnerabilities |
| F13 | Low | `GET /ai/health` triggered an outbound provider call without authentication. | Requires sign-in. | `d0c919d` |
| F14 | High | Production accepted the public default `GITHUB_WEBHOOK_SECRET`, which is in the repository, so anyone could forge signed webhooks. Secrets of any length were accepted, and OAuth redirects could point at localhost or plain HTTP. | Production start refuses the default webhook secret, `CSRF_SECRET` and `CONNECTOR_ENCRYPTION_KEY` under 32 characters, and non-HTTPS or localhost redirects for any configured OAuth provider. | `b040b81`; `test_config.py` |
| F15 | Medium | Under `render.yaml` the worker had no `GITHUB_WEBHOOK_SECRET`, so with F14 it would refuse to start in production. The API was not asked for the Google client or any redirect URI. | Both services list every key they need. | `96fdc71`; settings loaded in the production image with each service's variables |
| F16 | Low | Self-hosted frontend containers sent no security headers (was O8). | Headers are set in `next.config.ts` for every host. | `5b5b9d2`; checked with `curl -I` against the image |
| F17 | Low | The backend image ran as root, with dev tools and uv. | Multi-stage build; runtime runs as uid 1001 with locked runtime dependencies only. | `80ead78`; `id -u` = 1001, no pytest, ruff or uv in the image |

## 2. Open (medium / low), with remediation plan

| # | Severity | Finding | Rationale / plan |
| :- | :---: | :--- | :--- |
| O1 | Medium | The rate limiter keys on the client address uvicorn reports. Behind Render's proxy that address is the proxy itself unless `FORWARDED_ALLOW_IPS` lists the proxy, so every user would share one budget. | The image now runs uvicorn with `--proxy-headers`, and `render.yaml` asks for `FORWARDED_ALLOW_IPS`. The operator must still set it to the platform proxy range (never `*` on a public port). This is NOT VERIFIED on Render. |
| O2 | Medium | No per-user or per-workspace AI quota. Any signed-in user can call `/ai/completions` and chat as often as the rate limit allows. | Acceptable for a student deployment. Add a daily token budget per workspace using the existing `ai_usage` records if usage grows. |
| O3 | Low | Every router is also mounted without the `/api/v1` prefix, which doubles the API surface. The same dependencies apply. The root OAuth callbacks fail closed because the state cookie is scoped to `/api/v1/auth`. | Keep `/webhooks/github` and remove the other root mounts once no client uses them. |
| O4 | Low | The SSRF guard `validate_external_url` is not used. Every outbound host is a fixed provider endpoint, and no user-supplied URL is fetched. | Use the guard if a feature ever fetches user-supplied URLs. |
| O5 | Low | Listing documents with another workspace's project id returns an empty list instead of 404. No data is exposed because the query filters on both workspace and project. | Validate project ownership in `list_documents`. |
| O6 | Low | Concurrent duplicate webhook deliveries could queue two sync jobs, because deduplication runs in Python without a unique constraint. Sequential duplicates are reused (tested). | Harmless because indexing is incremental. A partial unique index on active jobs would close it. |
| O7 | Low | A client disconnect mid-stream does not record the tokens already generated. | Under-counts cost only. Record partial usage in a `finally` block if accounting must be exact. |
| O8 | Low | The frontend has no Content Security Policy (the header half of this finding is fixed, F16). | Add a CSP once inline scripts are accounted for. |
| O9 | Low | `X-XSS-Protection` is deprecated. | Harmless; remove it when the headers are next touched. |
| O10 | Low | The in-memory rate-limit fallback keeps one key per client IP for the life of the process. | Bounded by the number of distinct IPs; acceptable while Redis is normally present. |
| O11 | Low | `GET /metrics` is unauthenticated. It exposes only per-process job and cache counters. | Restrict it at the platform or with a token if labels ever carry tenant data. |

## 3. Reviewed with no issue found

- **Sessions.**
  - Tokens are 256-bit random values; only their SHA-256 hash is stored.
  - Cookies are `HttpOnly`. In production `Secure` and `SameSite=None` are forced.
  - Logout revokes the session server-side, and expired sessions are rejected. Both are covered by the E2E test.
- **OAuth.**
  - State, nonce and PKCE are held in a signed, HttpOnly, 10-minute cookie.
  - Google ID tokens are checked against the JWKS (RS256, issuer, audience, expiry, nonce).
  - Connector state is signed and bound to the workspace, user and provider (`test_oauth_login.py`, `test_connectors.py`).
- **CORS.** Credentials are allowed only for configured origins. Production validation rejects `*` and localhost origins.
- **Tenant isolation.** For every workspace resource, another user gets 403 or 404 on reads and writes (E2E `test_cross_tenant_access_is_denied`). The membership roles are enforced (E2E `test_membership_roles_and_switching`).
- **SQL.** All queries use the ORM or bound parameters. No string-built SQL was found.
- **XSS.** Markdown is rendered without HTML and links are limited to an allowlist (ADR-025). There is no `dangerouslySetInnerHTML` in the frontend.
- **Uploads.**
  - Uploads are checked against an extension allowlist, a 25 MB limit, an empty-file check and an executable-signature heuristic.
  - Files are stored under workspace/project folders with a random prefix, using only the file's base name.
  - Nothing that is uploaded is executed.
- **Path traversal and command injection.**
  - The agent sandbox resolves every path inside its temporary root and blocks secret-looking files.
  - There are no `subprocess`, `eval` or `pickle` calls in application code.
  - Generated code is only parsed, never run (ADR-022).
- **Webhooks.** An HMAC signature is required, and an empty secret rejects every delivery.
- **Secrets.**
  - Connector tokens are encrypted with AES-256-GCM.
  - The unhandled-error response is generic.
  - The client bundle contains no server secret names or token patterns; the only public variable is `NEXT_PUBLIC_API_URL`.
- **Dependencies.** pip-audit on `uv.lock` found no known vulnerabilities, and `npm audit` (production and dev) found 0. Both now run in CI.
