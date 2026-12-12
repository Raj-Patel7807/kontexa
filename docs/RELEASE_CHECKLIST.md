# Release Checklist

Gates for cutting a release. `[x]` means the check passed locally on 2026-12-12 (results in
[FINAL_RELEASE_REPORT.md](FINAL_RELEASE_REPORT.md)). `[ ]` means it still has to be done, mostly on
the hosted services.

## Code and tests

- [x] Backend: `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`
- [x] Backend: `uv run pytest` without services, and again with `KONTEXA_TEST_DATABASE_URL` against PostgreSQL 16 + pgvector and Redis
- [x] Migrations: one head (`20261212_0006`); `upgrade head`, then `downgrade base`, then `upgrade head` on a fresh database
- [x] Frontend: `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`
- [x] Lockfiles: `uv lock --check`; `npm ci --dry-run`
- [x] Dependency audits: `pip-audit` on the exported runtime requirements; `npm audit`
- [x] Production images build; the Compose stack passes `/ready`; containers run as uid 1001 and stop cleanly on SIGTERM
- [x] Browser pass on the production images: auth, workspace and project, upload, ask with a cited source, streaming chat, every route, mobile drawer, keyboard skip link, reduced motion, no console errors
- [ ] CI green on GitHub (defined, but not run, because nothing has been pushed)

## Configuration

- [x] Production startup refuses debug mode, non-TLS database, development or short secrets, insecure OAuth redirects, the mock AI provider and local CORS origins
- [x] `render.yaml` lists every variable each service needs; settings load in the production image with them
- [x] `.env.example` files hold names and safe local defaults only; no secrets are tracked
- [ ] Every `sync: false` value set on Render, including `FORWARDED_ALLOW_IPS` and the Aiven CA
- [ ] `NEXT_PUBLIC_API_URL` set on Vercel, and `CORS_ORIGINS` matching the Vercel origin
- [ ] OAuth callbacks registered for each enabled provider; GitHub webhook secret set on both sides
- [ ] Gemini key restricted to the Gemini API

## Data

- [x] `pg_dump` / `pg_restore` round trip into a fresh pgvector database matches the source
- [ ] Aiven backups and point-in-time recovery enabled; retention confirmed
- [ ] A manual `pg_dump` taken before the first production migration

## After deploy

- [ ] `/ready` returns 200 on the API, and the worker log shows `Worker service ready for background jobs.`
- [ ] Smoke test from [PRODUCTION_DEPLOYMENT.md](PRODUCTION_DEPLOYMENT.md#deploy) on the live URLs
- [ ] One live Gemini chat reply and one upload that is answered with a cited source
- [ ] Rate limits counted per client, not shared (checks `FORWARDED_ALLOW_IPS`)
- [ ] Previous Render and Vercel deploys noted for rollback
