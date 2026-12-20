/** Sign-in, registration and sign-out. */

import { api, clearCsrfToken } from "./api";
import { safeNext } from "./format";

const NEXT_KEY = "kontexa:next";

export async function login(email: string, password: string): Promise<void> {
    await api("/auth/login", { method: "POST", csrf: false, body: { email, password } });
    clearCsrfToken();
}

export async function register(name: string, email: string, password: string): Promise<void> {
    await api("/auth/register", { method: "POST", csrf: false, body: { name, email, password } });
    await login(email, password);
}

export async function logout(): Promise<void> {
    await api("/auth/logout", { method: "POST" });
    clearCsrfToken();
}

/** Leave for GitHub's sign-in page. */
export async function startGitHubSignIn(next: string): Promise<void> {
    const { authorization_url } = await api<{ authorization_url: string }>("/auth/github/init");
    sessionStorage.setItem(NEXT_KEY, next);
    window.location.assign(authorization_url);
}

export async function finishGitHubSignIn(code: string, state: string): Promise<void> {
    await api("/auth/github/callback", { method: "POST", csrf: false, query: { code, state } });
    clearCsrfToken();
}

export function takeNext(): string {
    const next = safeNext(sessionStorage.getItem(NEXT_KEY));
    sessionStorage.removeItem(NEXT_KEY);
    return next;
}
