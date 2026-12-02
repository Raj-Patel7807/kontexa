# Security Implementation — Kontexa

## 1. Authentication & Sessions
- **Password Hashing**: PBKDF2-HMAC-SHA256 (`backend/src/kontexa/core/security.py`).
- **Session Cookies**: `HttpOnly=True`, `Secure=True` in production, `SameSite=None` in production for cross-origin Vercel -> Render requests (`backend/src/kontexa/core/config.py`).
- **CSRF**: Double-submit HMAC-SHA256 `X-CSRF-Token` enforced via `require_csrf` (`backend/src/kontexa/api/deps.py`).
- **OAuth 2.0**: Google OIDC (authorization code + S256 PKCE + `state` + `nonce` + `iss`/`aud`/`email_verified` checks) and GitHub OAuth login (`read:user user:email`) in `backend/src/kontexa/services/oauth_login.py`, separate from workspace connector OAuth.

## 2. Authorization & Tenant Isolation
- Backend RBAC (`WorkspaceRole`: `VIEWER`, `MEMBER`, `ADMIN`, `OWNER`) enforced on every workspace/project/repository/task/privacy route.
- All tenant-owned rows filter explicitly by `workspace_id`.

## 3. API, Transport & Secret Protection
- `SecurityHeadersMiddleware` (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `HSTS`).
- `RateLimitMiddleware` backed by Redis `INCR` + `EXPIRE` (with in-memory fallback).
- `SecretRedactionFilter` in `core/logging.py` scrubbing Bearer tokens, GitHub/Linear/OpenAI/AWS keys, and password fields.
- `validate_external_url` SSRF guard in `core/security.py`.
- AES-256-GCM encryption at rest for connector OAuth tokens (`kontexa.connectors.crypto`).

## 4. AI, Sandbox & GitHub Write Gating
- Retrieved content wrapped in `<context></context>` untrusted-data delimiters.
- `IsolatedWorkspaceSandbox` (`kontexa.sandbox.runner`) blocks path traversal, `.env`/`id_rsa`, and dangerous shell commands.
- Execution and Draft PR creation require explicit human approval bound to immutable SHA-256 `plan_hash`; auto-merge is prohibited.
