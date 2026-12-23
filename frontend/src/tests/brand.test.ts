import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { markSvg } from "../lib/brand.ts";
import { DEFAULT_THEME, THEME_KEY, resolveTheme, themeScript } from "../lib/theme.ts";

const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8").trim();

test("the favicon and the README logo are drawn from the shared mark", () => {
    assert.equal(read("../app/icon.svg"), markSvg());
    assert.equal(read("../../../docs/images/logo.svg"), markSvg());
    assert.doesNotMatch(markSvg({ tile: false }), /<rect width/);
});

test("new visitors get the dark theme and a saved choice wins", () => {
    assert.equal(DEFAULT_THEME, "dark");
    assert.equal(resolveTheme(null), "dark");
    assert.equal(resolveTheme("system"), "dark");
    assert.equal(resolveTheme("light"), "light");
});

function runThemeScript(stored: Record<string, string>, failing = false): string | undefined {
    const root = { dataset: {} as Record<string, string> };
    const storage = {
        getItem: (key: string) => {
            if (failing) throw new Error("storage is blocked");
            return stored[key] ?? null;
        },
    };
    new Function("localStorage", "document", themeScript)(storage, { documentElement: root });
    return root.dataset.theme;
}

test("the pre-paint script applies the saved theme or the default", () => {
    assert.equal(runThemeScript({}), "dark");
    assert.equal(runThemeScript({ [THEME_KEY]: "light" }), "light");
    assert.equal(runThemeScript({ [THEME_KEY]: "dark" }), "dark");
    // Blocked storage leaves the server-rendered default on <html> in place.
    assert.equal(runThemeScript({}, true), undefined);
});
