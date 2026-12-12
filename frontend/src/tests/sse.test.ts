import assert from "node:assert/strict";
import { test } from "node:test";

import { SseParser } from "../app/lib/sse.ts";

test("parses events split across chunks", () => {
    const parser = new SseParser();
    assert.deepEqual(parser.push('event: token\ndata: {"del'), []);
    assert.deepEqual(parser.push('ta":"Hi"}\n\nevent: done\n'), [
        { event: "token", data: '{"delta":"Hi"}' },
    ]);
    assert.deepEqual(parser.push("data: [DONE]\n\n"), [{ event: "done", data: "[DONE]" }]);
});

test("handles CRLF, comments, multi-line data and default event name", () => {
    const parser = new SseParser();
    const events = parser.push(": keep-alive\r\ndata: a\r\ndata: b\r\n\r\n");
    assert.deepEqual(events, [{ event: "message", data: "a\nb" }]);
});

test("ignores blank separators without data", () => {
    assert.deepEqual(new SseParser().push("\n\nevent: x\n\n"), []);
});
