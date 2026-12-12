# Operations Runbook

Running, inspecting and recovering a deployed Kontexa. Deployment steps and environment variables
are in [PRODUCTION_DEPLOYMENT.md](PRODUCTION_DEPLOYMENT.md). Run destructive SQL only against a
database you have just backed up, and only with the owner's approval.

## Health checks

| Endpoint | Served by | Meaning |
| :--- | :--- | :--- |
| `GET /live` | API | The process answers. No dependency checks. |
| `GET /ready` | API | PostgreSQL and Redis both answer within `HEALTH_CHECK_TIMEOUT_SECONDS` (2 s). 503 otherwise. Render's health check. |
| `GET /health` | API | Same handler as `/ready` (200 or 503), with per-dependency status and latency in the body. |
| `GET /worker/health` | API | The **API's** connections to PostgreSQL and Redis. It does not prove the worker process is alive. |

To check that the worker is alive, look in its Render log for `Worker service ready for background jobs.`
after each start. Also run the queue-age query below: pending jobs that keep getting older mean no
worker is claiming them.

Redis is required for `/ready`. During a Redis outage the API still serves requests (rate limits fall
back to in-process counters), but `/ready` returns 503 and Render treats the instance as unhealthy.

## Logs and metrics

- **Format**: plain text lines, `time [LEVEL] [request-id] logger: message`.
- **Request ids**: every request has an `x-request-id`, which is echoed in the response; quote it when you search.
- **Redaction**: bearer tokens, provider keys and password fields are redacted before logging. Prompts, OAuth tokens and file contents are never logged.
- **`GET /metrics`**: Prometheus text with job counters (`jobs_processed_total{status=…}`) and cache counters.
  - Counters are kept in memory per process and reset on restart.
  - The API's `/metrics` does not include the worker's counters; the worker serves no HTTP, so use its logs.
  - The endpoint is not authenticated (SECURITY_REVIEW O11), so do not add sensitive labels.

## Background jobs

The worker polls every 2 s and claims one `pending` job with `FOR UPDATE SKIP LOCKED`, so several
workers never take the same job. The worker runs `github_repo_sync` jobs. Uploads are processed
in the request and leave a `document_ingestion` row as a record.

| Status | Meaning |
| :--- | :--- |
| `pending` | Waiting. If `run_after` is set, the job is not claimed before that time (retry backoff). |
| `running` | Claimed. `started_at` is set. |
| `completed` | Finished. |
| `dead_letter` | Failed 3 times. `error_message` holds the last error (max 500 characters); the repository is marked `error`. |

- **Retries**: after a failure, `metadata.retries` is incremented. The next attempt waits with exponential backoff and jitter (2 s base, 300 s cap).
- **Stuck jobs**: a `running` job whose `updated_at` is more than 10 minutes old is reset to `pending`, for example when a worker was killed mid-job. Recovery runs every minute.
- **Shutdown**: on SIGTERM the worker finishes the job in hand, claims no new one and exits. If the platform kills it first, stuck-job recovery picks the job up again.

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

Recover a dead-lettered job:
1. Fix the cause first. Common causes are a revoked GitHub token (the user reconnects GitHub) and a deleted repository.
2. Retry. The preferred way is for the user to press **Sync now** on the repository in Connections, which queues a new job.
3. Only when that is not possible, requeue the job directly:

```sql
UPDATE sync_jobs
SET status = 'pending', run_after = NULL, error_message = NULL, updated_at = now(),
    metadata = jsonb_set(coalesce(metadata, '{}'::jsonb), '{retries}', '0')
WHERE id = '<job id>' AND status = 'dead_letter';
```

## Database

- **Migrations**: Alembic, single linear chain, head `20261212_0006`. Render runs `alembic upgrade head` before each API deploy; a failed migration aborts the deploy.
- **Fresh install**: `alembic upgrade head` on an empty database with `pgvector` available. `infrastructure/database/schema.sql` is only a bootstrap reference and Alembic is authoritative.
- **Vector search**: an exact cosine scan inside one project, with no vector index (ADR-031). Revisit when a project has tens of thousands of chunks.
- **Pooling**:
  - Each process opens up to `DATABASE_POOL_SIZE + DATABASE_MAX_OVERFLOW` connections (default 15). Connections are checked before use.
  - The API process, the worker process and the pre-deploy migration each count against the limit. Keep the total within the Aiven plan's limit.

### Backup and restore

- **Automatic**: Aiven takes automatic backups; retention and point-in-time recovery depend on the plan.
  Confirm both in the Aiven console before go-live. This has not been checked here.
- **Manual backup** before risky changes (run from a trusted machine; the URL holds a password, so keep it out of shell history):
  ```bash
  pg_dump --format=custom --no-owner --file kontexa-$(date +%Y%m%d%H%M).dump "$DATABASE_URL_LIBPQ"
  ```
  `$DATABASE_URL_LIBPQ` is the Aiven URL in libpq form (`postgresql://…?sslmode=verify-full&sslrootcert=ca.pem`), without `+asyncpg`.
- **Restore into a new database**, never over the live one:
  ```bash
  psql "$TARGET_URL" -c 'CREATE EXTENSION IF NOT EXISTS vector;'
  pg_restore --no-owner --dbname "$TARGET_URL" kontexa-YYYYMMDDHHMM.dump
  ```
  Then confirm the restored data, point `DATABASE_URL` on both Render services at the new database and redeploy them.
- **Keys**: restored OAuth tokens can only be read with the same `CONNECTOR_ENCRYPTION_KEY`. Store that key separately from the backups.
- Tested locally on 2026-12-12: a `pg_dump --format=custom` of the Compose database restored into a fresh
  `pgvector/pgvector:pg16` container gave the same migration revision, row counts, 1536-dimension
  embeddings and 78 indexes. The job queries above were run against that copy. An Aiven-hosted
  restore was not tested.

## Rollback and recovery

- **Frontend**: in Vercel, promote the previous deployment. This is instant, but rebuilt bundles keep the `NEXT_PUBLIC_API_URL` they were built with.
- **API and worker**: in Render, roll each service back to its previous deploy.
  - Migrations are not rolled back automatically; the older code runs on the newer schema.
  - That works because migrations are kept additive or otherwise backward compatible (expand, then contract in a later release). Every migration so far meets this rule.
- **Schema rollback**: use `alembic downgrade <revision>` only when a migration itself is faulty, after a verified backup and with approval. Every revision has a downgrade, and CI tests downgrade and re-upgrade. Fixing forward with a new migration is the default.
- **Bad configuration**: the production settings check stops the process at start, and Render keeps the previous deploy serving. Read the deploy log for the `ValueError` message, correct the variable and redeploy.

## Incident basics

1. **Scope**: run `curl /ready` and check the Vercel status. Is it the frontend, the API, the worker, the database, Redis or Gemini?
2. **API 503 or failing health checks**: read the `/health` body, which shows which dependency is down, and check the Aiven and Redis consoles.
3. **Chat or answers failing**: look in the API logs for `AIProviderError`.
   - The usual causes are an invalid, unrestricted or over-quota `GEMINI_API_KEY`, or a retired model id.
   - The current models are listed on Google's deprecations page.
4. **Sign-in loops**: check that `CORS_ORIGINS` exactly matches the frontend origin, the API is on HTTPS (cookies are `Secure; SameSite=None`), and the OAuth redirect URIs match the provider console.
5. **Rate limits hit everyone at once**: `FORWARDED_ALLOW_IPS` is missing or wrong, so every client shares the proxy's address.
6. **Suspected leak of a secret**:
   - Rotate it at the provider and on Render, then redeploy.
   - Rotating `CONNECTOR_ENCRYPTION_KEY` disconnects every integration, and users must reconnect.
   - Rotating `CSRF_SECRET` invalidates only outstanding CSRF tokens.
   - Review `audit_logs` for the affected period.
7. Write down the timeline, the cause and the follow-up actions.
