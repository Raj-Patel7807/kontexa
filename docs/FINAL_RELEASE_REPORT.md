# Final Release Report

Status of Kontexa at the end of the production-readiness phase (2026-12-12). Every result below
was run on a Windows 11 workstation with Docker Desktop. Nothing has been deployed, and nothing was pushed.

## Readiness: ready with limitations

The code, the containers and the database procedures pass every local check. A production
deploy should work once the manual setup in [PRODUCTION_DEPLOYMENT.md](PRODUCTION_DEPLOYMENT.md)
is done. It is **not** called production-ready, because none of these has been tried:
- Render, Vercel or Aiven
- real Gemini, Google, GitHub or Linear calls
- CI on GitHub

## Verification results

| Check | Command | Result |
| :--- | :--- | :--- |
| Backend lint | `uv run ruff check .` | pass |
| Backend format | `uv run ruff format --check .` | pass, 164 files |
| Backend types | `uv run mypy src` | pass, 118 files |
| Backend tests, no services | `uv run pytest` | 341 passed, 9 skipped (PostgreSQL-only) |
| Backend tests, PostgreSQL 16 + pgvector + Redis | `KONTEXA_TEST_DATABASE_URL=… uv run pytest` | 350 passed, 0 skipped |
| Migration chain | `alembic heads`; `upgrade head`, `downgrade base`, `upgrade head` on a fresh database | single head `20261212_0006`; round trip clean |
| Backend lockfile | `uv lock --check` | in sync |
| Backend dependency audit | `uv export --no-dev` then `pip-audit -r` | no known vulnerabilities |
| Frontend lint and types | `npm run lint`, `npm run typecheck` | pass |
| Frontend tests | `npm test` (Node 24 test runner) | 18 passed |
| Frontend build | `npm run build` | pass |
| Frontend lockfile and audit | `npm ci --dry-run`; `npm audit` | in sync; 0 vulnerabilities |
| Docker images | `docker compose -f infrastructure/docker/docker-compose.yml build` | backend 343 MB (was 466 MB), frontend 309 MB |
| Compose stack | `up -d --wait` | migrate exits 0, then `/health`, `/ready`, `/worker/health` and the frontend all return 200 |
| Container hardening | `id -u` in each service; check for `uv` and dev packages | uid 1001 everywhere; no uv, pytest, ruff or mypy in the backend image |
| Shutdown | `docker compose stop backend worker` | both exit 0 in about 1 s, after logging a graceful shutdown |
| Unsafe production config | run the image with `APP_ENV=production` and incomplete variables | refuses to start, with a clear error |
| Render variable sets | load settings in the image with each service's `render.yaml` keys | both valid; before `96fdc71` the worker failed |
| Security headers, self-hosted | `curl -I` against the frontend image | nosniff, `X-Frame-Options: DENY`, referrer policy |
| Backup and restore | `pg_dump -Fc`, then `pg_restore` into a fresh pgvector container | revision, row counts, 1536-d embeddings and 78 indexes match |
| Job recovery SQL | runbook queries on the restored copy | all run; a dead-lettered job is requeued |
| Secret scan | `git grep` for key, token, private-key and hosted-database patterns | none tracked (gitleaks is not installed) |
| Browser pass on the production images | Playwright (Chromium) | see below |

### Browser pass

Run against the frontend container and the API container with the mock AI provider.
- Register, then sign in.
- Signed out, every protected route redirects to `/login`.
- A new account sees the "Create your first workspace" state. Creating a workspace and a project works.
- Uploading a Markdown file indexes one chunk. Asking about it returns the file as a source.
- Chat streams a reply over SSE.
- All 13 app routes load with no console errors and no failed requests.
- Every internal link returns 200, and an unknown route shows the 404 page.
- At 375 px wide there is no horizontal overflow, and the menu drawer opens and closes on Escape.
- The first Tab reaches the skip link, which moves focus to `main`.
- `prefers-reduced-motion` removes transitions.
- Developer-tool pages show data from the API, not hard-coded samples.

## Fixed in this phase

| Commit | Problem |
| :--- | :--- |
| `cdc6e1d` | Gemini defaults named shut-down models, and sent OpenAI model ids to Gemini; embeddings would not have fit the vector column |
| `b040b81` | Production accepted the public default webhook secret, short secrets and localhost OAuth redirects |
| `38488f1` | Wrong variable name and stale model ids in `.env.example` |
| `80ead78` | Root, dev-dependency backend image; no `.dockerignore`; migrations not run before start in Compose |
| `5b5b9d2` | Self-hosted frontend sent no security headers |
| `b11ba33` | Vector index that cosine search never used (`EXPLAIN` confirmed) |
| `f42275a` | No connection pre-ping, so dropped idle connections failed requests |
| `41a57e2` | **Grounded answers never cited a source**: fused scores topped out at 1/61, below every threshold; tests had hidden it with `min_score=0.0` |
| `96fdc71` | The Render worker would refuse to start in production; OAuth variables missing from `render.yaml` |

## Remaining risks

Full list in [SECURITY_REVIEW.md](SECURITY_REVIEW.md).
- **O1, medium**: rate limits are per client only once `FORWARDED_ALLOW_IPS` is set to the platform's proxy range. The value has to come from Render and is not verified.
- **O2, medium**: there is no per-workspace AI quota.
- **Retrieval relevance**: with no similarity floor, an unrelated question still cites the nearest chunk. Calibrate a floor with real Gemini embeddings.
- **Uploads**: raw files are written to the container disk, which Render discards on redeploy. The extracted text and chunks are in PostgreSQL, so search keeps working; only the stored originals are lost. Use a persistent disk or object storage if the originals matter.
- **Metrics**: kept in memory per process; the worker's are not exposed; `/metrics` is unauthenticated (O11).
- **Model ids**: Google retires models on a schedule. The defaults were checked on 2026-12-12 against these pages:
  - [deprecations](https://ai.google.dev/gemini-api/docs/deprecations)
  - [changelog](https://ai.google.dev/gemini-api/docs/changelog)
  - [Gemini 2.0 Flash](https://ai.google.dev/gemini-api/docs/models/gemini-2.0-flash)
  - [embeddings](https://ai.google.dev/gemini-api/docs/embeddings)
  - [API keys](https://ai.google.dev/gemini-api/docs/api-key)
- **Partial features**: agent patch execution (test commands are not run; ADR-022), Linear team sync, and citations inside chat. See [FEATURE_STATUS.md](FEATURE_STATUS.md).

## Not verified (needs credentials or live infrastructure)

- Deploys on Render, Vercel and Aiven, including the pre-deploy migration, health-check routing, TLS to Aiven with its CA, and Redis over TLS
- Gemini chat and embedding calls, key restrictions and quota
- Google and GitHub login; GitHub and Linear connector OAuth; GitHub webhook delivery; draft PR creation on GitHub
- Cross-origin cookies between the Vercel and Render domains (tested only on localhost)
- Aiven backup retention and point-in-time restore
- GitHub Actions runs

## Recovery readiness

- **Backups**: the dump and restore procedure works locally. Aiven-managed backups still need to be enabled and checked.
- **Rollback**:
  - Vercel and Render keep earlier deploys, so the frontend and the API can each be rolled back.
  - Migrations are backward compatible, so older code runs on the new schema.
  - Every migration has a downgrade, and CI exercises the downgrades.
- **Worker recovery**: retries with backoff, dead-letter after 3 attempts, recovery of stuck jobs and SQL for operators are documented and tested.

Steps are in [OPERATIONS_RUNBOOK.md](OPERATIONS_RUNBOOK.md).
