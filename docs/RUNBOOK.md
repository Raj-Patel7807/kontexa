# Kontexa Operational Runbook

This runbook documents health probes, metrics, background job reliability, and incident diagnostics.

---

## 1. Health & Readiness Endpoints

| Endpoint             | Purpose                                         | Expected Status                        |
| :------------------- | :---------------------------------------------- | :------------------------------------- |
| `GET /live`          | Fast API process liveness probe                 | `200 OK` (`{"status": "ok"}`)          |
| `GET /ready`         | API readiness (PostgreSQL + Redis latency)      | `200 OK` or `503 Service Unavailable`  |
| `GET /worker/health` | Separate background worker dependency readiness | `200 OK` (`service: "kontexa-worker"`) |
| `GET /metrics`       | Prometheus text exposition counters & summaries | `200 OK` (`text/plain; version=0.0.4`) |

---

## 2. Background Job Reliability & Recovery

- **Retry & Exponential Backoff**: Failed `SyncJob` records increment `attempt_count` and are rescheduled with bounded exponential backoff (`2s` base, `300s` max, full jitter).
- **Dead-Letter Queue**: After `max_attempts` (default `3`), `SyncJob.status` transitions to `dead_letter` with truncated `last_error` for operator inspection.
- **Stuck-Job Recovery**: `recover_stuck_jobs(db, lease_timeout_seconds=600)` reclaims `running` jobs whose `updated_at` exceeds the lease timeout and resets them to `pending`.
- **Concurrency Limits**: `JobConcurrencyLimiter(max_concurrent=5)` bounds parallel worker execution.

---

## 3. Logging & Diagnostics Policy

- Every HTTP request carries an `x-request-id` correlation header injected into all log lines via `RequestIdFilter`.
- `SecretRedactionFilter` automatically scrubs Bearer tokens, GitHub/Linear/OpenAI/AWS keys, and password fields before log emission.
- **Never log raw prompts, OAuth tokens, or repository file contents** in production logs.
