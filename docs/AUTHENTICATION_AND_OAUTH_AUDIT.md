# Authentication & OAuth Callback Audit

---

## 1. Root Cause of Google OAuth Callback Failure
1. **Missing Frontend Callback Routes**: Next.js App Router had no `/auth/google/callback`, `/auth/github/callback`, `/connectors/github/callback`, or `/connectors/linear/callback` pages, causing a 404 after provider redirect.
2. **Missing Client Transaction State**: `login/page.tsx` and `register/page.tsx` redirected to Google/GitHub without persisting `state`, `nonce`, and `code_verifier` in `sessionStorage` for the callback exchange.
3. **Missing Callback API Client**: `frontend/src/app/lib/auth.ts` lacked `completeGoogleOAuthLoginApi` and `completeGitHubOAuthLoginApi`.

---

## 2. Callback Route Inventory

| Flow | Frontend Callback | Backend Endpoint | Purpose |
| :--- | :--- | :--- | :--- |
| **Google OIDC Login** | `/auth/google/callback` | `POST /api/v1/auth/google/callback` | User sign-in / registration |
| **GitHub OAuth Login** | `/auth/github/callback` | `POST /api/v1/auth/github/callback` | User sign-in / account linking |
| **GitHub Connector** | `/connectors/github/callback` | `POST /api/v1/workspaces/{id}/connectors/github/oauth/callback` | Workspace repo integration |
| **Linear Connector** | `/connectors/linear/callback` | `POST /api/v1/workspaces/{id}/connectors/linear/oauth/callback` | Workspace issue integration |

---

## 3. Production Redirect URIs Required

For production (`https://kontexa-ai.vercel.app`):
- **Google Cloud Console**: `https://kontexa-ai.vercel.app/auth/google/callback`
- **GitHub OAuth App (Login)**: `https://kontexa-ai.vercel.app/auth/github/callback`
- **GitHub OAuth App (Connector)**: `https://kontexa-ai.vercel.app/connectors/github/callback`
- **Linear OAuth App**: `https://kontexa-ai.vercel.app/connectors/linear/callback`

---

## 4. Required Environment Variables (Render Backend)
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI=https://kontexa-ai.vercel.app/auth/google/callback`
- `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GITHUB_LOGIN_REDIRECT_URI=https://kontexa-ai.vercel.app/auth/github/callback`, `GITHUB_REDIRECT_URI=https://kontexa-ai.vercel.app/connectors/github/callback`
- `LINEAR_CLIENT_ID`, `LINEAR_CLIENT_SECRET`, `LINEAR_REDIRECT_URI=https://kontexa-ai.vercel.app/connectors/linear/callback`
- `CORS_ORIGINS=["https://kontexa-ai.vercel.app"]`
- `SESSION_COOKIE_SECURE=true`, `SESSION_COOKIE_SAMESITE=none` (cross-site Vercel -> Render) or `lax` (same-domain proxy)

---

## 5. Manual Production Verification Checklist
1. Open `https://kontexa-ai.vercel.app/login` and click **Google**.
2. Complete Google consent; verify `/auth/google/callback` exchanges `code` and redirects to `/dashboard`.
3. Click **GitHub** on `/login`; verify `/auth/github/callback` completes and redirects to `/dashboard`.
4. Cancel consent on Google/GitHub; verify clean error state and **Back to Sign In** button.
