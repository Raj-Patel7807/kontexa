# Kontexa Technical Project Guide

---

## 1. Architecture Overview

Kontexa is a **modular monolith** built with **FastAPI (Python 3.12+)**, **Next.js App Router (TypeScript)**, **PostgreSQL 16 (`pgvector`)**, and **Redis 7**:

- **API Layer** (`kontexa.api`): Route handlers parse inputs, enforce authentication/CSRF/RBAC, and delegate to domain services.
- **Domain Services** (`kontexa.services`): Encapsulate business logic (Auth, Workspaces, Conversations, Knowledge, RAG, Connectors, Sync, Code Intelligence, Workflows, Tools, Agent Tasks, Pull Requests, Context Graph, Privacy).
- **Persistence** (`kontexa.database`): SQLAlchemy 2.0 async ORM with strict `workspace_id` tenant scoping and linear Alembic migrations (`20260811_0001` through `20261130_0004`).
- **AI Gateway** (`kontexa.ai`): Provider-independent LLM & embedding interface with deterministic `MockAIProvider` for offline/CI testing and HTTP-based `OpenAIProvider` (no third-party vendor SDKs in domain modules).

---

## 2. Key Data Flows & Trade-Offs

- **Hybrid RAG & Code Intelligence**: Combines `pgvector` cosine similarity with PostgreSQL full-text/substring lexical search via Reciprocal Rank Fusion (RRF). Retrieved chunks are wrapped in `<context></context>` untrusted-data delimiters.
- **Cross-Tool Context Graph**: Normalizes GitHub (`repository`, `pull_request`, `commit`) and Linear (`issue`) artifacts into `context_nodes` and `context_edges` with explainable relationships (`resolves`, `implements`).
- **Bounded Agent Execution**: Splits **Planning** (produces SHA-256 `plan_hash`) from **Execution** (isolated ephemeral workspace with path-traversal guards and blocked `.env`/`id_rsa` patterns). Draft PR creation requires explicit human approval matching `plan_hash`; auto-merge is prohibited.
- **Trade-Off**: Modular monolith over microservices keeps transactions ACID and deployment simple (2 Render services + 1 Vercel app), while preserving clean service boundaries for future extraction.
