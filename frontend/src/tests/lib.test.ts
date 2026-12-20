import assert from "node:assert/strict";
import { test } from "node:test";

import { parseDiff } from "../lib/diff.ts";
import { fileHref, parseLines, safeNext, timeAgo } from "../lib/format.ts";
import { highlightLines } from "../lib/highlight.ts";
import { buildTree } from "../lib/tree.ts";

test("parses a diff with a changed, a new and a deleted file", () => {
    const files = parseDiff(
        [
            "diff --git a/a.py b/a.py",
            "--- a/a.py",
            "+++ b/a.py",
            "@@ -1,2 +1,2 @@ def f():",
            " keep",
            "--- not a header",
            "+new",
            "diff --git a/new.py b/new.py",
            "new file mode 100644",
            "--- /dev/null",
            "+++ b/new.py",
            "@@ -0,0 +1 @@",
            "+x = 1",
            "\\ No newline at end of file",
            "diff --git a/old.py b/old.py",
            "--- a/old.py",
            "+++ /dev/null",
            "@@ -1 +0,0 @@",
            "-y = 2",
            "",
        ].join("\n"),
    );
    assert.deepEqual(
        files.map((f) => [f.path, f.status, f.additions, f.deletions]),
        [
            ["a.py", "modified", 1, 1],
            ["new.py", "added", 1, 0],
            ["old.py", "deleted", 0, 1],
        ],
    );
    assert.deepEqual(files[0].lines[2], { type: "del", text: "-- not a header", oldLine: 2 });
    assert.deepEqual(files[0].lines[3], { type: "add", text: "new", newLine: 2 });
});

test("parses a diff without git headers", () => {
    const diff = "--- a/x.ts\n+++ b/x.ts\n@@ -1 +1 @@\n-a\n+b\n--- a/y.ts\n+++ b/y.ts\n@@ -1 +1 @@\n-a\n+b\n";
    assert.deepEqual(
        parseDiff(diff).map((f) => f.path),
        ["x.ts", "y.ts"],
    );
});

test("builds a tree with folders first and joined single folders", () => {
    const tree = buildTree([{ path: "z.md" }, { path: "src/app/b.ts" }, { path: "src/app/a.ts" }]);
    assert.deepEqual(
        tree.map((n) => [n.name, n.path, n.children?.map((c) => c.name)]),
        [
            ["src/app", "src/app", ["a.ts", "b.ts"]],
            ["z.md", "z.md", undefined],
        ],
    );
});

test("escapes source code and keeps every highlighted line balanced", () => {
    const lines = highlightLines('"""<script>\nsecond"""\nx = 1', "python");
    assert.equal(lines.length, 3);
    for (const line of lines) {
        assert.ok(!line.includes("<script>"));
        assert.equal(line.match(/<span/g)?.length ?? 0, line.match(/<\/span>/g)?.length ?? 0);
    }
    assert.deepEqual(highlightLines("<b>&", "unknown"), ["&lt;b&gt;&amp;"]);
});

test("links to lines and reads them back", () => {
    assert.equal(fileHref("r", "a b.py", 3, 9), "/repositories/r?path=a+b.py&lines=3-9");
    assert.deepEqual(parseLines("3-9"), [3, 9]);
    assert.deepEqual(parseLines("7"), [7, 7]);
    assert.deepEqual(parseLines("9-3"), [9, 9]);
    assert.equal(parseLines("x"), undefined);
});

test("describes time relative to now", () => {
    const now = Date.parse("2026-01-10T12:00:00Z");
    assert.equal(timeAgo("2026-01-10T11:59:30Z", now), "just now");
    assert.equal(timeAgo("2026-01-10T09:00:00Z", now), "3 hours ago");
    assert.equal(timeAgo("2026-01-09T10:00:00Z", now), "yesterday");
});

test("only follows paths on this site after sign-in", () => {
    assert.equal(safeNext("/tasks?x=1"), "/tasks?x=1");
    for (const value of ["//evil.example", "/\\evil.example", "https://evil.example", "", null]) {
        assert.equal(safeNext(value), "/dashboard");
    }
});
