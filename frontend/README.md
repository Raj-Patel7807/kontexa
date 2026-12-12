# Kontexa Frontend

Next.js 16 App Router client for the Kontexa API. All pages are client components.

- `src/app/(app)/` - signed-in pages. `layout.tsx` wraps them in `WorkspaceProvider` (session,
  workspace, project, role) and `AppShell` (navigation, workspace and project switchers).
  Primary navigation is Chat, Knowledge, Connections and Settings; developer tools are grouped
  below.
- `src/app/login`, `register`, `auth/*/callback` - sign-in flows.
- `src/app/lib/api.ts` - the only `fetch` wrapper: API base URL, cookies, CSRF, error mapping,
  401 handling. The domain clients in `src/app/lib/*.ts` build on it.
- `src/app/lib/query-cache.ts`, `use-query.ts`, `queries.ts` - in-memory data cache with
  background refresh and hover prefetch.
- `src/components/` - feature components (`chat/`, `knowledge/`, `connections/`, `settings/`)
  and UI primitives (`ui/`).
- `src/tests/` - unit tests run with `node --test` (Node 22+).

## Run locally

```bash
cp .env.example .env.local
npm install
npm run dev
```

The browser calls the API at `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`). It is read
at build time; `next build` also loads `.env.production`, so set it explicitly for a local
production build. See [docs/DEVELOPMENT.md](../docs/DEVELOPMENT.md) for the full stack.

## Verification

```bash
npm run lint
npm run typecheck
npm test
npm run build
```
