/**
 * Authentication API client. The session lives in an HttpOnly cookie.
 */

import { api, clearCsrfToken } from "./api";

export interface UserProfile {
    id: string;
    email: string;
    name: string;
    avatar_url?: string | null;
    is_active: boolean;
    created_at: string;
}

export interface WorkspaceSummary {
    workspace_id: string;
    name: string;
    slug: string;
    role: string;
}

export interface CurrentUser extends UserProfile {
    workspaces: WorkspaceSummary[];
}

export interface AuthSession {
    user: UserProfile;
    active_workspace_id?: string | null;
    csrf_token: string;
}

export function registerApi(payload: {
    email: string;
    password: string;
    name: string;
}): Promise<UserProfile> {
    return api("/auth/register", {
        method: "POST",
        body: payload,
        csrf: false,
        errorMessage: "Registration failed.",
    });
}

export function loginApi(payload: { email: string; password: string }): Promise<AuthSession> {
    clearCsrfToken();
    return api("/auth/login", {
        method: "POST",
        body: payload,
        csrf: false,
        errorMessage: "Invalid email or password.",
    });
}

export function getCurrentUserApi(): Promise<CurrentUser> {
    return api("/auth/me", { errorMessage: "Not signed in." });
}

export function getCsrfTokenApi(): Promise<{ csrf_token: string }> {
    return api("/auth/csrf", { errorMessage: "Could not get a CSRF token." });
}

export async function logoutApi(csrfToken?: string): Promise<void> {
    try {
        await api("/auth/logout", {
            method: "POST",
            csrf: csrfToken,
            errorMessage: "Sign out failed.",
        });
    } finally {
        clearCsrfToken();
    }
}

export function initGoogleOAuthLoginApi(): Promise<{ authorization_url: string }> {
    return api("/auth/google/init", { errorMessage: "Google sign-in is unavailable." });
}

export function initGitHubOAuthLoginApi(): Promise<{ authorization_url: string }> {
    return api("/auth/github/init", { errorMessage: "GitHub sign-in is unavailable." });
}

function completeOAuth(
    provider: "google" | "github",
    params: { code: string; state: string },
): Promise<AuthSession> {
    clearCsrfToken();
    return api(`/auth/${provider}/callback`, {
        method: "POST",
        query: params,
        csrf: false,
        errorMessage: `${provider === "google" ? "Google" : "GitHub"} sign-in failed.`,
    });
}

export function completeGoogleOAuthLoginApi(params: {
    code: string;
    state: string;
}): Promise<AuthSession> {
    return completeOAuth("google", params);
}

export function completeGitHubOAuthLoginApi(params: {
    code: string;
    state: string;
}): Promise<AuthSession> {
    return completeOAuth("github", params);
}
