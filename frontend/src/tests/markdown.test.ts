import assert from "node:assert/strict";
import { test } from "node:test";

import { isSafeUrl, parseInline, parseMarkdown } from "../app/lib/markdown.ts";

test("parses headings, paragraphs and inline formatting", () => {
    const blocks = parseMarkdown("# Title\n\nUse **bold**, *em*, `code` and ~~old~~.");
    assert.deepEqual(blocks[0], { type: "heading", level: 1, children: [{ type: "text", text: "Title" }] });
    assert.deepEqual(blocks[1], {
        type: "paragraph",
        children: [
            { type: "text", text: "Use " },
            { type: "strong", children: [{ type: "text", text: "bold" }] },
            { type: "text", text: ", " },
            { type: "em", children: [{ type: "text", text: "em" }] },
            { type: "text", text: ", " },
            { type: "code", text: "code" },
            { type: "text", text: " and " },
            { type: "del", children: [{ type: "text", text: "old" }] },
            { type: "text", text: "." },
        ],
    });
});

test("keeps fenced code verbatim, including HTML, and closes unterminated fences", () => {
    const blocks = parseMarkdown("```tsx\nconst a = <b>**x**</b>;\n```\nafter\n\n```py\nprint(1)");
    assert.deepEqual(blocks[0], { type: "code", lang: "tsx", text: "const a = <b>**x**</b>;" });
    assert.equal(blocks[1].type, "paragraph");
    assert.deepEqual(blocks[2], { type: "code", lang: "py", text: "print(1)" });
});

test("parses ordered and unordered lists with continuation lines", () => {
    const [ul, ol] = parseMarkdown("- one\n  more\n- two\n\n3. three\n4. four");
    assert.deepEqual(ul, {
        type: "list",
        ordered: false,
        start: 1,
        items: [[{ type: "text", text: "one more" }], [{ type: "text", text: "two" }]],
    });
    assert.equal(ol.type === "list" && ol.ordered && ol.start, 3);
});

test("parses tables with alignment and escaped pipes", () => {
    const [table] = parseMarkdown("| Name | Size |\n| :--- | ---: |\n| a\\|b | 2 |");
    assert.equal(table.type, "table");
    if (table.type !== "table") return;
    assert.deepEqual(table.align, ["left", "right"]);
    assert.deepEqual(table.rows[0][0], [{ type: "text", text: "a|b" }]);
});

test("only http(s) and mailto links become links", () => {
    assert.deepEqual(parseInline("[ok](https://example.com)"), [
        { type: "link", href: "https://example.com", children: [{ type: "text", text: "ok" }] },
    ]);
    assert.deepEqual(parseInline("[bad](javascript:alert(1))"), [
        { type: "text", text: "bad" },
        { type: "text", text: ")" },
    ]);
    assert.equal(isSafeUrl("data:text/html,x"), false);
    assert.equal(isSafeUrl("mailto:a@b.c"), true);
});

test("raw HTML stays text", () => {
    assert.deepEqual(parseMarkdown("<img src=x onerror=alert(1)>"), [
        { type: "paragraph", children: [{ type: "text", text: "<img src=x onerror=alert(1)>" }] },
    ]);
});

test("block quotes and rules", () => {
    const blocks = parseMarkdown("> quoted\n\n---");
    assert.equal(blocks[0].type, "quote");
    assert.deepEqual(blocks[1], { type: "rule" });
});
