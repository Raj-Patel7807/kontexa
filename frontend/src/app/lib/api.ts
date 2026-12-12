/**
 * Single HTTP client for the Kontexa API.
 *
 * Every request goes to NEXT_PUBLIC_API_URL with the session cookie. Mutating requests get the
 * CSRF token automatically (fetched once per session, refreshed once if the server rejects it).
 * Failures are thrown as ApiError with the server's message, code and request id.
 */

export const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(
    /\/$/,
    "",
);

/** Fired on window when the API answers 401, so the app can send the user to login. */
export const UNAUTHORIZED_EVENT = "kontexa:unauthorized";

export class ApiError extends Error {
    readonly status: number;
    readonly code: string;
    readonly requestId?: string;

    constructor(message: string, status: number, code = "HTTP_ERROR", requestId?: string) {
        super(message);
        this.name = "ApiError";
        this.status = status;
        this.code = code;
        this.requestId = requestId;
    }
}

interface ErrorBody {
    detail?: unknown;
    code?: unknown;
    request_id?: unknown;
    errors?: { msg?: string; loc?: unknown[] }[];
}

/** Turn a failed response into an ApiError carrying the most useful message available. */
export async function toApiError(res: Response, fallback: string): Promise<ApiError> {
    let body: ErrorBody = {};
    try {
        body = (await res.json()) as ErrorBody;
    } catch {
        // Non-JSON body (proxy error page, empty response).
    }
    let message = typeof body.detail === "string" && body.detail ? body.detail : fallback;
    const first = body.errors?.[0];
    if (first?.msg) {
        const field = Array.isArray(first.loc) ? first.loc[first.loc.length - 1] : undefined;
        message = `${message}: ${field ? `${String(field)} ` : ""}${first.msg}`;
    }
    if (message === fallback && res.status >= 500) {
        message = `${fallback} (server error ${res.status})`;
    }
    return new ApiError(
        message,
        res.status,
        typeof body.code === "string" ? body.code : "HTTP_ERROR",
        typeof body.request_id === "string" ? body.request_id : undefined,
    );
}

/** A readable message for anything thrown by a request or a component. */
export function errorMessage(err: unknown, fallback = "Something went wrong."): string {
    if (err instanceof ApiError || err instanceof Error) {
        if (err.name === "AbortError") return "Request was cancelled.";
        if (err instanceof TypeError) return "Cannot reach the Kontexa API. Check your connection.";
        return err.message || fallback;
    }
    return fallback;
}

let csrfToken: string | null = null;

export async function getCsrfToken(refresh = false): Promise<string> {
    if (csrfToken && !refresh) return csrfToken;
    const res = await fetch(`${API_BASE}/api/v1/auth/csrf`, { credentials: "include" });
    if (!res.ok) throw await toApiError(res, "Could not get a CSRF token.");
    csrfToken = ((await res.json()) as { csrf_token: string }).csrf_token;
    return csrfToken;
}

export function clearCsrfToken(): void {
    csrfToken = null;
}

export interface RequestOptions {
    method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
    /** JSON body. */
    body?: unknown;
    /** Multipart body; takes precedence over `body`. */
    form?: FormData;
    query?: Record<string, string | number | boolean | undefined | null>;
    signal?: AbortSignal;
    accept?: string;
    /** Explicit CSRF token, or false for endpoints without a session (login, register). */
    csrf?: string | false;
    /** Message used when the server gives none. */
    errorMessage?: string;
}

function buildUrl(path: string, query?: RequestOptions["query"]): string {
    const url = new URL(`${API_BASE}/api/v1${path}`);
    for (const [key, value] of Object.entries(query ?? {})) {
        if (value !== undefined && value !== null && value !== "") {
            url.searchParams.set(key, String(value));
        }
    }
    return url.toString();
}

/** Send a request and return the raw response (used for streaming). Throws ApiError if not ok. */
export async function apiFetch(path: string, options: RequestOptions = {}): Promise<Response> {
    const method = options.method ?? "GET";
    const mutating = method !== "GET";
    const send = async (token: string | null) => {
        const headers: Record<string, string> = { Accept: options.accept ?? "application/json" };
        if (!options.form && options.body !== undefined) {
            headers["Content-Type"] = "application/json";
        }
        if (token) headers["X-CSRF-Token"] = token;
        return fetch(buildUrl(path, options.query), {
            method,
            credentials: "include",
            headers,
            body: options.form ?? (options.body !== undefined ? JSON.stringify(options.body) : undefined),
            signal: options.signal,
        });
    };

    const wantsCsrf = mutating && options.csrf !== false;
    let token = wantsCsrf ? options.csrf || (await getCsrfToken()) : null;
    let res = await send(token);

    if (wantsCsrf && res.status === 403) {
        const copy = res.clone();
        const body = (await copy.json().catch(() => ({}))) as ErrorBody;
        if (typeof body.detail === "string" && body.detail.includes("CSRF")) {
            token = await getCsrfToken(true);
            res = await send(token);
        }
    }

    if (!res.ok) {
        if (res.status === 401 && typeof window !== "undefined") {
            clearCsrfToken();
            window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
        }
        throw await toApiError(res, options.errorMessage ?? `Request failed (${res.status}).`);
    }
    return res;
}

/** Send a request and parse the JSON response (undefined for 204 No Content). */
export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
    const res = await apiFetch(path, options);
    if (res.status === 204) return undefined as T;
    const text = await res.text();
    return (text ? JSON.parse(text) : undefined) as T;
}

/** Encode a path segment taken from user data or a URL. */
export function seg(value: string): string {
    return encodeURIComponent(value);
}
