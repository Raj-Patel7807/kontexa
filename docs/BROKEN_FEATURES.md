# Known Issues & Incomplete Features — Kontexa

1. **Connector OAuth Callback Forwarding (`PROD-01`)**: `connectors/github/callback/page.tsx` and `connectors/linear/callback/page.tsx` validate `code`/`state` and redirect to `/connectors`; wiring `completeConnectorOAuthApi` with stored `workspace_id` + `csrf_token` is queued.
2. **Background Worker Queue Polling (`PROD-02`)**: `WorkerService.run()` runs a heartbeat loop and health checks; wiring `SyncJob` queue dequeuing is queued.
3. **Google OIDC JWKS Signature Verification (`SEC-01`)**: `oauth_login.py` validates `iss`, `aud`, `nonce`, and `email_verified` over direct TLS exchange; cryptographic JWKS RSA verification is queued.
4. **In-Memory AgentTask Storage (`ARCH-03`)**: `AgentTaskExecutionService` stores active task state in `_tasks` rather than a dedicated PostgreSQL table.
