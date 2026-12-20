/** Syntax highlighting, returned line by line so lines can be numbered and marked. */

import hljs from "highlight.js/lib/core";
import bash from "highlight.js/lib/languages/bash";
import c from "highlight.js/lib/languages/c";
import cpp from "highlight.js/lib/languages/cpp";
import csharp from "highlight.js/lib/languages/csharp";
import css from "highlight.js/lib/languages/css";
import dockerfile from "highlight.js/lib/languages/dockerfile";
import go from "highlight.js/lib/languages/go";
import ini from "highlight.js/lib/languages/ini";
import java from "highlight.js/lib/languages/java";
import javascript from "highlight.js/lib/languages/javascript";
import json from "highlight.js/lib/languages/json";
import kotlin from "highlight.js/lib/languages/kotlin";
import markdown from "highlight.js/lib/languages/markdown";
import php from "highlight.js/lib/languages/php";
import python from "highlight.js/lib/languages/python";
import ruby from "highlight.js/lib/languages/ruby";
import rust from "highlight.js/lib/languages/rust";
import scss from "highlight.js/lib/languages/scss";
import sql from "highlight.js/lib/languages/sql";
import swift from "highlight.js/lib/languages/swift";
import typescript from "highlight.js/lib/languages/typescript";
import xml from "highlight.js/lib/languages/xml";
import yaml from "highlight.js/lib/languages/yaml";

const languages = {
    bash, c, cpp, csharp, css, dockerfile, go, ini, java, javascript, json, kotlin, markdown, php,
    python, ruby, rust, scss, sql, swift, typescript, xml, yaml,
};
for (const [name, language] of Object.entries(languages)) hljs.registerLanguage(name, language);
hljs.registerAliases(["toml"], { languageName: "ini" });
hljs.registerAliases(["tsx", "ts"], { languageName: "typescript" });
hljs.registerAliases(["html", "vue", "svelte"], { languageName: "xml" });
hljs.registerAliases(["shell", "sh"], { languageName: "bash" });

const MAX_CHARS = 200_000;

export function escapeHtml(text: string): string {
    return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

/** Escaped HTML for every line. Spans that cross a line break are closed and reopened. */
export function highlightLines(code: string, language: string): string[] {
    const known = hljs.getLanguage(language);
    if (!known || code.length > MAX_CHARS) return code.split("\n").map(escapeHtml);
    const html = hljs.highlight(code, { language, ignoreIllegals: true }).value;
    const open: string[] = [];
    return html.split("\n").map((line) => {
        const prefix = open.join("");
        for (const tag of line.match(/<span[^>]*>|<\/span>/g) ?? []) {
            if (tag === "</span>") open.pop();
            else open.push(tag);
        }
        return prefix + line + "</span>".repeat(open.length);
    });
}

/** Language name for a path, for code that does not come with one. */
export function languageOf(path: string): string {
    const extension = path.slice(path.lastIndexOf(".") + 1).toLowerCase();
    const names: Record<string, string> = {
        py: "python", js: "javascript", jsx: "javascript", mjs: "javascript", ts: "typescript",
        tsx: "typescript", rs: "rust", rb: "ruby", cs: "csharp", yml: "yaml", md: "markdown",
        h: "c", hpp: "cpp", cc: "cpp", kt: "kotlin", sh: "bash",
    };
    return names[extension] ?? extension;
}
