# Security Audit — Kontexa

## 1. Implemented Controls
- PBKDF2 password hashing, `HttpOnly` session cookies (`SameSite=None; Secure` in production), double-submit HMAC-SHA256 CSRF (`require_csrf`).
- AES-256-GCM OAuth token encryption (`kontexa.connectors.crypto`).
- `SecretRedactionFilter` in `core/logging.py`, `SecurityHeadersMiddleware`, `RateLimitMiddleware`, `validate_external_url` SSRF guard.
- SHA-256 `plan_hash` binding for agent execution and draft PR creation; auto-merge strictly disabled.

## 2. Remaining Security Findings

| ID | Severity | File / Module | Root Cause | Proposed Solution | Acceptance Criteria |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **SEC-01** | **High** | `backend/src/kontexa/services/oauth_login.py` | `_decode_jwt_payload_unverified` decodes Google `id_token` payload without verifying Google's RSA JWKS signature (relies on direct TLS token-endpoint exchange). | Verify Google `id_token` signature against Google's JWKS (`https://www.googleapis.com/oauth2/v3/certs`) using `PyJWT` / `cryptography`. | Tampered `id_token` payloads are rejected even if intercepted. |
| **SEC-02** | **Medium** | `frontend/src/app/login/page.tsx`, `auth/*/callback/page.tsx` | OAuth `state`, `nonce`, and `code_verifier` are stored in browser `sessionStorage` instead of server-side `HttpOnly` cookies or Redis. | Store OAuth transaction state in Redis with a 5-minute TTL keyed by `state`. | OAuth state cannot be read by client-side JS and expires automatically. |
| **SEC-03** | **Low** | `.github/workflows/backend.yml` | Dependency vulnerability scanning (`pip-audit` / `npm audit`) is not yet a required CI step. | Add `pip-audit` and `npm audit --audit-level=high` to CI workflows. | Known high/critical CVEs fail CI. |
