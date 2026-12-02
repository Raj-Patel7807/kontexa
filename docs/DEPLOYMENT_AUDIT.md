# Deployment Audit — Kontexa

- **Frontend (Vercel)**: `frontend/vercel.json` configures Next.js framework + security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`). Zero backend secrets in `NEXT_PUBLIC_*`.
- **Backend API (Render)**: `render.yaml` defines `kontexa-api` using `infrastructure/docker/backend.Dockerfile`, `healthCheckPath: /ready`, and `preDeployCommand: uv run alembic upgrade head`.
- **Worker (Render)**: `render.yaml` defines `kontexa-worker` independently with `dockerCommand: uv run python -m kontexa.worker.main`.
- **Database (Aiven PostgreSQL 16 + pgvector)**: `database_async_url` strips `sslmode` for `asyncpg`, and `database_ssl_context` accepts file path or inline PEM in `DATABASE_CA_CERT`.
- **Cross-Origin Auth**: `SameSite=None; Secure` is enforced in production for `https://kontexa-ai.vercel.app` -> `https://kontexa.onrender.com`.
