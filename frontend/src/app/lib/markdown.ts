/**
 * Minimal Markdown parser for assistant messages.
 *
 * Produces a plain data tree that the UI renders as React elements, so model output is never
 * inserted as HTML. Supports headings, paragraphs, fenced code, lists, block quotes, tables,
 * rules, and inline code, bold, italic, strikethrough and links. Unclosed code fences are treated
 * as code so a message still renders well while it is streaming.
 */

export type Inline =
    | { type: "text"; text: string }
    | { type: "code"; text: string }
    | { type: "strong" | "em" | "del"; children: Inline[] }
    | { type: "link"; href: string; children: Inline[] };

export type Block =
    | { type: "heading"; level: number; children: Inline[] }
    | { type: "paragraph"; children: Inline[] }
    | { type: "code"; lang: string; text: string }
    | { type: "list"; ordered: boolean; start: number; items: Inline[][] }
    | { type: "quote"; children: Block[] }
    | { type: "table"; align: ("left" | "center" | "right" | null)[]; head: Inline[][]; rows: Inline[][][] }
    | { type: "rule" };

const SAFE_URL = /^(https?:\/\/|mailto:)/i;
const FENCE = /^ {0,3}(`{3,}|~{3,})\s*([\w+#.-]*)/;
const LIST_ITEM = /^ {0,6}([-*+]|(\d{1,9})[.)])\s+(.*)$/;
const TABLE_SEP = /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$/;

export function isSafeUrl(href: string): boolean {
    return SAFE_URL.test(href.trim());
}

const INLINE_RULES: { re: RegExp; build: (m: RegExpExecArray) => Inline }[] = [
    { re: /`([^`]+)`/, build: (m) => ({ type: "code", text: m[1] }) },
    {
        re: /\[([^\]]+)\]\(([^)\s]+)\)/,
        build: (m) =>
            isSafeUrl(m[2])
                ? { type: "link", href: m[2], children: parseInline(m[1]) }
                : { type: "text", text: m[1] },
    },
    { re: /\*\*([^*]+?)\*\*|__([^_]+?)__/, build: (m) => ({ type: "strong", children: parseInline(m[1] ?? m[2]) }) },
    { re: /~~([^~]+?)~~/, build: (m) => ({ type: "del", children: parseInline(m[1]) }) },
    {
        re: /(?<![\w*])\*(?!\s)([^*]+?)\*(?!\w)|(?<!\w)_(?!\s)([^_]+?)_(?!\w)/,
        build: (m) => ({ type: "em", children: parseInline(m[1] ?? m[2]) }),
    },
    {
        re: /https?:\/\/[^\s<>()]+[^\s<>().,;:!?'"]/,
        build: (m) => ({ type: "link", href: m[0], children: [{ type: "text", text: m[0] }] }),
    },
];

export function parseInline(source: string): Inline[] {
    const out: Inline[] = [];
    let rest = source;
    while (rest) {
        let best: { index: number; match: RegExpExecArray; rule: (typeof INLINE_RULES)[number] } | null = null;
        for (const rule of INLINE_RULES) {
            const match = rule.re.exec(rest);
            if (match && (best === null || match.index < best.index)) {
                best = { index: match.index, match, rule };
            }
        }
        if (!best) {
            out.push({ type: "text", text: rest });
            break;
        }
        if (best.index > 0) out.push({ type: "text", text: rest.slice(0, best.index) });
        out.push(best.rule.build(best.match));
        rest = rest.slice(best.index + best.match[0].length);
    }
    return out;
}

function splitRow(line: string): string[] {
    let row = line.trim();
    if (row.startsWith("|")) row = row.slice(1);
    if (row.endsWith("|") && !row.endsWith("\\|")) row = row.slice(0, -1);
    return row.split(/(?<!\\)\|/).map((cell) => cell.trim().replace(/\\\|/g, "|"));
}

function isBlockStart(line: string, next: string | undefined): boolean {
    return (
        FENCE.test(line) ||
        /^ {0,3}#{1,6}\s/.test(line) ||
        /^ {0,3}>/.test(line) ||
        LIST_ITEM.test(line) ||
        /^ {0,3}([-*_])(\s*\1){2,}\s*$/.test(line) ||
        (line.includes("|") && next !== undefined && TABLE_SEP.test(next))
    );
}

export function parseMarkdown(source: string): Block[] {
    const lines = source.replace(/\r\n?/g, "\n").split("\n");
    const blocks: Block[] = [];
    let i = 0;

    while (i < lines.length) {
        const line = lines[i];
        if (!line.trim()) {
            i += 1;
            continue;
        }

        const fence = FENCE.exec(line);
        if (fence) {
            const marker = fence[1];
            const body: string[] = [];
            i += 1;
            while (i < lines.length && !lines[i].trim().startsWith(marker)) {
                body.push(lines[i]);
                i += 1;
            }
            i += 1; // closing fence (or end of input while streaming)
            blocks.push({ type: "code", lang: fence[2] || "", text: body.join("\n") });
            continue;
        }

        const heading = /^ {0,3}(#{1,6})\s+(.*?)\s*#*\s*$/.exec(line);
        if (heading) {
            blocks.push({ type: "heading", level: heading[1].length, children: parseInline(heading[2]) });
            i += 1;
            continue;
        }

        if (/^ {0,3}([-*_])(\s*\1){2,}\s*$/.test(line)) {
            blocks.push({ type: "rule" });
            i += 1;
            continue;
        }

        if (/^ {0,3}>/.test(line)) {
            const quoted: string[] = [];
            while (i < lines.length && /^ {0,3}>/.test(lines[i])) {
                quoted.push(lines[i].replace(/^ {0,3}> ?/, ""));
                i += 1;
            }
            blocks.push({ type: "quote", children: parseMarkdown(quoted.join("\n")) });
            continue;
        }

        if (line.includes("|") && i + 1 < lines.length && TABLE_SEP.test(lines[i + 1])) {
            const head = splitRow(line);
            const align = splitRow(lines[i + 1]).map((cell) => {
                const left = cell.startsWith(":");
                const right = cell.endsWith(":");
                return left && right ? "center" : right ? "right" : left ? "left" : null;
            });
            i += 2;
            const rows: Inline[][][] = [];
            while (i < lines.length && lines[i].includes("|") && lines[i].trim()) {
                const cells = splitRow(lines[i]);
                rows.push(head.map((_, c) => parseInline(cells[c] ?? "")));
                i += 1;
            }
            blocks.push({ type: "table", align, head: head.map((h) => parseInline(h)), rows });
            continue;
        }

        const item = LIST_ITEM.exec(line);
        if (item) {
            const ordered = item[2] !== undefined;
            const start = ordered ? Number(item[2]) : 1;
            const items: string[] = [];
            while (i < lines.length) {
                const current = LIST_ITEM.exec(lines[i]);
                if (current && (current[2] !== undefined) === ordered) {
                    items.push(current[3]);
                    i += 1;
                } else if (lines[i].trim() && /^\s+/.test(lines[i]) && items.length > 0) {
                    items[items.length - 1] += ` ${lines[i].trim()}`;
                    i += 1;
                } else {
                    break;
                }
            }
            blocks.push({ type: "list", ordered, start, items: items.map((t) => parseInline(t)) });
            continue;
        }

        const para: string[] = [line.trim()];
        i += 1;
        while (i < lines.length && lines[i].trim() && !isBlockStart(lines[i], lines[i + 1])) {
            para.push(lines[i].trim());
            i += 1;
        }
        blocks.push({ type: "paragraph", children: parseInline(para.join("\n")) });
    }
    return blocks;
}
