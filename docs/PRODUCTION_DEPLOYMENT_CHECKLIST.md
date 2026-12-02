# Production Deployment Checklist — Kontexa

1. **Aiven PostgreSQL**: Enable `vector` extension (`CREATE EXTENSION IF NOT EXISTS vector;`), copy `DATABASE_URL` and `ca.pem` content.
2. **Render (`kontexa-api` & `kontexa-worker`)**: Set all `sync: false` secrets from `docs/PRODUCTION_ENV_MATRIX.md` (including `DATABASE_CA_CERT`, `GEMINI_API_KEY`, `CORS_ORIGINS=["https://kontexa-ai.vercel.app"]`).
3. **Vercel (`kontexa-ai.vercel.app`)**: Set `NEXT_PUBLIC_API_URL=https://kontexa.onrender.com`, `NEXT_PUBLIC_APP_URL=https://kontexa-ai.vercel.app`, `NEXT_PUBLIC_APP_ENV=production`.
4. **OAuth Consoles**: Register exact callback URLs (`/auth/google/callback`, `/auth/github/callback`, `/connectors/github/callback`, `/connectors/linear/callback`).
5. **Smoke Test**: Verify `GET https://kontexa.onrender.com/health` returns `200 OK` (`status: "ok"`) and `https://kontexa-ai.vercel.app/login` signs in cleanly.
