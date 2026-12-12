/** Where to go after sign-in. Only same-site paths are allowed, so `next` cannot redirect away. */
export const DEFAULT_APP_PATH = "/chat";

export function safeNextPath(next: string | null | undefined): string {
    if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) {
        return DEFAULT_APP_PATH;
    }
    if (next.startsWith("/login") || next.startsWith("/register") || next.startsWith("/auth/")) {
        return DEFAULT_APP_PATH;
    }
    return next;
}

/** sessionStorage key keeping `next` across an OAuth round trip. */
export const NEXT_PATH_KEY = "kontexa_next_path";
