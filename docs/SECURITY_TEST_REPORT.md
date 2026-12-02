# Security Test Report — Kontexa

## Executed Security Suites
Command:
```bash
cd backend && uv run pytest tests/unit/test_security.py tests/unit/test_security_hardening.py tests/unit/test_oauth_login.py tests/unit/test_agent_tasks.py tests/unit/test_github_pull_requests.py
```

## Coverage Summary
- `test_security.py`: Password hashing, session token hashing, CSRF token generation/verification.
- `test_security_hardening.py`: Log secret redaction (`SecretRedactionFilter`), SSRF URL blocking (`127.0.0.1`, `169.254.169.254`, `10.0.0.5`, `file://`), security headers, rate-limit `429`, privacy export/purge RBAC.
- `test_oauth_login.py`: Google OIDC PKCE/nonce/state validation, GitHub OAuth state validation and account linking.
- `test_agent_tasks.py`: Sandbox path traversal rejection, blocked `.env`/`id_rsa` patterns, dangerous shell command blocking.
- `test_github_pull_requests.py`: Plan-hash mismatch rejection, unverified task rejection, audit log recording.
