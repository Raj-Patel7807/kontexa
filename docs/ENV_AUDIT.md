# Environment Variable Audit — Kontexa

| Variable | Required | Used By | Purpose | Production Configuration | Status |
| :--- | :---: | :--- | :--- | :--- | :--- |
| `APP_ENV` | Yes | Backend | Runtime environment | `production` | OK |
| `DEBUG` | Yes | Backend | Debug mode flag | `false` | OK |
| `DATABASE_URL` | Yes | Backend, Alembic | Async PostgreSQL DSN | `postgresql+asyncpg://...` (Aiven) | OK |
| `DATABASE_SSL_MODE` | Yes | Backend, Alembic | TLS enforcement | `require` | OK |
| `DATABASE_CA_CERT` | Yes (Aiven) | Backend, Alembic | Aiven CA PEM path or inline PEM | Inline PEM content in Render | OK |
| `REDIS_URL` | Yes | Backend, Worker | Redis connection DSN | `rediss://...` | OK |
| `CSRF_SECRET` | Yes | Backend | HMAC CSRF signing key | 32+ byte random hex | OK |
| `CONNECTOR_ENCRYPTION_KEY` | Yes | Backend | AES-256-GCM token key | 32+ byte random secret | OK |
| `SESSION_COOKIE_SECURE` | Yes | Backend | HTTPS-only cookie flag | `true` | OK |
| `SESSION_COOKIE_SAMESITE` | Yes | Backend | Cross-origin cookie policy | `none` (auto-set in prod) | OK |
| `CORS_ORIGINS` | Yes | Backend | Allowed frontend origins | `["https://kontexa-ai.vercel.app"]` | OK |
| `AI_DEFAULT_PROVIDER` | Yes | Backend | Default LLM adapter | `gemini` or `openai` | OK |
| `GEMINI_API_KEY` | Conditional | Backend | Google Gemini API key | Set when `AI_DEFAULT_PROVIDER=gemini` | OK |
| `OPENAI_API_KEY` | Conditional | Backend | OpenAI API key | Set when `AI_DEFAULT_PROVIDER=openai` | OK |
| `GOOGLE_CLIENT_ID` | Conditional | Backend | Google OIDC client ID | Google Cloud Console ID | OK |
| `GOOGLE_CLIENT_SECRET` | Conditional | Backend | Google OIDC secret | Server-side only | OK |
| `GOOGLE_REDIRECT_URI` | Conditional | Backend | Google callback URL | `https://kontexa-ai.vercel.app/auth/google/callback` | OK |
| `GITHUB_CLIENT_ID` | Conditional | Backend | GitHub OAuth App ID | GitHub Developer Settings | OK |
| `GITHUB_CLIENT_SECRET` | Conditional | Backend | GitHub OAuth secret | Server-side only | OK |
| `GITHUB_LOGIN_REDIRECT_URI` | Conditional | Backend | GitHub login callback | `https://kontexa-ai.vercel.app/auth/github/callback` | OK |
| `GITHUB_REDIRECT_URI` | Conditional | Backend | GitHub connector callback | `https://kontexa-ai.vercel.app/connectors/github/callback` | OK |
| `LINEAR_CLIENT_ID` | Conditional | Backend | Linear OAuth client ID | Linear OAuth Settings | OK |
| `LINEAR_CLIENT_SECRET` | Conditional | Backend | Linear OAuth secret | Server-side only | OK |
| `LINEAR_REDIRECT_URI` | Conditional | Backend | Linear connector callback | `https://kontexa-ai.vercel.app/connectors/linear/callback` | OK |
| `NEXT_PUBLIC_API_URL` | Yes | Frontend | Backend API base URL | `https://kontexa.onrender.com` | OK |
| `NEXT_PUBLIC_APP_URL` | Yes | Frontend | Frontend public origin | `https://kontexa-ai.vercel.app` | OK |
