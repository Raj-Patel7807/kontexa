# Sprint 27 — End-to-End, Load & Failure Validation Report

---

## 1. Validated Journeys & Contracts

- **OpenAPI & Route Surface**: Verified `/live`, `/worker/health`, `/metrics`, `/openapi.json`, auth, workspaces, context-graph, and privacy routes are mounted and reachable.
- **Concurrent Load Burst**: Verified 24 concurrent `/live` requests across 8 worker threads complete with `200 OK`.
- **Failure Modes**:
    - Dependency outage (`OSError`) in `check_component` degrades gracefully to `status="unavailable"` without crashing the API process.
    - `RateLimitMiddleware` enforces per-IP auth bucket limits (`429 Too Many Requests` + `Retry-After`).
    - Plan-hash tampering, cross-tenant IDOR, SSRF, and unverified PR creation are covered in `test_github_pull_requests.py`, `test_context_graph.py`, and `test_security_hardening.py`.

---

## 2. Measured Limits

- **API Rate Limits**: 120 req/60s general API, 20 req/60s `/auth/*` per IP.
- **Worker Concurrency**: Bounded by `JobConcurrencyLimiter(max_concurrent=5)` with 3-attempt exponential backoff (`2s` base, `300s` max) before `dead_letter`.
- **File Ingestion Ceiling**: 25 MB max upload size; 1 MB max repository blob size.
