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
- GitHub sign-in keeps state and the PKCE verifier in a signed, `HttpOnly`, 10-minute cookie and
  accepts only verified email addresses.

### Authorization and tenant isolation

- Tenant-owned data is scoped to a workspace. Membership and role (`viewer`, `member`,
  `admin`, `owner`) are checked on the server before a handler runs, and every query filters by
  workspace. Cross-tenant reads and writes are covered by end-to-end tests.
- Every state-changing request made with a session needs an HMAC-signed `X-CSRF-Token`. A test
  fails if any such route lacks the check.
- CORS allows credentials only for configured origins; production rejects `*` and localhost.

### Secrets

- GitHub tokens are encrypted with AES-256-GCM (`CONNECTOR_ENCRYPTION_KEY`) before
  they are stored, and passed to git through its environment only.
- Production refuses to start with development secrets, secrets under 32 characters, the mock AI
  provider, `DEBUG=true`, a non-TLS database or non-HTTPS OAuth redirects.
- Logs redact bearer tokens, provider keys and passwords. Prompts, OAuth tokens and file contents
  are not logged. The Gemini key is sent in a header, never in a URL.
- Public frontend variables are `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_APP_URL`.
- CI runs a Gitleaks secret scan on pushes and pull requests to `main`.

### AI and agent safety

- Repository content reaches the model as delimited data that is marked as untrusted. The exploration
  tools are read-only and limited to one repository.
- Nothing is written without approval by an admin. Approvals are bound to the hash of the plan and of
  the patch; a change to either invalidates them.
- Edits are limited to files named in the plan, inside a temporary checkout with path checks. A patch
  that contains a secret cannot be published.
- Repository code runs only with `SANDBOX_MODE=docker`, in containers with an unprivileged user, no
  capabilities, a read-only root filesystem, resource limits and no credentials or host mounts. Tests
  have no network; dependency installation does.
- Pull requests are drafts on a new branch. Nothing is merged or pushed to an existing branch.

### Input handling

- Request bodies are validated with Pydantic. All SQL goes through the ORM or bound parameters.
- Model output is rendered by a Markdown renderer that emits no raw HTML, and links
  are limited to safe schemes.
- GitHub webhooks require a valid `X-Hub-Signature-256`; an empty secret rejects every delivery, and
  repeated deliveries are ignored.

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
| Email addresses | Password accounts do not verify their email address, and GitHub sign-in links to the account with the same address. Someone who registers another person's address first would share that account. |
| Prompt injection | Delimiting reduces but does not remove the risk that code or pull requests influence a model. Approvals and the sandbox limit the effect; review plans and patches. |
| Sandbox | Containers share the host kernel, and the worker's Docker socket is equivalent to root. Use a dedicated host or gVisor. Dependency installation can reach the network. |
| Usage accounting | Tokens generated before a client disconnects mid-stream are not recorded. |
| Headers | No Content-Security-Policy yet. `X-XSS-Protection` is still sent although browsers ignore it. |
| Rate-limit fallback | When Redis is down, counters are kept in process memory, one key per client IP. |
| Metrics | `GET /metrics` is unauthenticated. It exposes only per-process job counters. |

## Dependencies

`pip-audit` on `backend/uv.lock` and `npm audit` on the frontend reported no known
vulnerabilities at the last check. To rerun them, see
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md#verify).
