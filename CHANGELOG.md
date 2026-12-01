# Changelog

## [1.0.0-rc1] — 2026-12-01

### Added

- **Foundation & Auth (Sprints 01–08)**: FastAPI modular monolith, Pydantic Settings, Alembic linear migrations, PBKDF2 + HttpOnly cookie sessions, HMAC CSRF, workspace/project RBAC.
- **AI & Knowledge (Sprints 09–14)**: Provider-independent AI Gateway, SSE streaming chat, document ingestion (MD/TXT/PDF/code), hybrid vector + lexical RRF retrieval with citations.
- **GitHub & Code Intelligence (Sprints 15–18)**: GitHub OAuth connector (AES-256-GCM encrypted tokens), incremental repo sync, Python AST + regex symbol indexing, 5 developer intelligence workflows.
- **Agent Execution & Draft PRs (Sprints 19–21)**: Typed tool registry, SHA-256 `plan_hash` human approval gating, isolated sandbox runner with bounded repair loop, gated GitHub draft PR creation.
- **Cross-Tool Context Graph (Sprint 22)**: Linear OAuth connector, `context_nodes`/`context_edges` graph, explainable cross-source queries.
- **Security, Ops & Release Readiness (Sprints 23–28)**: Log secret redaction, security headers, rate limiting, SSRF guard, workspace privacy export/purge, Prometheus `/metrics`, `/worker/health`, job retry/dead-letter/recovery, Render/Vercel deployment blueprints, and E2E/load validation.
