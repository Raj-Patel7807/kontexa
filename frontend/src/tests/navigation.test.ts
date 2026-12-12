import assert from "node:assert/strict";
import { test } from "node:test";

import { safeNextPath } from "../app/lib/navigation.ts";

test("keeps same-site paths", () => {
    assert.equal(safeNextPath("/knowledge?doc=1"), "/knowledge?doc=1");
});

test("rejects external, protocol-relative and auth paths", () => {
    for (const bad of [null, "", "https://evil.test", "//evil.test", "/\\evil.test", "/login", "/auth/google/callback"]) {
        assert.equal(safeNextPath(bad), "/chat");
    }
});
