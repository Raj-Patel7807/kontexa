# Release Readiness Checklist & Demo Guide

---

## 1. Release Checklist

- [x] **Linear Migrations**: `test_migrations.py` passes (`20260811_0001` -> `20261130_0004`).
- [x] **Backend Lint & Format**: `uv run ruff check .` and `uv run ruff format --check .` pass with 0 errors.
- [x] **Backend Test Suite**: `uv run pytest` passes across unit and integration suites.
- [x] **Security Hardening**: Threat model (`docs/SECURITY.md`), log redaction, security headers, rate limits, SSRF guard, and privacy export/purge verified.
- [x] **Deployment Blueprints**: `render.yaml`, `frontend/vercel.json`, and `docs/DEPLOYMENT.md` committed without secrets.

---

## 2. Synthetic Demo Script

> [!NOTE]
> All demo data in `MockAIProvider` and `LinearConnector` (development/test mode) is **synthetic**.

1. Start local stack: `docker compose -f infrastructure/docker/docker-compose.yml up -d` (or run backend + frontend locally).
2. Register/login at `/login` and create a workspace + project in `/dashboard`.
3. Upload a document in `/knowledge` or sync a repository in `/repositories`.
4. Query codebase in `/code` or run a workflow in `/workflows`.
5. Correlate Linear & GitHub in `/context-graph` using **Sync & Correlate Linear + GitHub**.
6. Plan and approve a bounded task in `/tasks`, then review and open a Draft PR in `/pull-requests`.

---

## 3. Known Limitations & Future Roadmap

- **Rate Limiter & Metrics**: Process-local in-memory storage; multi-instance production scaling should move counters to Redis.
- **Future Connectors**: Slack, Jira, Notion, and Sentry integrations are planned beyond `v1.0.0-rc1`.
