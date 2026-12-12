# Frontend UX Report

State of the web app after the frontend phase (2026-12-12). It covers design decisions, the user
journeys that work, what was checked, and what was not.

## 1. Decisions

- **Stay on Next.js 16 (App Router).** Migrating to Vite would change the build, routing and
  Vercel deployment and bring no user-facing gain. ADR-023 has the reasoning.
- **One signed-in layout.** Pages live in the `src/app/(app)/` route group. Its layout loads the
  session, workspaces and projects once (`components/workspace-provider.tsx`) and renders the
  shell. Pages remount when the workspace or project changes, so there are no stale-state reset
  effects.
- **Information architecture.** The primary navigation has four items: Chat, Knowledge,
  Connections and Settings. A collapsible **Developer tools** group holds code search, agent
  tasks, pull requests, workflows, the context graph, and tools & approvals. The old Dashboard,
  RAG and Repositories routes redirect to Chat, Knowledge and Connections.
- **One API client.** All requests go through `src/app/lib/api.ts` (ADR-024). It attaches the
  CSRF token to mutating requests and turns backend errors into readable messages. On a 401 it
  sends the user to the login page with a "session expired" notice and a return path.
- **Safe Markdown.** Assistant and RAG answers are parsed into an AST and rendered as React
  elements; no HTML is interpreted (ADR-025).
- **No fake data.** Every list comes from the backend. A control that cannot work for the
  current user is disabled, and its label or tooltip says why (for example "Only admins can
  connect providers" or "Viewers cannot send messages").
- **Look.** A dark zinc palette, the Geist font, one accent colour and plain cards, with no new UI
  library.

## 2. Journeys

| Journey | Behaviour |
| :--- | :--- |
| Sign in / register | Email login, Google and GitHub buttons. After login you return to the page you asked for, and links pointing to other sites are rejected. "Account created" and "session expired" notices. |
| First run | No workspace leads to "Create your first workspace". Projects are created from the sidebar or Settings. |
| Chat | The first message creates the conversation, and the URL (`?c=`) reopens it. The server sets the title. Rename uses a dialog and delete asks for confirmation. Replies stream with **Stop**. A failed reply shows **Retry**. Markdown covers tables and code blocks, which have **Copy**. Enter sends and Shift+Enter adds a line. The view stays pinned to the bottom unless you scroll up. On mobile, history opens as a drawer. There are empty, loading, error and offline states. |
| Knowledge | Upload a file or paste text. Type and size (25 MB) are checked before sending, then "Uploading and indexing…" shows. Failures show the backend message and can be retried. Documents can be filtered and their chunks viewed; delete asks for confirmation. **Ask** answers from the project's documents. Each source opens the cited chunk, and a notice shows when an answer is not backed by the documents. |
| Connections | GitHub and Linear cards show connection state. Connect and disconnect are admin-only, and disconnect asks for confirmation. OAuth callback pages show progress, success and error. An unconfigured provider says what the administrator must set. For linked repositories you see the status, last sync, **Sync now**, job history with error messages, and polling while a sync runs. |
| Settings | Rename the workspace (admin). List, switch and create projects. Add members by email, change roles and remove members (admin; only owners can grant owner). Leave the workspace. Account and sign out. Export data as JSON (admin). Delete the workspace by typing its name (owner). |

## 3. Accessibility and responsive behaviour

- A skip link and landmarks (`nav`, `main`). Visible `:focus-visible` outlines. Reduced motion is
  respected.
- Dialogs trap focus, close on Escape and return focus to their opener. Destructive actions use
  `ConfirmDialog`.
- Streaming replies and status changes are announced through `aria-live` regions. Form fields have
  labels and `autoComplete` hints.
- Below the `md` breakpoint, navigation and chat history become drawers that close on Escape.
  Checked at a 390 px width.

## 4. Verification

Commands, run on the final tree with Node 22:

| Command | Result |
| :--- | :--- |
| `npm run lint` | 0 problems |
| `npm run typecheck` | clean |
| `npm test` | 18 tests, 18 pass (API client, SSE parser, Markdown, redirect safety) |
| `npm run build` | compiled, 23/23 static pages |
| Backend `ruff check`, `ruff format --check`, `mypy`, `pytest` | clean; 321 passed, 4 skipped (PostgreSQL tests) |

**Live check.** The production build was run against the local backend with `APP_ENV=development`,
the mock AI provider and a disposable PostgreSQL 16 + pgvector database, and driven in a real
browser. These flows were checked:

- A signed-out redirect and its return path.
- Registration, login and sign out.
- Creating a workspace (owner role shown) and a project.
- Chat: send, streamed reply, server title, reopening by URL, and mobile layout.
- Knowledge: text indexed with chunks shown, and an ungrounded answer with its notice.
- Connections: the not-configured message.
- Settings: an unknown member email shows the backend error.
- Confirm dialogs: Escape cancels.

This found and fixed a bug: a new workspace showed role "undefined", which disabled chat.

## 5. Not verified / known gaps

- **Not checked live:**
  - Stopping mid-stream, because the mock reply finishes at once.
  - Real Gemini, Google, GitHub and Linear, including the OAuth callbacks.
  - Repository sync with a real repository.
  - Citation cards, because mock embeddings never pass the relevance cutoff.
  - Uploading a real file (only pasted text was tried).
  - Session-expiry redirect (only the logic was checked).
- **Developer tool pages** were moved onto the shared session but only checked by lint,
  typecheck and build.
- **Chat has no citations.** The conversation endpoint does not use retrieval; grounded answers
  with sources are only in Knowledge → Ask.
- **No component or end-to-end test suite.** Unit tests cover pure modules only.
- **Build-time API URL.** `NEXT_PUBLIC_API_URL` is baked in at build time. A local production
  build picks up `.env.production` unless it is overridden.
- **Slow local loads on Windows.** Pages took 10–15 s to load even though the backend answered in
  under 20 ms. The likely cause is `localhost` resolving to IPv6 while uvicorn listens on
  `127.0.0.1`. Using `127.0.0.1` in the API URL should avoid it; this was not confirmed.
