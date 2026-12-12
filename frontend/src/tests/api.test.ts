import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { API_BASE, ApiError, api, clearCsrfToken, errorMessage, toApiError } from "../app/lib/api.ts";

const realFetch = globalThis.fetch;
afterEach(() => {
    globalThis.fetch = realFetch;
    clearCsrfToken();
});

function json(status: number, body: unknown): Response {
    return new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
    });
}

test("toApiError keeps server detail, code and request id", async () => {
    const err = await toApiError(
        json(409, { detail: "Slug taken", code: "CONFLICT", request_id: "r1" }),
        "fallback",
    );
    assert.equal(err.message, "Slug taken");
    assert.equal(err.status, 409);
    assert.equal(err.code, "CONFLICT");
    assert.equal(err.requestId, "r1");
});

test("toApiError names the first invalid field", async () => {
    const err = await toApiError(
        json(422, {
            detail: "Request validation failed",
            code: "VALIDATION_ERROR",
            errors: [{ loc: ["body", "email"], msg: "value is not a valid email" }],
        }),
        "fallback",
    );
    assert.equal(err.message, "Request validation failed: email value is not a valid email");
});

test("toApiError falls back when the body is not JSON", async () => {
    const err = await toApiError(new Response("<html>", { status: 502 }), "Upload failed.");
    assert.equal(err.message, "Upload failed. (server error 502)");
});

test("mutating requests send the CSRF token and retry once after a CSRF rejection", async () => {
    const calls: { url: string; csrf: string | null }[] = [];
    let tokens = 0;
    let posts = 0;
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const headers = new Headers(init?.headers);
        calls.push({ url, csrf: headers.get("X-CSRF-Token") });
        if (url.endsWith("/auth/csrf")) return json(200, { csrf_token: `t${++tokens}` });
        posts += 1;
        return posts === 1
            ? json(403, { detail: "Invalid CSRF token.", code: "PERMISSION_DENIED" })
            : json(201, { id: "w1" });
    }) as typeof fetch;

    const result = await api<{ id: string }>("/workspaces", { method: "POST", body: { name: "A" } });

    assert.deepEqual(result, { id: "w1" });
    assert.deepEqual(
        calls.map((c) => [c.url.replace(API_BASE, ""), c.csrf]),
        [
            ["/api/v1/auth/csrf", null],
            ["/api/v1/workspaces", "t1"],
            ["/api/v1/auth/csrf", null],
            ["/api/v1/workspaces", "t2"],
        ],
    );
});

test("GET requests skip CSRF, drop empty query values and parse 204 as undefined", async () => {
    const urls: string[] = [];
    globalThis.fetch = (async (input: RequestInfo | URL) => {
        urls.push(String(input));
        return new Response(null, { status: 204 });
    }) as typeof fetch;

    assert.equal(await api("/things", { query: { a: "1", b: undefined, c: "" } }), undefined);
    assert.deepEqual(urls, [`${API_BASE}/api/v1/things?a=1`]);
});

test("errorMessage explains network failures", () => {
    assert.equal(errorMessage(new TypeError("Failed to fetch")), "Cannot reach the Kontexa API. Check your connection.");
    assert.equal(errorMessage(new ApiError("Nope", 403)), "Nope");
    assert.equal(errorMessage("x", "Fallback"), "Fallback");
});
