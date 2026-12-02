# Implementation Roadmap — Kontexa Transformation Plan

## Phase 1: Security & OAuth Hardening
1. Verify Google OIDC `id_token` signatures against Google's JWKS (`SEC-01`).
2. Move OAuth transaction state (`state`, `nonce`, `code_verifier`) from `sessionStorage` to Redis with 300s TTL (`SEC-02`).

## Phase 2: Connector Callbacks & Worker Execution
1. Wire `/connectors/github/callback` and `/connectors/linear/callback` to forward `code` + `state` to the backend (`PROD-01`) — `[IN PROGRESS: client helper complete]`.
2. Connect `WorkerService.run()` to claim pending `SyncJob` rows and execute `recover_stuck_jobs` (`PROD-02`).
3. Back `RateLimitMiddleware` with Redis `INCR` + `EXPIRE` (`ARCH-01`) — `[COMPLETED]`.

## Phase 3: UX Simplification
1. Consolidate sidebar navigation in `AppShell` to 6–7 primary items (`UX-01`) — `[COMPLETED]`.
2. Standardize all authenticated pages on `PageHeader`, `CodeBlock`, and `Toast` (`UX-02`, `UX-03`).
