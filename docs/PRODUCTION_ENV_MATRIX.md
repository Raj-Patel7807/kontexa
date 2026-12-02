# Production Environment Variable Matrix — Kontexa

| Variable | Service | Where to Configure | Secret? | Production Value / Format | Redeploy? |
| :--- | :--- | :--- | :---: | :--- | :---: |
| `APP_ENV` | API, Worker | Render (`render.yaml`) | No | `production` | Yes |
| `DEBUG` | API, Worker | Render (`render.yaml`) | No | `false` | Yes |
| `DATABASE_SSL_MODE` | API, Worker | Render (`render.yaml`) | No | `require` | Yes |
| `DATABASE_URL` | API, Worker | Render Dashboard | **Yes** | `postgresql+asyncpg://...` (Aiven) | Yes |
| `DATABASE_CA_CERT` | API, Worker | Render Dashboard | No | Aiven CA PEM content | Yes |
| `REDIS_URL` | API, Worker | Render Dashboard | **Yes** | `rediss://:<pw>@<host>:<port>/0` | Yes |
| `CSRF_SECRET` | API | Render Dashboard | **Yes** | 32+ byte random hex | Yes |
| `CONNECTOR_ENCRYPTION_KEY` | API, Worker | Render Dashboard | **Yes** | 32+ byte random secret | Yes |
| `SESSION_COOKIE_SECURE` | API | Render (`config.py` auto) | No | `true` | Yes |
| `SESSION_COOKIE_SAMESITE` | API | Render (`config.py` auto) | No | `none` (Vercel -> Render) | Yes |
| `CORS_ORIGINS` | API | Render Dashboard | No | `["https://kontexa-ai.vercel.app"]` | Yes |
| `AI_DEFAULT_PROVIDER` | API, Worker | Render Dashboard | No | `gemini` (or `openai`) | Yes |
| `GEMINI_API_KEY` | API, Worker | Render Dashboard | **Yes** | Google AI Studio key | Yes |
| `GEMINI_MODEL` | API, Worker | Render Dashboard | No | `gemini-2.0-flash` | Yes |
| `GOOGLE_CLIENT_ID` | API | Render Dashboard | No | Google Cloud OAuth Client ID | Yes |
| `GOOGLE_CLIENT_SECRET` | API | Render Dashboard | **Yes** | Google Cloud OAuth Secret | Yes |
| `GOOGLE_REDIRECT_URI` | API | Render Dashboard | No | `https://kontexa-ai.vercel.app/auth/google/callback` | Yes |
| `GITHUB_CLIENT_ID` | API | Render Dashboard | No | GitHub OAuth Client ID | Yes |
| `GITHUB_CLIENT_SECRET` | API | Render Dashboard | **Yes** | GitHub OAuth Secret | Yes |
| `GITHUB_LOGIN_REDIRECT_URI` | API | Render Dashboard | No | `https://kontexa-ai.vercel.app/auth/github/callback` | Yes |
| `GITHUB_REDIRECT_URI` | API | Render Dashboard | No | `https://kontexa-ai.vercel.app/connectors/github/callback` | Yes |
| `GITHUB_WEBHOOK_SECRET` | API | Render Dashboard | **Yes** | Random HMAC secret | Yes |
| `LINEAR_CLIENT_ID` | API | Render Dashboard | No | Linear OAuth Client ID | Yes |
| `LINEAR_CLIENT_SECRET` | API | Render Dashboard | **Yes** | Linear OAuth Secret | Yes |
| `LINEAR_REDIRECT_URI` | API | Render Dashboard | No | `https://kontexa-ai.vercel.app/connectors/linear/callback` | Yes |
| `LINEAR_WEBHOOK_SECRET` | API | Render Dashboard | **Yes** | Random HMAC secret | Yes |
| `NEXT_PUBLIC_API_URL` | Frontend | Vercel Dashboard | No | `https://kontexa.onrender.com` | Yes |
| `NEXT_PUBLIC_APP_URL` | Frontend | Vercel Dashboard | No | `https://kontexa-ai.vercel.app` | Yes |
| `NEXT_PUBLIC_APP_ENV` | Frontend | Vercel Dashboard | No | `production` | Yes |
