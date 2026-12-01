# Implementation Roadmap

This roadmap outlines the complete, sequenced 28-sprint plan to transition Kontexa from its initial architectural foundation into a fully operational AI Software Engineering Workspace.

See [docs/PRD.md](PRD.md) for product requirements and [docs/PRODUCT_SCOPE.md](PRODUCT_SCOPE.md) for MVP scope boundaries and acceptance criteria.

---

## Release Milestones & Phases

```mermaid
flowchart LR
    P1["Phase 1: Foundation<br/>(Sprints 1-4)"] --> P2["Phase 2: Core Platform<br/>(Sprints 5-9)"]
    P2 --> P3["Phase 3: AI & Knowledge<br/>(Sprints 10-14)"]
    P3 --> P4["Phase 4: GitHub Intelligence<br/>(Sprints 15-18)"]
    P4 --> P5["Phase 5: Agent Execution<br/>(Sprints 19-21)"]
    P5 --> P6["Phase 6: Cross-Context<br/>(Sprints 22-25)"]
    P6 --> P7["Phase 7: Production Release<br/>(Sprints 26-28)"]
```

---

## Connector Roadmap Across Phases

To avoid building shallow integrations that provide little engineering value, connector rollouts are sequenced strictly by phase:

1. **Phase 1 (MVP)**: **GitHub** (deep connector: file tree sync, AST symbol parsing, commit history, draft PR creation) and **Linear/Jira** (secondary connector: reading tickets, issue state, cross-source link demo).
2. **Phase 2**: **Slack & Discord** (channels, threads, decision context linking).
3. **Phase 3**: **Notion & Confluence** (knowledge wikis, architecture RFCs).
4. **Phase 4**: **Gmail & Outlook** (incident communications, release notices with data redaction).
5. **Phase 5**: **Sentry & Datadog** (error traces, incident alert correlation).
6. **Phase 6**: **GitLab & Bitbucket** (multi-VCS enterprise support).

---

## Sprint Breakdown

### Phase 1: Repository Foundation, Product & Architecture (Sprints 01–04)

- **Sprint 01 — Repository audit and documentation reset** `[COMPLETED]`
    - End-to-end audit of code, tests, migrations, Docker, CI, and docs.
    - Comprehensive documentation reset: README, PRD, Roadmap, Feature Status, Architecture, Decisions, API, Security, Code Rules.
    - Status classification: Implemented, Partial, Planned, Deprecated.
- **Sprint 02 — Product scope, personas and release definition** `[COMPLETED]`
    - Define personas, jobs-to-be-done, core workflows, user journeys (A–F), permissions matrix, retention policy, success metrics, and non-goals.
    - Separate long-term ecosystem vision from first-release MVP scope.
    - Define connector roadmap (GitHub deep connector; Linear/Jira secondary; Slack/Gmail/Notion/Sentry deferred).
    - Define testable acceptance criteria across all MVP capabilities.
- **Sprint 03 — Architecture, ADRs and system contracts** `[COMPLETED]`
    - Target modular-monolith design, worker architecture, streaming contracts (SSE), connector interfaces, retrieval pipelines, AI gateway boundaries, and ADRs (ADR-010 through ADR-015).
- **Sprint 04 — Final repository structure, local developer experience and CI** `[COMPLETED]`
    - Hardening layout, background worker foundation, Mypy type-checking, pre-commit hooks, Docker Compose with worker service, Makefile check runner, Gitleaks secret scanning in CI.

### Phase 2: Database, Tenancy & Application Shell (Sprints 05–09)

- **Sprint 05 — Backend foundation and configuration** `[COMPLETED]`
    - Pydantic Settings hardening, production fail-fast validators, structured logging with correlation request IDs, custom exception hierarchy and handlers, OpenAPI tags, liveness/readiness probes.
- **Sprint 06 — Database foundation and tenancy-ready schema** `[COMPLETED]`
    - Review and finalize SQLAlchemy models and Alembic migrations. 23 tables, composite foreign keys preventing cross-tenant leakage (`projects(id, workspace_id)`), user sessions, workspace invitations, sync jobs, agent execution approvals, repository metadata, offline upgrade/downgrade tests.
- **Sprint 07 — Authentication and account lifecycle** `[COMPLETED]`
    - PBKDF2-HMAC-SHA256 password hashing and verification, secure HttpOnly/SameSite/Secure session cookies, SHA-256 session token hashing, HMAC-SHA256 CSRF protection, `/register`, `/login`, `/logout`, `/me`, `/csrf` endpoints, Next.js login/register/dashboard screens, and 100% test coverage.
- **Sprint 08 — Workspace tenancy, membership and access control** `[COMPLETED]`
    - Full workspace and project CRUD, role-based access control (`owner`, `admin`, `member`, `viewer`), centralized authorization dependency, cross-tenant isolation enforcement (IDOR prevention), membership management, responsive frontend workspace switcher, project grid, and member management.
- **Sprint 09 — Frontend foundation and design system** `[COMPLETED]`
    - Responsive authenticated application shell, workspace switcher, project selector, accessible UI primitives (Button, Input, Modal, Badge, EmptyState, ErrorBoundary, Skeleton), organization settings page, real API data wiring, and keyboard navigation.
- **Sprint 10 — Conversation and message persistence** `[COMPLETED]`
    - Conversation CRUD, multipart/text message persistence, thread history APIs, title auto-generation policy, idempotency deduplication, and Next.js chat interface with history sidebar and message composer.
- **Sprint 11 — AI gateway, provider abstraction and model registry** `[COMPLETED]`
    - Provider-independent LLM and embedding interfaces, mock provider adapter (offline/deterministic), OpenAI adapter (direct HTTP without third-party vendor SDK), model registry with pricing/token normalization, exponential retry with jitter, cost & token usage logging, provider error mapping & sanitization, request character length limits, provider health checks, versioned prompt template registry with 4 built-in engineering templates. Integrated into conversation message dispatch.
- **Sprint 12 — Streamed chat experience** `[COMPLETED]`
    - Server-Sent Events (SSE) streaming endpoint (`/messages/stream`), incremental token deltas, usage frames, safe error sanitization, `[DONE]` terminal signal, `ContextWindowManager` truncation (count and character budget), cancellation/stop generation via `AbortController`, idempotency deduplication avoiding duplicate messages on reconnect, and Next.js streaming chat UI with real-time token rendering.
- **Sprint 13 — Knowledge ingestion and document processing** `[COMPLETED]`
    - Source-agnostic document upload, validation, 25MB ceiling, malware-scan integration point, text extraction (Markdown/TXT/code/PDF), normalization, sliding-window chunking with token overlap, SHA-256 deduplication, versioning, sync job status observability, and Next.js document library.
- **Sprint 14 — Hybrid retrieval, embeddings and citations** `[COMPLETED]`
    - Embedding persistence, pgvector similarity search, PostgreSQL lexical search, Reciprocal Rank Fusion (RRF), RAGService, source provenance citations, retrieval diagnostics, prompt injection containment, anti-hallucination refusal, and Next.js RAG search interface.
- **Sprint 15 — GitHub connector foundation and repository synchronization** `[COMPLETED]`
    - Provider registry, capability declarations, OAuth web flow, AES-256-GCM token encryption at rest, GitHub App/OAuth adapter, remote repository discovery, project linking, disconnect/revocation, HMAC-SHA256 webhook verification, audit logging, and Next.js connector management UI.
- **Sprint 16 — Codebase parsing, symbol extraction and dependency graph** `[COMPLETED]`
    - Repository metadata sync, commit metadata, recursive file tree enumeration, ignore and binary rules, incremental sync using commit & blob SHAs, SyncJob status observability, provenance metadata storage, and Next.js repository sync monitoring.
- **Sprint 17 — Codebase semantic search and repository Q&A** `[COMPLETED]`
    - Language-aware Python AST parsing and regex fallback for multi-language symbol extraction, imports, and code-aware chunking with line number boundaries.
    - Hybrid vector/lexical retrieval filtered for repository source documents with symbol name filtering.
    - Commit-grounded codebase Q&A with exact line range citations (`[file.py:lines]`), anti-hallucination refusal, and dedicated Next.js Code Intelligence interface.
- **Sprint 18 — Developer intelligence workflows** `[COMPLETED]`
    - Implemented 5 user-facing developer intelligence workflows: Explain Code, Explain Architecture, Investigate Bug, Suggest Tests, and Review Diff.
    - Enforced explicit inputs, repository evidence retrieval, line citations, strict separation of verified evidence from hypotheses, honest static AST/heuristic scanning, and visible uncertainty metrics.
    - Interactive Next.js Workflows dashboard connected to real backend endpoints.
- **Sprint 19 — Tool registry, policies and human approval** `[COMPLETED]`
    - Built typed tool registry with JSON schemas, risk tiers, and read/write execution policies.
    - Implemented human-in-the-loop approval workflow with deterministic SHA-256 immutable plan hash binding, argument tampering rejection, expiration enforcement, and full AuditLog recording.
    - Interactive Next.js Tool Registry and Action Approvals interface.
- **Sprint 20 — Sandboxed workspace and test execution engine** `[COMPLETED]`
    - Implemented bounded development task planning, plan hash approval gating, and isolated ephemeral workspace runner.
    - Applied path traversal guards, disk/memory limits, blocked sensitive patterns (.env, id_rsa), bounded test repair loops, independent secondary verification, and patch extraction.
    - Interactive Next.js Agent Tasks dashboard connected to real backend endpoints.
- **Sprint 21 — Draft pull request lifecycle and human verification** `[COMPLETED]`
    - Implemented pre-flight review bundle displaying changed files, unified diff, test results, base branch, and proposed head branch slug.
    - Enforced explicit human approval binding immutable plan hash; rejection on mismatch or unverified task.
    - Implemented secure token retrieval and decryption with AES-256-GCM, GitHub API draft PR dispatch, and immutable AuditLog recording.
    - Strictly prohibited automated merge under any circumstances.
    - Built interactive Next.js Pull Request review and gated creation dashboard.
    - Verified with comprehensive unit test coverage (`test_github_pull_requests.py`).

### Phase 6: Cross-Source Context & Hardening (Sprints 22–25)

- **Sprint 22 — Secondary engineering connector and context graph** `[COMPLETED]`
    - Implemented end-to-end Linear connector with OAuth 2.0 PKCE, webhook signature validation, and issue sync.
    - Built normalized cross-tool context graph models (`context_nodes`, `context_edges`) with migration `20261130_0004_context_graph.py`.
    - Added explainable semantic directed relationships (`resolves`, `implements`, `mentions`) with confidence scores.
    - Implemented cross-source contextual inquiry citing both GitHub and Linear sources with workspace tenant scoping and access control.
    - Built interactive Next.js Context Graph dashboard and search bar.
    - Covered in `test_context_graph.py` and `test_migrations.py`.
- **Sprint 23 — Security, privacy and threat-model hardening** `[COMPLETED]`
    - Completed threat-model review with owners and mitigations in `docs/SECURITY.md`.
    - Added `SecretRedactionFilter`, `SecurityHeadersMiddleware`, `RateLimitMiddleware`, and `validate_external_url` SSRF guard.
    - Implemented RBAC-gated workspace data export (`GET /privacy/export`) and purge (`DELETE /privacy/purge`) endpoints.
    - Added automated security hardening tests in `test_security_hardening.py`.
- **Sprint 24 — Observability, reliability and background operations** `[COMPLETED]`
    - Added Prometheus-compatible `MetricsRegistry` and `GET /metrics` endpoint.
    - Added separate `GET /worker/health` probe for background worker dependency readiness.
    - Implemented `compute_backoff_seconds`, `JobConcurrencyLimiter`, `handle_job_failure` (retry/dead-letter), and `recover_stuck_jobs`.
    - Documented operational procedures in `docs/RUNBOOK.md` and verified in `test_observability_reliability.py`.
- **Sprint 25 — UX completion, accessibility and performance** `[COMPLETED]`
    - Added skip-to-content keyboard link, ARIA attributes, and `#main-content` landmark in `AppShell`.
    - Documented UX, accessibility, and performance standards in `docs/FRONTEND_UX.md`.
    - Verified full Next.js production build, ESLint, and TypeScript typecheck.

### Phase 7: Deployment & Release Verification (Sprints 26–28)

- **Sprint 26 — Production deployment and infrastructure runbooks** `[COMPLETED]`
    - Added `render.yaml` Blueprint for `kontexa-api` (with `preDeployCommand: uv run alembic upgrade head` and `/ready` health check) and `kontexa-worker`.
    - Added `frontend/vercel.json` with Next.js framework config and security headers.
    - Documented Aiven PostgreSQL (`pgvector`, TLS, backups), environment isolation, CORS, and OAuth callbacks in `docs/DEPLOYMENT.md`.
- **Sprint 27 — End-to-end verification, smoke tests and penetration testing** `[COMPLETED]`
    - Added E2E API surface, concurrent load burst, and failure-mode tests in `test_e2e_load_failure.py`.
    - Documented measured limits and failure behavior in `docs/VALIDATION_REPORT.md`.
- **Sprint 28 — Release documentation, demo environment and launch readiness** `[COMPLETED]`
    - Created `docs/TECHNICAL_GUIDE.md`, `CHANGELOG.md`, and `docs/RELEASE_CHECKLIST.md` with synthetic demo script, known limitations, and release verification.
