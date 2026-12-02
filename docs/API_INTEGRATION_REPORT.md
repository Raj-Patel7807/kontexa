# API Integration Report — Kontexa

| Domain | Backend Router | Frontend Client | Status |
| :--- | :--- | :--- | :---: |
| Health & Metrics | `/health`, `/live`, `/ready`, `/worker/health`, `/metrics` | UptimeRobot / Render probes | Connected |
| Auth & OAuth | `/api/v1/auth/*` (login, register, google, github, me, csrf) | `app/lib/auth.ts`, `login`, `register`, `auth/*/callback` | Connected |
| Workspaces & Projects | `/api/v1/workspaces/*` | `app/lib/workspaces.ts`, `dashboard`, `settings` | Connected |
| Conversations & Chat | `/api/v1/workspaces/{id}/conversations/*` | `app/lib/conversations.ts`, `chat` | Connected |
| Knowledge & RAG | `/api/v1/workspaces/{id}/projects/{p}/documents/*`, `/rag/*` | `app/lib/knowledge.ts`, `app/lib/rag.ts` | Connected |
| Code & Workflows | `/api/v1/workspaces/{id}/projects/{p}/code/*`, `/workflows/*` | `app/lib/code.ts`, `app/lib/workflows.ts` | Connected |
| Tools, Tasks & PRs | `/tools/*`, `/tasks/*`, `/pull-requests/*` | `app/lib/tools.ts`, `tasks.ts`, `pull_requests.ts` | Connected |
| Context Graph | `/api/v1/workspaces/{id}/context-graph/*` | `app/lib/context_graph.ts`, `context-graph` | Connected |
| Privacy Governance | `/api/v1/workspaces/{id}/privacy/export`, `/purge` | Backend API (ADMIN/OWNER) | Backend-only |
