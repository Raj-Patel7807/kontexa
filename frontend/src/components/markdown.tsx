"use client";

import * as React from "react";
import { Block, Inline, parseMarkdown } from "@/app/lib/markdown";
import { CodeBlock } from "@/components/ui";

function renderInline(nodes: Inline[]): React.ReactNode[] {
    return nodes.map((node, i) => {
        switch (node.type) {
            case "text":
                return <React.Fragment key={i}>{node.text}</React.Fragment>;
            case "code":
                return (
                    <code key={i} className="rounded bg-zinc-800 px-1 py-0.5 font-mono text-[0.85em] text-zinc-100">
                        {node.text}
                    </code>
                );
            case "strong":
                return <strong key={i} className="font-semibold text-zinc-50">{renderInline(node.children)}</strong>;
            case "em":
                return <em key={i}>{renderInline(node.children)}</em>;
            case "del":
                return <del key={i}>{renderInline(node.children)}</del>;
            case "link":
                return (
                    <a key={i} href={node.href} target="_blank" rel="noopener noreferrer nofollow" className="text-indigo-300 underline underline-offset-2 hover:text-indigo-200">
                        {renderInline(node.children)}
                    </a>
                );
        }
    });
}

const HEADING_CLASS = ["text-lg", "text-base", "text-base", "text-sm", "text-sm", "text-sm"];

function renderBlock(block: Block, key: number): React.ReactNode {
    switch (block.type) {
        case "heading": {
            const Tag = `h${Math.min(block.level + 2, 6)}` as "h3";
            return (
                <Tag key={key} className={`${HEADING_CLASS[block.level - 1]} font-semibold text-zinc-50`}>
                    {renderInline(block.children)}
                </Tag>
            );
        }
        case "paragraph":
            return (
                <p key={key} className="whitespace-pre-wrap">
                    {renderInline(block.children)}
                </p>
            );
        case "code":
            return <CodeBlock key={key} code={block.text} language={block.lang || "text"} />;
        case "list": {
            const items = block.items.map((item, i) => <li key={i}>{renderInline(item)}</li>);
            return block.ordered ? (
                <ol key={key} start={block.start} className="list-decimal space-y-1 pl-5">{items}</ol>
            ) : (
                <ul key={key} className="list-disc space-y-1 pl-5">{items}</ul>
            );
        }
        case "quote":
            return (
                <blockquote key={key} className="space-y-2 border-l-2 border-zinc-700 pl-3 text-zinc-400">
                    {block.children.map(renderBlock)}
                </blockquote>
            );
        case "table":
            return (
                <div key={key} className="overflow-x-auto rounded-lg border border-zinc-800">
                    <table className="w-full text-left text-sm">
                        <thead className="bg-zinc-900">
                            <tr>
                                {block.head.map((cell, c) => (
                                    <th key={c} scope="col" style={{ textAlign: block.align[c] ?? undefined }} className="border-b border-zinc-800 px-3 py-1.5 font-medium">
                                        {renderInline(cell)}
                                    </th>
                                ))}
                            </tr>
                        </thead>
                        <tbody>
                            {block.rows.map((row, r) => (
                                <tr key={r} className="border-b border-zinc-800/60 last:border-0">
                                    {row.map((cell, c) => (
                                        <td key={c} style={{ textAlign: block.align[c] ?? undefined }} className="px-3 py-1.5 align-top">
                                            {renderInline(cell)}
                                        </td>
                                    ))}
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            );
        case "rule":
            return <hr key={key} className="border-zinc-800" />;
    }
}

/** Renders Markdown as React elements only; no HTML from the source is ever interpreted. */
export function Markdown({ source }: { source: string }) {
    const blocks = React.useMemo(() => parseMarkdown(source), [source]);
    return <div className="space-y-3 text-[15px] leading-relaxed text-zinc-200">{blocks.map(renderBlock)}</div>;
}
