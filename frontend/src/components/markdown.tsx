"use client";

import * as React from "react";
import { parseInline, parseMarkdown, type Block, type Inline } from "@/lib/markdown";
import { highlightLines } from "@/lib/highlight";
import { CopyButton } from "./copy-button";

/** Opens the source of a citation such as [src/app.py:10-20]. */
export type OpenSource = (path: string, start: number, end: number) => void;

const CITATION = /\[([^[\]\s:]+):(\d+)(?:-(\d+))?\]/g;

/** A reference to exact lines, drawn like a marked line number. */
export function SourceChip({
    path,
    start,
    end,
    onOpen,
}: {
    path: string;
    start: number;
    end: number;
    onOpen?: OpenSource;
}) {
    const name = path.slice(path.lastIndexOf("/") + 1);
    return (
        <button
            type="button"
            title={`${path}, lines ${start} to ${end}`}
            onClick={() => onOpen?.(path, start, end)}
            className="mx-0.5 inline-flex items-baseline rounded-sm border-l-2 border-accent bg-accent-soft px-1.5 font-mono text-[0.8em] text-accent hover:underline"
        >
            {name}:{start === end ? start : `${start}–${end}`}
        </button>
    );
}

/** Text in which citations become chips. */
function CitedText({ text, onOpen }: { text: string; onOpen?: OpenSource }) {
    const parts: React.ReactNode[] = [];
    let last = 0;
    for (const match of text.matchAll(CITATION)) {
        parts.push(text.slice(last, match.index));
        const start = Number(match[2]);
        parts.push(
            <SourceChip
                key={match.index}
                path={match[1]}
                start={start}
                end={Number(match[3] ?? start)}
                onOpen={onOpen}
            />,
        );
        last = match.index + match[0].length;
    }
    parts.push(text.slice(last));
    return <>{parts}</>;
}

function InlineNodes({ nodes, onOpen }: { nodes: Inline[]; onOpen?: OpenSource }) {
    return nodes.map((node, i) => {
        switch (node.type) {
            case "text":
                return <CitedText key={i} text={node.text} onOpen={onOpen} />;
            case "code":
                return (
                    <code key={i} className="rounded-sm bg-sunken px-1 py-px font-mono text-[0.88em]">
                        {node.text}
                    </code>
                );
            case "strong":
                return (
                    <strong key={i} className="font-semibold">
                        <InlineNodes nodes={node.children} onOpen={onOpen} />
                    </strong>
                );
            case "em":
                return (
                    <em key={i}>
                        <InlineNodes nodes={node.children} onOpen={onOpen} />
                    </em>
                );
            case "del":
                return (
                    <del key={i}>
                        <InlineNodes nodes={node.children} onOpen={onOpen} />
                    </del>
                );
            case "link":
                return (
                    <a
                        key={i}
                        href={node.href}
                        target="_blank"
                        rel="noopener noreferrer nofollow"
                        className="text-accent underline underline-offset-2"
                    >
                        <InlineNodes nodes={node.children} onOpen={onOpen} />
                    </a>
                );
        }
    });
}

/** One line of Markdown, for lists and labels. */
export function InlineMarkdown({ text, onOpen }: { text: string; onOpen?: OpenSource }) {
    return <InlineNodes nodes={parseInline(text)} onOpen={onOpen} />;
}

function CodeBlock({ code, language }: { code: string; language: string }) {
    const lines = React.useMemo(() => highlightLines(code, language), [code, language]);
    return (
        <div className="group relative rounded-md border bg-surface">
            <div className="absolute right-1 top-1 opacity-0 transition-opacity focus-within:opacity-100 group-hover:opacity-100">
                <CopyButton text={code} label="Copy code" />
            </div>
            <pre className="overflow-x-auto p-3 font-mono text-[12.5px] leading-5">
                <code dangerouslySetInnerHTML={{ __html: lines.join("\n") }} />
            </pre>
        </div>
    );
}

const HEADINGS = ["text-lg", "text-base", "text-[15px]", "text-sm", "text-sm", "text-sm"];

function BlockNode({ block, onOpen }: { block: Block; onOpen?: OpenSource }): React.ReactNode {
    const inline = (nodes: Inline[]) => <InlineNodes nodes={nodes} onOpen={onOpen} />;
    switch (block.type) {
        case "heading": {
            const Tag = `h${Math.min(block.level + 2, 6)}` as "h3";
            return (
                <Tag className={`${HEADINGS[block.level - 1]} pt-1 font-semibold`}>
                    {inline(block.children)}
                </Tag>
            );
        }
        case "paragraph":
            return <p className="whitespace-pre-wrap">{inline(block.children)}</p>;
        case "code":
            return <CodeBlock code={block.text} language={block.lang || "text"} />;
        case "list": {
            const List = block.ordered ? "ol" : "ul";
            return (
                <List
                    start={block.ordered ? block.start : undefined}
                    className={`space-y-1 pl-5 marker:text-faint ${block.ordered ? "list-decimal" : "list-disc"}`}
                >
                    {block.items.map((item, i) => (
                        <li key={i}>{inline(item)}</li>
                    ))}
                </List>
            );
        }
        case "quote":
            return (
                <blockquote className="space-y-2 border-l-2 border-line-strong pl-3 text-muted">
                    {block.children.map((child, i) => (
                        <BlockNode key={i} block={child} onOpen={onOpen} />
                    ))}
                </blockquote>
            );
        case "table":
            return (
                <div className="overflow-x-auto rounded-md border">
                    <table className="w-full text-left text-sm">
                        <thead className="bg-sunken">
                            <tr>
                                {block.head.map((cell, i) => (
                                    <th
                                        key={i}
                                        scope="col"
                                        style={{ textAlign: block.align[i] ?? undefined }}
                                        className="px-3 py-1.5 font-medium"
                                    >
                                        {inline(cell)}
                                    </th>
                                ))}
                            </tr>
                        </thead>
                        <tbody>
                            {block.rows.map((row, r) => (
                                <tr key={r} className="border-t">
                                    {row.map((cell, i) => (
                                        <td
                                            key={i}
                                            style={{ textAlign: block.align[i] ?? undefined }}
                                            className="px-3 py-1.5 align-top"
                                        >
                                            {inline(cell)}
                                        </td>
                                    ))}
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            );
        case "rule":
            return <hr />;
    }
}

/** Markdown as React elements; HTML in the source is never interpreted. */
export const Markdown = React.memo(function Markdown({
    source,
    onOpen,
}: {
    source: string;
    onOpen?: OpenSource;
}) {
    const blocks = React.useMemo(() => parseMarkdown(source), [source]);
    return (
        <div className="space-y-3 text-[15px] leading-relaxed">
            {blocks.map((block, i) => (
                <BlockNode key={i} block={block} onOpen={onOpen} />
            ))}
        </div>
    );
});
