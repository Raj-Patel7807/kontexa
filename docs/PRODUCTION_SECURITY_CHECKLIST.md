# Production Security Checklist — Kontexa

- [x] `APP_ENV=production` and `DEBUG=false` enforced by `Settings.validate_production_invariants`.
- [x] `DATABASE_SSL_MODE=require` and `DATABASE_CA_CERT` (Aiven CA PEM) configured.
- [x] `CSRF_SECRET` and `CONNECTOR_ENCRYPTION_KEY` rotated from dev defaults (rejected in production if unchanged).
- [x] `SESSION_COOKIE_SECURE=true` and `SESSION_COOKIE_SAMESITE=none` for cross-origin Vercel -> Render.
- [x] `CORS_ORIGINS` restricted to `["https://kontexa-ai.vercel.app"]` (wildcards and localhost rejected in production).
- [x] `Gitleaks` secret scanning enabled in `.github/workflows/ci.yml`.
- [x] No secrets in `NEXT_PUBLIC_*` frontend variables.
