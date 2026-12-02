# Worker Deployment Guide — Kontexa

- **Service**: `kontexa-worker` in `render.yaml`
- **Dockerfile**: `infrastructure/docker/backend.Dockerfile`
- **Start Command**: `uv run python -m kontexa.worker.main`
- **Required Env Vars**: `APP_ENV=production`, `DEBUG=false`, `DATABASE_SSL_MODE=require`, `DATABASE_URL`, `DATABASE_CA_CERT`, `REDIS_URL`, `CONNECTOR_ENCRYPTION_KEY`, `AI_DEFAULT_PROVIDER`, `GEMINI_API_KEY`.
- **Health Probe**: `GET /worker/health` on the API service reports worker DB/Redis connectivity.
- **Reliability**: `JobConcurrencyLimiter(max_concurrent=5)`, 3-attempt exponential backoff (`2s` base, `300s` max) -> `dead_letter`, and `recover_stuck_jobs(lease_timeout_seconds=600)`.
