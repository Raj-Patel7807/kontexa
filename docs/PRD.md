# Product Requirements

What Kontexa is for, what it does today and what it deliberately does not do. How it is built is
in [ARCHITECTURE.md](ARCHITECTURE.md); the reasons behind the main choices are in
[DECISIONS.md](DECISIONS.md).

## Problem

Engineering knowledge is spread across code, issue trackers and documents. Answering "why does
this work like this?" or "where is this handled?" means jumping between tools and stitching the
answer together by hand. General-purpose AI assistants help, but they cannot see a team's private
material and they rarely show where an answer came from.

## Goal

Kontexa is a workspace where a small engineering team can put its documents and repositories in
one place and ask questions about them, with answers that point back to the exact source. It also
lets an AI agent propose code changes, but only behind explicit human approval.

Success means:

- An answer about the team's material cites the document passage or file and line it is based on.
- No user can read or change another workspace's data.
- Nothing is written to a repository without a person approving the exact plan first.

## Intended users

- **Developers** who want to search and question their codebase and project documents.
- **Team leads and admins** who manage a workspace, its members and its connected tools.

Kontexa is a student project. It targets small teams and single developers, not enterprises.

## Core features

- **Accounts and workspaces**: email/password, Google and GitHub sign-in; workspaces with
  projects, members and four roles (viewer, member, admin, owner).
- **Chat**: persistent conversations with streamed replies, stop, retry, rename and delete.
- **Knowledge**: upload or paste documents, then ask questions answered from those documents with
  citations to the exact chunk.
- **Connections**: link GitHub and Linear through OAuth; link GitHub repositories to a project and
  sync them in the background, also triggered by push webhooks.
- **Developer tools**: code search and Q&A with file and line citations; workflows that explain
  code or architecture, investigate a bug, suggest tests or review a diff; a context graph that
  links Linear issues to GitHub pull requests.
- **Agent tasks**: the agent plans a change, the developer approves the exact plan, the agent
  generates a patch with syntax checks, and the developer can open it as a draft pull request.
- **Privacy**: workspace export (admin) and permanent deletion (owner).

## Main workflows

1. **Ask your documents**: sign up, create a workspace and a project, upload a document in
   Knowledge, ask a question and open the cited passage.
2. **Ask your code**: connect GitHub in Connections, link a repository to the project, sync it, then
   use Code search or a developer workflow.
3. **Propose a change**: describe a goal in Tasks, review the plan, approve it, review the patch and
   create a draft pull request.
4. **Manage the team**: invite members, change roles, create projects, export or delete the
   workspace in Settings.

## Functional requirements

- Every API route that touches tenant data checks the caller's workspace membership and role on
  the server.
- State-changing requests made with a session require a valid CSRF token.
- Answers from Knowledge and Code list the sources they used; when nothing relevant is found the
  answer says it is not grounded.
- Write operations by the agent require an approval bound to the plan's hash.
- Connector tokens are encrypted before they are stored.
- Repository syncs run in a background worker and retry on failure.

## Non-functional requirements

- **Security**: hashed passwords and session tokens, signed OAuth state, rate limiting, security
  headers, secrets redacted from logs. See [SECURITY.md](../SECURITY.md).
- **Simplicity**: one backend codebase (API and worker), one database, no message broker.
- **Portability**: AI providers sit behind a gateway; switching between Gemini and OpenAI is a
  configuration change.
- **Operability**: health and readiness endpoints, request ids in logs, migrations with
  downgrades, container images that run as a non-root user.
- **Testability**: a mock AI provider so the full app runs and is tested without API keys.

## Out of scope

- Slack, Jira, Notion, Confluence, Sentry or other connectors beyond GitHub and Linear.
- Running tests or arbitrary commands on the server for agent patches.
- Auto-merging pull requests or pushing to default branches.
- Billing, usage quotas, SSO/SAML and audit export.
- Native mobile apps (the web app is responsive).

## Feature status

Checked against the code and the test suite on 2026-12-12.

- **Implemented**: reachable through the API or UI and covered by passing tests.
- **Partial**: real code exists, but part of the workflow is missing or not wired.
- **Missing**: not built.
- **Blocked**: cannot be completed or verified without an external dependency.

"Tests" means the backend pytest suite (330 passing without services, 339 with
`KONTEXA_TEST_DATABASE_URL` pointing at PostgreSQL + pgvector, as in CI) and the frontend unit tests (26
passing). UI journeys were exercised in a browser against the production Docker images with the
mock AI provider. No live external provider (Google, GitHub, Linear, Gemini) was called.

| Area | Feature | Status | Evidence / gap |
| :--- | :--- | :---: | :--- |
| Foundation | App factory, settings validation, logging, error handlers | Implemented | `main.py`, `core/`; `test_config.py`, `test_errors.py` |
| Foundation | Health, live, ready, worker health, metrics | Implemented | `api/health.py`, `core/metrics.py`; `test_health.py`. Metrics are per process. |
| Auth | Email/password, sessions, CSRF, logout | Implemented | `api/auth.py`, `core/security.py`; `test_auth.py`, `test_security.py` |
| Auth | Google and GitHub login | Implemented | `services/oauth_login.py`; `test_oauth_login.py`. Live providers not verified. |
| Tenancy | Workspaces, projects, members, roles | Implemented | `services/workspaces.py`; `test_workspaces.py` including cross-tenant tests |
| Chat | Persistent conversations, SSE streaming, stop | Implemented | `services/conversations.py`, `api/conversations.py`; `test_conversations.py`, `test_chat_streaming.py`, `sse.test.ts` |
| Chat | History, rename/delete, retry, Markdown, mobile layout | Implemented | `(app)/chat/page.tsx`, `components/chat/`; `markdown.test.ts`; checked in a browser |
| Chat | Citations in chat | Missing | Chat does not retrieve; cited answers come from Knowledge → Ask. |
| AI | Gateway with mock, OpenAI and Gemini providers | Implemented | `ai/gateway.py`, `ai/providers/`; `test_ai_gateway.py`, `test_gemini_provider.py` (mocked HTTP). Live Gemini calls not verified. |
| Knowledge | Upload, extraction, chunking, deduplication | Implemented | `services/knowledge.py`; `test_knowledge_ingestion.py` |
| Knowledge | Embeddings, hybrid retrieval, cited answers | Implemented | `knowledge/hybrid.py`, `services/rag.py`; `test_rag.py`, `test_e2e_journeys_postgres.py`. No semantic-similarity floor yet, so an unrelated question still cites the nearest chunk. |
| Knowledge | Upload, ask with sources, delete (UI) | Implemented | `(app)/knowledge/page.tsx`, `components/knowledge/`; checked in a browser |
| Connectors | GitHub/Linear OAuth and connect from the UI | Implemented | `services/connectors.py`, `components/connector-callback.tsx`; `test_connectors.py`. Live providers not verified. |
| Connectors | GitHub webhooks | Implemented | Signature required; default-branch pushes queue a sync. `test_connectors.py`, `test_repository_sync.py` |
| Connectors | Linear team selection and stored sync | Missing | Linear issues are fetched only for the context graph; no Linear webhook. |
| Repositories | Sync and incremental indexing | Implemented | `services/sync.py`, worker; `test_sync_postgres.py`. Not verified with a real repository. |
| Code | Parsing, symbol index, code Q&A with line citations | Implemented | `code/`, `services/code.py`; `test_code_intelligence.py` |
| Workflows | Explain code/architecture, investigate bug, suggest tests, review diff | Implemented | `services/workflows.py`; `test_developer_workflows.py` |
| Context graph | GitHub + Linear graph and queries | Implemented | `services/context_graph.py`; `test_context_graph.py` |
| Agent | Tool registry, risk tiers, plan-hash approvals, audit log | Implemented | `tools/`, `services/tools.py`; `test_tools_and_approvals.py` |
| Agent | Task planning and approval | Implemented | `services/tasks.py`; `test_agent_tasks.py` |
| Agent | Patch generation and verification | Partial | Real LLM patches with Python/JSON syntax checks. Test commands are intentionally never executed. |
| Agent | Draft pull request creation | Implemented | `test_github_pull_requests.py` with a mocked transport. Not verified against live GitHub. |
| Worker | Background job processing | Implemented | `worker/jobs.py`; `test_worker.py`, `test_worker_postgres.py` |
| Security | Headers, rate limiting, CSRF on all session writes, log redaction | Implemented | `core/security_middleware.py`, `api/deps.py`, `core/logging.py`; `test_security_hardening.py`, `test_csrf_coverage.py`. Rate limiting relies on a trusted-proxy setting in production. |
| Privacy | Workspace export and purge | Implemented | `services/privacy.py`; `test_security_hardening.py`; Settings → Data |
| Quality | End-to-end journeys and cross-tenant denial | Implemented | `test_e2e_journeys_postgres.py` (runs in CI with PostgreSQL) |
| Frontend | App shell, auth pages, navigation, command menu | Implemented | `(app)/layout.tsx`, `app-shell.tsx`, `command-palette.tsx`. Developer tool pages were reviewed in a browser but not exercised with a connected repository. |
| Frontend | Branding: logo, app icons, link previews, page titles, 404 and error pages | Implemented | `components/brand/logo.tsx`, `app/icon.svg`, `apple-icon.tsx`, `opengraph-image.tsx`, `manifest.ts`, `not-found.tsx`, `error.tsx`; checked in a browser against the production image |
| Frontend | Sign-in callback screens with progress, plain-language errors and retry; outage-aware error messages | Implemented | `components/auth/auth-callback.tsx`, `login-callback.tsx`, `app/lib/errors.ts`; checked in a browser with expired, cancelled and 503 responses |
| Frontend | Landing page interaction: pointer tilt and a draggable example context graph; no automatic motion under reduced motion | Implemented | `components/landing/tilt-card.tsx`, `context-graph-3d.tsx`; checked in a browser at desktop and phone widths |
| API | Database outage returns 503 `SERVICE_UNAVAILABLE` with `Retry-After` instead of 500 | Implemented | `core/exceptions.py`; `test_errors.py` |
| Frontend | Client data cache and hover prefetch | Implemented | `app/lib/query-cache.ts`, `use-query.ts`, `queries.ts`; `query-cache.test.ts` |
| Frontend | Automated tests | Partial | 26 unit tests for pure modules. No component or end-to-end browser tests. |
| Infra | Docker Compose, CI, Render and Vercel config | Implemented | Images built and the Compose stack run locally. CI is defined but has not run on GitHub. |
| Deployment | Production on Render, Vercel and Aiven | Blocked | Needs access to the hosted services and credentials; not deployed. |

## Known limitations

- Not deployed; the production configuration has only been exercised locally.
- No live call to Gemini, Google, GitHub or Linear has been verified.
- PDF extraction is basic and only reads uncompressed text.
- Knowledge ingestion runs inside the upload request, so very large files make the request slow.
- Vector search is an exact scan without an index; fine for small projects, slow for large ones.
- No per-workspace AI usage quota.
- Rate-limit fallback counters are kept in memory when Redis is unavailable.
- `/metrics` is unauthenticated and per process.
- No Content-Security-Policy header yet.

## Roadmap

Ideas for later, none of them started:

- Citations inside chat by retrieving from Knowledge during a conversation.
- A relevance floor for retrieval, calibrated with real embeddings.
- Linear team selection, stored issue sync and Linear webhooks.
- Moving document ingestion to the worker.
- A vector index once projects grow large.
- Per-workspace AI quotas.
- Component and browser end-to-end tests for the frontend.
- A Content-Security-Policy header.
