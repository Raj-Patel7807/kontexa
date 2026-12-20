# Kontexa Frontend

Next.js 16 App Router client for the Kontexa API. All pages are client components.

- `src/app/(auth)/`, `src/app/auth/` - sign-in pages and the GitHub callback.
- `src/app/(app)/(main)/` - workspace pages: dashboard, repositories, tasks, settings.
- `src/app/(app)/repositories/[id]/` - the repository studio: code, chat, explain, bugs, tests,
  review, tasks, settings.
- `src/lib/api.ts` - the only `fetch` wrapper: API base URL, cookies, CSRF, error mapping, 401
  handling. `queries.ts` builds the TanStack Query hooks and live updates on it.
- `src/components/` - UI primitives (`ui/`), shell and feature components.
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
