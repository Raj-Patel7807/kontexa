# Kontexa Production Deployment Guide

This guide documents repeatable deployment for **Vercel (Frontend)**, **Render (FastAPI API + Background Worker)**, and **Aiven (Managed PostgreSQL with `pgvector`)**.

---

## 1. Environment Isolation

Maintain separate environments for **Preview**, **Staging**, and **Production**:

- Distinct `DATABASE_URL` databases/schemas per environment.
- Distinct OAuth Apps (GitHub and Linear) with environment-specific callback URLs:
    - Staging: `https://staging.kontexa.app/connectors/github/callback`
    - Production: `https://app.kontexa.app/connectors/github/callback`
- Distinct `CSRF_SECRET` and `CONNECTOR_ENCRYPTION_KEY` values per environment.

---

## 2. Managed PostgreSQL (Aiven)

1. Provision an Aiven PostgreSQL 16 service in the same region as Render.
2. Enable `pgvector` (`CREATE EXTENSION IF NOT EXISTS vector;`).
3. Enforce TLS: set `DATABASE_SSL_MODE=require` in Render.
4. Enable automated daily backups and point-in-time recovery (PITR) in Aiven.

---

## 3. Render API & Background Worker (`render.yaml`)

1. Connect the repository to Render using the root `render.yaml` Blueprint.
2. Configure all `sync: false` secrets in the Render Dashboard (never commit secrets).
3. **Controlled Migrations**: `kontexa-api` runs `uv run alembic upgrade head` as `preDeployCommand` before traffic shifts.
4. **Health Checks**:
    - API readiness: `GET /ready`
    - Worker readiness: `GET /worker/health`

---

## 4. Vercel Frontend (`frontend/vercel.json`)

1. Import `frontend/` as a Next.js project in Vercel.
2. Set `NEXT_PUBLIC_API_URL` to the Render API origin (e.g., `https://api.kontexa.app`).
3. Never set `NEXT_PUBLIC_*` variables for secrets, tokens, or database credentials.
4. Configure `CORS_ORIGINS` on Render to match the exact Vercel origin(s).
