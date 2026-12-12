# Security

## Reporting a vulnerability

Please do **not** open a public GitHub issue for a security problem. Email the maintainer at
`rajpatel7807@gmail.com` with a description, steps to reproduce, the affected component and the
likely impact. You should get an acknowledgement within 48 hours.

Kontexa is a student project. It has had a code review and targeted tests, but no formal
penetration test or third-party assessment.

## Security model

### Authentication

- Passwords are hashed with PBKDF2-HMAC-SHA256 (600,000 iterations) in a worker thread. Unknown
  emails are hashed against a dummy value so response times do not reveal which accounts exist.
- Sessions are 256-bit random tokens in an `HttpOnly` cookie. Only the token's SHA-256 hash is
  stored. Logout revokes the session on the server. In production cookies are
  `Secure; SameSite=None`.
- Google and GitHub sign-in keep state, nonce and the PKCE verifier in a signed, `HttpOnly`,
  10-minute cookie. Google ID tokens are verified against Google's keys (signature, issuer,
  audience, expiry, nonce).

### Authorization and tenant isolation

- Every tenant-owned row carries a `workspace_id`. Membership and role (`viewer`, `member`,
  `admin`, `owner`) are checked on the server before a handler runs, and every query filters by
  workspace. Cross-tenant reads and writes are covered by end-to-end tests.
- Every state-changing request made with a session needs an HMAC-signed `X-CSRF-Token`. A test
  fails if any such route lacks the check.
- CORS allows credentials only for configured origins; production rejects `*` and localhost.

### Secrets

- GitHub and Linear tokens are encrypted with AES-256-GCM (`CONNECTOR_ENCRYPTION_KEY`) before
  they are stored.
- Production refuses to start with development secrets, secrets under 32 characters, the mock AI
  provider, `DEBUG=true`, a non-TLS database or non-HTTPS OAuth redirects.
- Logs redact bearer tokens, provider keys and passwords. Prompts, OAuth tokens and file contents
  are not logged. The Gemini key is sent in a header, never in a URL.
- The only public frontend variable is `NEXT_PUBLIC_API_URL`.
- CI runs a Gitleaks secret scan on pushes and pull requests to `main`.

### AI and agent safety

- Retrieved documents and code are passed to the model as delimited, untrusted context.
- The agent never writes without approval. An approval is bound to the hash of the exact plan the
  developer saw; any change to the plan invalidates it.
- Generated patches are only parsed for syntax. Nothing generated is executed on the server, and
  patch paths are resolved inside a temporary directory with secret-looking files blocked.
- Pull requests are opened as drafts on a new branch. Nothing is merged or pushed to a default
  branch.

### Input handling

- Request bodies are validated with Pydantic. All SQL goes through the ORM or bound parameters.
- Uploads are checked against an extension allowlist, a 25 MB limit, an empty-file check and an
  executable-signature check. Uploaded files are never executed.
- Model output and documents are rendered by a Markdown renderer that emits no raw HTML, and links
  are limited to safe schemes.
- GitHub webhooks require a valid `X-Hub-Signature-256`; an empty secret rejects every delivery.

### Transport and headers

- The API sets `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`,
  `Permissions-Policy` and, in production, HSTS; `frontend/next.config.ts` sets the first three for the frontend.
- Requests are rate limited per client IP, with a stricter limit on login, registration and
  OAuth.

## Known gaps

| Area | Gap |
| :--- | :--- |
| Rate limiting | Behind Render's proxy, `FORWARDED_ALLOW_IPS` must list the proxy range or every user shares one limit. Not verified on Render. |
| AI usage | No per-user or per-workspace quota; usage is limited only by the rate limiter. |
| API surface | Routers are mounted under `/api/v1` and also without the prefix, for backward compatibility. The same checks apply to both. |
| Documents | Listing documents with another workspace's project id returns an empty list instead of 404. No data is exposed. |
| Webhooks | Concurrent duplicate deliveries can queue two sync jobs. Harmless because syncs are incremental. |
| Usage accounting | Tokens generated before a client disconnects mid-stream are not recorded. |
| Headers | No Content-Security-Policy yet. `X-XSS-Protection` is still sent although browsers ignore it. |
| Rate-limit fallback | When Redis is down, counters are kept in process memory, one key per client IP. |
| Metrics | `GET /metrics` is unauthenticated. It exposes only per-process job counters. |

## Dependencies

`pip-audit` on `backend/uv.lock` and `npm audit` on the frontend reported no known
vulnerabilities at the last check. To rerun them, see
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md#verify).
