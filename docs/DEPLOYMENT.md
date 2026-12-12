# Deployment and Operations

How to deploy and run Kontexa in production. **Kontexa is not deployed.** The configuration
below (`render.yaml`, `frontend/vercel.json`, the Dockerfiles) exists and the production images
have been built and run locally, but nothing has been run against Render, Vercel or Aiven yet.
Local setup is in [DEVELOPMENT.md](DEVELOPMENT.md).

## Target architecture

| Part | Where | Notes |
| :--- | :--- | :--- |
| Frontend | Vercel, project root `frontend/` | Next.js 16. The browser calls the API directly at `NEXT_PUBLIC_API_URL`. |
| API | Render web service `kontexa-api` (`render.yaml`) | FastAPI, uvicorn, port 8000. Health check `/ready`. Runs migrations before each deploy. |
| Worker | Render background worker `kontexa-worker` | Same image, `python -m kontexa.worker.main`. Claims `sync_jobs` from PostgreSQL. |
| Database | Aiven PostgreSQL 16 with `pgvector` | TLS required, verified against the Aiven CA. |
| Redis | Any TLS Redis (`rediss://`) | Rate-limit counters. Required for `/ready` to pass. |
| AI | Gemini API | Chat `gemini-3.6-flash`, embeddings `gemini-embedding-2` at 1536 dimensions. |

The frontend runs on another origin, so session cookies are `Secure; SameSite=None`, and every
state-changing request carries a CSRF token.

## Images

Both images are built from the repository root (the build context is `.`; the root
`.dockerignore` keeps `.env` files, `node_modules`, build output and `tmp/` out of it).

- `infrastructure/docker/backend.Dockerfile`: a builder stage installs the locked runtime
  dependencies (`uv sync --frozen --no-dev`) into `/opt/venv`. The runtime stage is
  `python:3.12-slim`, runs as uid 1001 and has no uv, compilers or dev tools. The default command
  is `uvicorn … --proxy-headers --timeout-graceful-shutdown 25`, with uvicorn as PID 1 so SIGTERM
  reaches it. Migrations: `alembic upgrade head`. Worker: `python -m kontexa.worker.main`.
- `infrastructure/docker/frontend.Dockerfile`: Node 22, standalone output, uid 1001.
  `NEXT_PUBLIC_API_URL` is a build argument because Next.js bakes it into the client bundle.
  Vercel does not use this image.

## Before the first deploy

1. **Aiven**: create a PostgreSQL 16 service in Render's region. Run
   `CREATE EXTENSION IF NOT EXISTS vector;` (the first migration also does this, but it needs the
   right privilege). Copy the connection URL and the CA certificate. Turn on backups.
2. **Redis**: create a TLS Redis and copy its `rediss://` URL.
3. **Gemini**: create an API key in Google AI Studio, restricted to the Gemini API.
4. **Secrets**: generate each one separately, for example
   `python -c "import secrets; print(secrets.token_urlsafe(48))"`: `CSRF_SECRET`,
   `CONNECTOR_ENCRYPTION_KEY`, `GITHUB_WEBHOOK_SECRET`.
5. **OAuth apps** (only for the providers you enable). All callbacks are pages on the
   **frontend** origin:
   - Google login: add `https://<frontend>/auth/google/callback` as an authorized redirect URI.
   - GitHub login and connector: one GitHub OAuth app serves both. It has a single
     "Authorization callback URL"; set it to `https://<frontend>` with no path. GitHub then accepts
     `GITHUB_LOGIN_REDIRECT_URI` (`https://<frontend>/auth/github/callback`) and
     `GITHUB_REDIRECT_URI` (`https://<frontend>/connectors/github/callback`), because both are
     below it. Registering one of the full paths instead makes the other fail with "The
     redirect_uri is not associated with this application". The API refuses to start if the two
     variables use different origins.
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
   to the API origin and `NEXT_PUBLIC_APP_URL` to the Vercel origin, then deploy. Security
   headers come from `next.config.ts`.
4. Set `CORS_ORIGINS` on the API to the exact Vercel origin, and redeploy the API if it changed.
5. Smoke test:
   - `curl https://<api>/ready` returns 200, with database and redis `ok`.
   - Register, sign in, create a workspace and project, then upload a text file in Knowledge.
   - Ask a question and check that the answer lists the file as a source.
   - Send a chat message and check that the reply streams.

## Configuration

Values are never committed. `backend/.env.example` and `frontend/.env.example` describe every
variable. "API" and "Worker" mean the Render services; both load the same validated settings, so
the worker needs the shared secrets too.

| Variable | Service | Required | Notes |
| :--- | :--- | :---: | :--- |
| `APP_ENV` | API, Worker | yes | `production` (set in `render.yaml`). Turns on the production checks. |
| `DEBUG` | API, Worker | yes | `false`. |
| `DATABASE_URL` | API, Worker | yes | `postgresql+asyncpg://…` from Aiven. |
| `DATABASE_SSL_MODE` | API, Worker | yes | `require` (enforced). |
| `DATABASE_CA_CERT` | API, Worker | yes for Aiven | PEM content or a file path. Without it the certificate check fails and the service will not start. |
| `DATABASE_POOL_SIZE`, `DATABASE_MAX_OVERFLOW` | API, Worker | no | Defaults 5 and 10, per process. Keep the total under the Aiven plan's connection limit. |
| `REDIS_URL` | API, Worker | yes | `rediss://…`. |
| `CSRF_SECRET` | API, Worker | yes | 32+ characters. Rotating it invalidates outstanding CSRF tokens only. |
| `CONNECTOR_ENCRYPTION_KEY` | API, Worker | yes | 32+ characters. Encrypts stored OAuth tokens. Rotating it makes them unreadable, so users must reconnect. |
| `GITHUB_WEBHOOK_SECRET` | API, Worker | yes | 32+ characters. The development default is refused. |
| `CORS_ORIGINS` | API, Worker | yes | JSON list with the exact frontend origin, for example `["https://app.example"]`. |
| `AI_DEFAULT_PROVIDER` | API, Worker | yes | `gemini` or `openai` (`mock` is refused in production). |
| `GEMINI_API_KEY` | API, Worker | yes for Gemini | Sent in the `x-goog-api-key` header only. |
| `GEMINI_MODEL`, `GEMINI_EMBEDDING_MODEL` | API, Worker | no | Defaults `gemini-3.6-flash` and `gemini-embedding-2`. The embedding size must stay 1536 to match the vector column. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | API | for Google login | The redirect must be public `https://`. |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GITHUB_LOGIN_REDIRECT_URI`, `GITHUB_REDIRECT_URI` | API | for GitHub | Both redirects must be public `https://` on the same origin. The GitHub OAuth app's callback URL is that origin with no path. |
| `LINEAR_CLIENT_ID`, `LINEAR_CLIENT_SECRET`, `LINEAR_REDIRECT_URI` | API | for Linear | As above. `LINEAR_WEBHOOK_SECRET` is reserved; there is no Linear webhook endpoint. |
| `FORWARDED_ALLOW_IPS` | API | yes | Proxy addresses uvicorn trusts for `X-Forwarded-For`. Without it every user shares one rate-limit bucket. Use the platform's proxy range, never `*` on a publicly reachable port. Not yet verified on Render. |
| `LOG_LEVEL` | API, Worker | no | Default `INFO`. |
| `SESSION_MAX_AGE_SECONDS` | API | no | Default 30 days. |
| `NEXT_PUBLIC_API_URL` | Frontend | yes | API origin. Public; set at build time. |
| `NEXT_PUBLIC_APP_URL` | Frontend | recommended | The frontend's own public origin, used for absolute URLs in link previews. Defaults to `http://localhost:3000`. |
| `BACKEND_URL` | Frontend | no | Adds a `/api/*` rewrite to this API address. Used by Docker Compose; on Vercel only for the same-site setup in [Sign-in fails](#sign-in-fails). |

`NEXT_PUBLIC_APP_ENV` appears in `frontend/.env.example`, but the code does not read it.

### Startup refuses unsafe configuration

With `APP_ENV=production` the settings model stops the process before it serves anything if:

- `DEBUG` is on, or `DATABASE_SSL_MODE` is not `require`;
- `DATABASE_URL` points at localhost;
- `CSRF_SECRET`, `CONNECTOR_ENCRYPTION_KEY` or `GITHUB_WEBHOOK_SECRET` is still the development
  default, or a secret is shorter than 32 characters;
- a configured OAuth provider has a non-HTTPS or localhost redirect, or the two GitHub
  redirects use different origins;
- `AI_DEFAULT_PROVIDER` is `mock`, or the chosen provider has no API key;
- `CORS_ORIGINS` contains localhost or `*`.

## Health checks

| Endpoint | Meaning |
| :--- | :--- |
| `GET /live` | The process answers. No dependency checks. |
| `GET /ready` | PostgreSQL and Redis both answer within `HEALTH_CHECK_TIMEOUT_SECONDS` (2 s); 503 otherwise. Render's health check. |
| `GET /health` | Same check as `/ready`, with per-dependency status and latency in the body. |
| `GET /worker/health` | The **API's** connections to PostgreSQL and Redis. It does not prove the worker process is alive. |

To check that the worker is alive, look in its log for `Worker service ready for background
jobs.` after each start, and run the queue query below: pending jobs that keep getting older mean
no worker is claiming them.

During a Redis outage the API still serves requests (rate limits fall back to in-process
counters), but `/ready` returns 503 and Render treats the instance as unhealthy.

## Logs and metrics

- **Format**: plain text lines, `time [LEVEL] [request-id] logger: message`.
- **Request ids**: every response carries `x-request-id`; quote it when you search the logs.
- **Redaction**: bearer tokens, provider keys and password fields are redacted. Prompts, OAuth
  tokens and file contents are never logged.
- **`GET /metrics`**: Prometheus text, kept in memory per process and reset on restart. The job
  counters (`jobs_processed_total{status=…}`) are incremented by the worker, which serves no HTTP,
  so use the worker's logs for job activity. The endpoint is not authenticated.

## Background jobs

The worker polls every 2 s and claims one `pending` job with `FOR UPDATE SKIP LOCKED`, so several
workers never take the same job. It runs `github_repo_sync` jobs. Uploads are processed in the
request and leave a `document_ingestion` row as a record.

| Status | Meaning |
| :--- | :--- |
| `pending` | Waiting. If `run_after` is set, the job is not claimed before that time (retry backoff). |
| `running` | Claimed. `started_at` is set. |
| `completed` | Finished. |
| `dead_letter` | Failed 3 times. `error_message` holds the last error; the repository is marked `error`. |

- **Retries**: exponential backoff with jitter (2 s base, 300 s cap); `metadata.retries` counts
  attempts.
- **Stuck jobs**: a `running` job not updated for 10 minutes is reset to `pending`. Recovery runs
  every minute.
- **Shutdown**: on SIGTERM the worker finishes the job in hand and exits.

Inspect (read-only):

```sql
-- Queue overview
SELECT status, count(*), min(created_at) AS oldest FROM sync_jobs GROUP BY status;

-- Pending jobs that are due but not being claimed (worker down?)
SELECT id, job_type, created_at, run_after FROM sync_jobs
WHERE status = 'pending' AND (run_after IS NULL OR run_after <= now())
ORDER BY created_at LIMIT 20;

-- Dead-lettered jobs and their last error
SELECT id, workspace_id, job_type, metadata->>'retries' AS retries, error_message, updated_at
FROM sync_jobs WHERE status = 'dead_letter' ORDER BY updated_at DESC LIMIT 20;
```

To recover a dead-lettered job, fix the cause first (usually a revoked GitHub token or a deleted
repository), then press **Sync now** on the repository in Connections. Only when that is not
possible, requeue it directly after a backup:

```sql
UPDATE sync_jobs
SET status = 'pending', run_after = NULL, error_message = NULL, updated_at = now(),
    metadata = jsonb_set(coalesce(metadata, '{}'::jsonb), '{retries}', '0')
WHERE id = '<job id>' AND status = 'dead_letter';
```

## Database

- **Migrations**: Alembic, one linear chain, head `20261212_0006`. Render runs
  `alembic upgrade head` before each API deploy; a failed migration aborts the deploy.
- **Fresh install**: `alembic upgrade head` on an empty database with `pgvector` available.
  `infrastructure/database/schema.sql` is a bootstrap reference only; Alembic is authoritative.
- **Pooling**: each process opens up to `DATABASE_POOL_SIZE + DATABASE_MAX_OVERFLOW` connections
  (default 15). The API, the worker and the pre-deploy migration each count against the plan's
  limit.

### Backup and restore

- **Automatic**: Aiven takes backups; retention and point-in-time recovery depend on the plan.
  Confirm both in the Aiven console before go-live.
- **Manual backup** before risky changes (the URL holds a password, so keep it out of shell
  history):

  ```bash
  pg_dump --format=custom --no-owner --file kontexa-$(date +%Y%m%d%H%M).dump "$DATABASE_URL_LIBPQ"
  ```

  `$DATABASE_URL_LIBPQ` is the Aiven URL in libpq form
  (`postgresql://…?sslmode=verify-full&sslrootcert=ca.pem`), without `+asyncpg`.
- **Restore into a new database**, never over the live one:

  ```bash
  psql "$TARGET_URL" -c 'CREATE EXTENSION IF NOT EXISTS vector;'
  pg_restore --no-owner --dbname "$TARGET_URL" kontexa-YYYYMMDDHHMM.dump
  ```

  Then check the data, point `DATABASE_URL` on both Render services at the new database and
  redeploy them.
- **Keys**: restored OAuth tokens can only be read with the same `CONNECTOR_ENCRYPTION_KEY`. Store
  that key separately from the backups.
- A dump and restore of the local Compose database into a fresh `pgvector/pgvector:pg16`
  container was tested. An Aiven-hosted restore was not.

## Rollback

- **Frontend**: in Vercel, promote the previous deployment.
- **API and worker**: in Render, roll each service back to its previous deploy. Migrations are not
  rolled back; they are kept backward compatible so older code runs on the newer schema.
- **Schema**: use `alembic downgrade <revision>` only when a migration itself is faulty, after a
  verified backup. Fixing forward with a new migration is the default.
- **Bad configuration**: the production check stops the process at start and Render keeps the
  previous deploy serving. Read the `ValueError` in the deploy log, fix the variable and redeploy.

## Incident basics

1. **Scope**: `curl /ready` and check the Vercel status. Is it the frontend, the API, the worker,
   the database, Redis or the AI provider?
2. **API 503**: read the `/health` body to see which dependency is down. When the database is
   unreachable, every request that needs it also returns 503 `SERVICE_UNAVAILABLE` with
   `Retry-After: 30`, and the sign-in pages say Kontexa is temporarily unavailable.
3. **Chat or answers failing**: look in the API logs for `AIProviderError`, usually an invalid or
   over-quota `GEMINI_API_KEY` or a retired model id.
4. **Sign-in fails or loops**: see [Sign-in fails](#sign-in-fails).
5. **Everyone is rate limited at once**: `FORWARDED_ALLOW_IPS` is missing or wrong.
6. **Leaked secret**: rotate it at the provider and on Render, then redeploy. Rotating
   `CONNECTOR_ENCRYPTION_KEY` disconnects every integration. Review `audit_logs` for the period.

## Sign-in fails

Google, GitHub and email sign-in all need the database, so check it first.

1. **Is the database reachable?** Open `https://<api>/health`. If `database` is `unavailable`,
   the API log has a line `Dependency health check failed: database (<ErrorType>)`:

   | Error type | Usual cause | Fix |
   | :--- | :--- | :--- |
   | `SSLCertVerificationError` | `DATABASE_CA_CERT` missing, truncated or for another service | Paste the whole Aiven CA certificate, from `-----BEGIN CERTIFICATE-----` to `-----END CERTIFICATE-----`, with its line breaks, on the API and the worker. |
   | `InvalidPasswordError`, `InvalidAuthorizationSpecificationError` | Wrong user, password or database name | Copy the service URI from Aiven again and keep the `postgresql+asyncpg://` scheme. |
   | `gaierror`, `ConnectionRefusedError`, `TimeoutError` | Wrong host or port, the Aiven service is powered off, or an IP allow-list blocks Render | Check that the service is running in Aiven, the host and port match, and the allow-list permits Render's outbound addresses. |

   A free Aiven service is powered off after a period without use; start it again in the Aiven
   console. A certificate pasted as one line stops the API at start-up instead.
2. **"This sign-in link has expired"** (401 from the callback): the browser did not send the
   short-lived `kontexa_oauth_tx` cookie back to the API. Start again from the sign-in page in
   the same browser. Check that the provider console's redirect URI is the frontend callback
   page (`https://<app>/auth/google/callback`, `https://<app>/auth/github/callback`) and matches
   `GOOGLE_REDIRECT_URI` or `GITHUB_LOGIN_REDIRECT_URI` exactly.
3. **It fails only in some browsers**: on `*.vercel.app` and `*.onrender.com` the API's cookies
   are third-party cookies, which Safari, Firefox with strict tracking protection, Brave and
   private windows block. Fixes, best first:
   - Serve both from one site with your own domain, for example `app.example.com` and
     `api.example.com`, and set `CORS_ORIGINS`, `NEXT_PUBLIC_API_URL` and the OAuth redirect
     URIs to match.
   - Or proxy the API through the frontend: on Vercel set `BACKEND_URL=https://<api>` and
     `NEXT_PUBLIC_API_URL=https://<app>`, then redeploy. The browser then talks to one origin.
     Trade-offs: the API sees Vercel's address for rate limiting, and Vercel's proxy limits apply
     to long chat streams. This setup is not yet verified in production.
4. **GitHub says "The redirect_uri is not associated with this application"**: the OAuth app's
   callback URL is a full path such as `/auth/github/callback`, so the other path is refused.
   Set the callback URL to the frontend origin only, as in
   [Before the first deploy](#before-the-first-deploy).
5. **CORS errors in the browser console**: `CORS_ORIGINS` must contain the frontend origin
   exactly, with `https://` and without a trailing slash.
