# UX Audit — Kontexa

## 1. Current State
- Homepage (`page.tsx`), `/login`, and `/register` have been redesigned with a minimal `#09090b` / `zinc-900` / `indigo-600` aesthetic.
- `AppShell` includes skip-to-content keyboard link, responsive mobile drawer, and workspace switcher.

## 2. UX Issues & Simplification Plan

| ID | Severity | File / Module | Root Cause | Proposed Solution | Acceptance Criteria |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **UX-01** | **Medium** | `frontend/src/components/app-shell.tsx` | 11 top-level sidebar items (`Dashboard`, `Chat`, `Code Intelligence`, `Workflows`, `Tools & Policies`, `Agent Tasks`, `Pull Requests`, `Context Graph`, `Repositories`, `Settings`) create cognitive overload. | Group into 6 primary sections: `Overview`, `AI Workspace`, `Repositories`, `Knowledge`, `Workflows`, `Settings` (with `Connectors` & `Pull Requests` accessible as sub-tabs). | Sidebar has <= 7 top-level items with clear active states. |
| **UX-02** | **Medium** | `frontend/src/app/dashboard/page.tsx` | Dashboard and authenticated pages do not yet uniformly use `PageHeader`, `CodeBlock`, and `Toast`. | Standardize all authenticated pages on `PageHeader` + `Toast` notifications. | Consistent header, breadcrumbs, and feedback across all routes. |
| **UX-03** | **Low** | `frontend/src/app/chat/page.tsx` | Streaming chat works, but code blocks in responses lack the `CodeBlock` copy button in all views. | Render fenced code blocks through `CodeBlock`. | Every code snippet has a working Copy button. |
