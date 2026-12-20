/**
 * Turn any thrown value into words a user can act on. API errors keep the server's message where
 * it is already written for people; network failures and outages get a plain explanation.
 */

import { ApiError } from "./api";

export interface FriendlyError {
    title: string;
    message: string;
    /** Extra guidance, shown smaller under the message. */
    hint?: string;
    /** Server correlation id, worth quoting when reporting a problem. */
    requestId?: string;
}

/** A fetch that never got a response: server asleep or down, CORS refused, or offline. */
function isNetworkFailure(err: unknown): boolean {
    return err instanceof TypeError && /fetch|network|load failed/i.test(err.message);
}

export function describeError(err: unknown, fallback = "Something went wrong."): FriendlyError {
    if (isNetworkFailure(err)) {
        return {
            title: "Can't reach Kontexa",
            message: "The server didn't respond. It may be waking up, or your connection dropped.",
            hint: "Wait a few seconds and try again.",
        };
    }
    if (!(err instanceof ApiError)) {
        return { title: "Something went wrong", message: err instanceof Error ? err.message : fallback };
    }
    const requestId = err.requestId;
    if (err.status === 503 || err.code === "SERVICE_UNAVAILABLE") {
        return {
            title: "Kontexa is temporarily unavailable",
            message: err.message,
            hint: "This is on our side, not yours. Please try again in a minute.",
            requestId,
        };
    }
    if (err.status === 429) {
        return {
            title: "Too many attempts",
            message: "Please wait a minute before trying again.",
            requestId,
        };
    }
    if (err.status >= 500) {
        return {
            title: "Something went wrong on our side",
            message: "The server hit an unexpected error. Please try again.",
            hint: requestId ? "If it keeps happening, share the reference below." : undefined,
            requestId,
        };
    }
    return { title: fallback, message: err.message, requestId };
}

/** Errors that come back to an OAuth callback page from the provider itself (?error=...). */
export function describeProviderError(provider: string, code: string): FriendlyError {
    if (code === "access_denied") {
        return {
            title: "Sign-in cancelled",
            message: `You cancelled the request on ${provider}. Nothing was changed.`,
        };
    }
    return {
        title: `${provider} couldn't complete the request`,
        message: `${provider} returned "${code}".`,
        hint: "Try again. If it keeps failing, the app's OAuth settings may need checking.",
    };
}
