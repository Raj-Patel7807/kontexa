# Production Deployment

How to deploy Kontexa. Nothing here has been run against the hosted services yet; see
[FINAL_RELEASE_REPORT.md](FINAL_RELEASE_REPORT.md) for what was verified locally. Day-to-day
operations, backups and recovery are in [OPERATIONS_RUNBOOK.md](OPERATIONS_RUNBOOK.md).

## Architecture

| Part | Where | Notes |
| :--- | :--- | :--- |
| Frontend | Vercel, project root `frontend/` | Next.js 16. The browser calls the API directly at `NEXT_PUBLIC_API_URL`. |
| API | Render web service `kontexa-api` (`render.yaml`) | FastAPI, uvicorn, port 8000. Health check `/ready`. Runs migrations before each deploy. |
| Worker | Render background worker `kontexa-worker` | Same image, `python -m kontexa.worker.main`. Claims `sync_jobs` from PostgreSQL. |
| Database | Aiven PostgreSQL 16 with `pgvector` | TLS required, verified against the Aiven CA. |
| Redis | Any TLS Redis (`rediss://`) | Rate-limit counters. Required for `/ready` to pass. |
| AI | Gemini API | Chat `gemini-3.6-flash`, embeddings `gemini-embedding-2` at 1536 dimensions. |

The frontend runs on another origin, so session cookies are `Secure; SameSite=None`, and every
state-changing request carries a CSRF token. Both settings are forced in production.

## Images

Both images are built from the repository root (the build context is `.`; `.dockerignore`
keeps `.env` files, `node_modules`, build output and `tmp/` out of it).

- `infrastructure/docker/backend.Dockerfile`: a builder stage installs the locked runtime
  dependencies (`uv sync --frozen --no-dev`) into `/opt/venv`. The runtime stage is
  `python:3.12-slim`, runs as uid 1001 and has no uv, compilers or dev tools. The default command is
  `uvicorn … --proxy-headers --timeout-graceful-shutdown 25`, with uvicorn as PID 1 so SIGTERM
  reaches it. Migrations: `alembic upgrade head`. Worker: `python -m kontexa.worker.main`.
- `infrastructure/docker/frontend.Dockerfile`: Node 22, standalone output, uid 1001.
  `NEXT_PUBLIC_API_URL` is a build argument because Next.js bakes it into the client bundle.
  Vercel does not use this image.

## Before the first deploy

1. **Aiven**: create a PostgreSQL 16 service in Render's region. Run
   `CREATE EXTENSION IF NOT EXISTS vector;` (the first migration also does this, but it needs the
   right privilege). Copy the connection URL and the CA certificate. Turn on backups (see the runbook).
2. **Redis**: create a TLS Redis and copy its `rediss://` URL.
3. **Gemini**: create an API key in Google AI Studio, restricted to the Gemini API. Unrestricted
   standard keys are rejected.
4. **Secrets**: generate each one separately, for example `python -c "import secrets; print(secrets.token_urlsafe(48))"`:
   `CSRF_SECRET`, `CONNECTOR_ENCRYPTION_KEY`, `GITHUB_WEBHOOK_SECRET`. Production refuses values
   under 32 characters and the development defaults.
5. **OAuth apps** (only for the providers you enable). Register these callbacks on the
   **frontend** origin:
   - Google login: `https://<frontend>/auth/google/callback`
   - GitHub login: `https://<frontend>/auth/github/callback`
   - GitHub connector: `https://<frontend>/connectors/github/callback`
   - Linear connector: `https://<frontend>/connectors/linear/callback`
6. **GitHub webhook** (optional): `https://<api>/api/v1/webhooks/github`, content type JSON,
   secret `GITHUB_WEBHOOK_SECRET`, push events.

## Deploy

1. **Render**: create a Blueprint from `render.yaml`. Fill in every `sync: false` value
   (table below). The API's pre-deploy command runs `alembic upgrade head`. If it fails, the
   deploy stops and the old version keeps serving.
2. Wait for `kontexa-api` to pass `/ready`, then check that the worker's log shows
   `Worker service ready for background jobs.`
3. **Vercel**: import the repository with root directory `frontend/`. Set `NEXT_PUBLIC_API_URL`
   to the API origin, then deploy. Security headers come from `next.config.ts`.
4. Set `CORS_ORIGINS` on the API to the exact Vercel origin, and redeploy the API if it changed.
5. Smoke test:
   - `curl https://<api>/ready` returns 200, with database and redis `ok`.
   - Register, sign in, create a workspace and project, then upload a text file in Knowledge.
   - Ask a question and check that the answer lists the file as a source.
   - Send a chat message and check that the reply streams.

## Environment variables

Values are never committed. "API" and "Worker" mean the Render services; both load the same validated
settings, so the worker needs the shared secrets too.

| Variable | Service | Required | Notes |
| :--- | :--- | :---: | :--- |
| `APP_ENV` | API, Worker | yes | `production` (set in `render.yaml`). Turns on the production checks. |
| `DEBUG` | API, Worker | yes | `false`. |
| `DATABASE_URL` | API, Worker | yes | `postgresql+asyncpg://…` from Aiven. |
| `DATABASE_SSL_MODE` | API, Worker | yes | `require` (enforced). |
| `DATABASE_CA_CERT` | API, Worker | yes for Aiven | PEM content (or a file path). Without it the certificate check uses the system CAs and fails, so the service will not start. |
| `DATABASE_POOL_SIZE`, `DATABASE_MAX_OVERFLOW` | API, Worker | no | Defaults 5 and 10, per process. Keep the total under the Aiven plan's connection limit. |
| `REDIS_URL` | API, Worker | yes | `rediss://…`. |
| `CSRF_SECRET` | API, Worker | yes | 32+ characters. Rotating it invalidates outstanding CSRF tokens only. |
| `CONNECTOR_ENCRYPTION_KEY` | API, Worker | yes | 32+ characters. Encrypts stored OAuth tokens. Rotating it makes them unreadable, so users must reconnect. |
| `GITHUB_WEBHOOK_SECRET` | API, Worker | yes | 32+ characters recommended. The default is refused. |
| `CORS_ORIGINS` | API, Worker | yes | JSON list with the exact frontend origin, for example `["https://app.example"]`. |
| `AI_DEFAULT_PROVIDER` | API, Worker | yes | `gemini` (`mock` is refused in production). |
| `GEMINI_API_KEY` | API, Worker | yes | Sent in the `x-goog-api-key` header only. |
| `GEMINI_MODEL`, `GEMINI_EMBEDDING_MODEL` | API, Worker | no | Defaults `gemini-3.6-flash` and `gemini-embedding-2`. The embedding size must stay 1536 to match the vector column. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | API | for Google login | The redirect must be public `https://`. |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GITHUB_LOGIN_REDIRECT_URI`, `GITHUB_REDIRECT_URI` | API | for GitHub | Both redirects must be public `https://`. |
| `LINEAR_CLIENT_ID`, `LINEAR_CLIENT_SECRET`, `LINEAR_REDIRECT_URI` | API | for Linear | As above. `LINEAR_WEBHOOK_SECRET` is reserved; there is no Linear webhook endpoint. |
| `FORWARDED_ALLOW_IPS` | API | yes | Proxy addresses uvicorn trusts for `X-Forwarded-For`. Without it, every user shares one rate-limit bucket. Use the platform's proxy range, never `*` on a publicly reachable port. |
| `LOG_LEVEL` | API, Worker | no | Default `INFO`. |
| `SESSION_MAX_AGE_SECONDS` | API | no | Default 30 days. |
| `NEXT_PUBLIC_API_URL` | Frontend | yes | API origin. Public; set at build time. |
| `BACKEND_URL` | Frontend (Docker only) | no | Adds a `/api/*` rewrite for self-hosting. Leave unset on Vercel. |

`NEXT_PUBLIC_APP_URL` and `NEXT_PUBLIC_APP_ENV` appear in `frontend/.env.example`, but the code does not read them.

## Startup refuses unsafe configuration

With `APP_ENV=production` the settings model stops the process before it serves anything if any of these is true:
- `DEBUG` is on.
- `DATABASE_SSL_MODE` is not `require`.
- `CSRF_SECRET`, `CONNECTOR_ENCRYPTION_KEY` or `GITHUB_WEBHOOK_SECRET` is still the development default.
- A secret is shorter than 32 characters.
- A configured OAuth provider has a non-HTTPS or localhost redirect.
- `AI_DEFAULT_PROVIDER` is `mock`.
- `CORS_ORIGINS` contains localhost or `*`.
- `DATABASE_URL` points at localhost.

This was checked by loading the settings in the production image with each Render service's variables.
