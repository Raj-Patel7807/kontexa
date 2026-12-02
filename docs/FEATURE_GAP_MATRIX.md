# Feature Gap Matrix — Kontexa

| Feature | Status | Evidence | Gap / Next Step |
| :--- | :---: | :--- | :--- |
| Email/Password Auth & Sessions | **Implemented** | `api/auth.py`, `services/auth.py` | Working |
| Google OIDC & GitHub OAuth Login | **Implemented** | `services/oauth_login.py`, `auth/*/callback/page.tsx` | Add JWKS signature verification (SEC-01) |
| Workspace & Project RBAC | **Implemented** | `api/workspaces.py`, `services/workspaces.py` | Working |
| AI Gateway (Mock, OpenAI, Gemini) | **Implemented** | `ai/gateway.py`, `ai/providers/gemini.py` | Working |
| SSE Streaming Chat | **Implemented** | `api/conversations.py`, `chat/context.py` | Working |
| Document Ingestion & Hybrid RAG | **Implemented** | `services/knowledge.py`, `services/rag.py` | Add Redis query cache |
| GitHub & Linear Connectors | **Partial** | `connectors/github.py`, `connectors/linear.py` | Wire frontend connector callbacks to backend POST (PROD-01) |
| Background Worker Queue | **Partial** | `worker/main.py`, `worker/reliability.py` | Connect polling loop to `SyncJob` queue (PROD-02) |
| Agent Tasks & Draft PRs | **Implemented** | `services/tasks.py`, `services/pull_requests.py` | Persist `AgentTask` in DB (ARCH-03) |
