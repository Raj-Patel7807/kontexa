"use client";

import * as React from "react";
import { highlightLines } from "@/lib/highlight";
import { cx } from "@/lib/format";

/** Lines are grouped so the browser can skip rendering the parts of a file out of view. */
const BLOCK = 80;

/**
 * Numbered, highlighted code. The marked range gets a bar in the gutter, the same sign that
 * citations and findings use everywhere in the product.
 */
export const CodeView = React.memo(function CodeView({
    code,
    language,
    firstLine = 1,
    marked,
    scrollToMarked = false,
    onSelectLine,
    className,
}: {
    code: string;
    language: string;
    firstLine?: number;
    marked?: [number, number];
    scrollToMarked?: boolean;
    onSelectLine?: (line: number) => void;
    className?: string;
}) {
    const lines = React.useMemo(() => highlightLines(code, language), [code, language]);
    const container = React.useRef<HTMLDivElement>(null);
    const target = scrollToMarked ? marked?.[0] : undefined;

    React.useEffect(() => {
        if (target === undefined) return;
        const line = container.current?.querySelector(`[data-line="${target}"]`);
        line?.scrollIntoView({ block: "center" });
    }, [target, code]);

    const gutter = `${String(firstLine + lines.length - 1).length + 1}ch`;
    const blocks = Array.from({ length: Math.ceil(lines.length / BLOCK) }, (_, i) => i * BLOCK);
    return (
        <div
            ref={container}
            className={cx("overflow-auto bg-surface font-mono text-[12.5px] leading-5", className)}
        >
            <div className="w-max min-w-full py-2">
                {blocks.map((offset) => {
                    const part = lines.slice(offset, offset + BLOCK);
                    return (
                        <div
                            key={offset}
                            style={{
                                contentVisibility: "auto",
                                containIntrinsicSize: `auto ${part.length * 20}px`,
                            }}
                        >
                            {part.map((html, index) => {
                                const number = firstLine + offset + index;
                                const active =
                                    marked !== undefined &&
                                    number >= marked[0] &&
                                    number <= marked[1];
                                return (
                                    <div
                                        key={number}
                                        data-line={number}
                                        className={cx("flex", active && "bg-accent-soft")}
                                    >
                                        <span
                                            onClick={onSelectLine && (() => onSelectLine(number))}
                                            className={cx(
                                                "sticky left-0 mr-4 select-none border-r-2 pl-3 pr-2.5 text-right",
                                                active
                                                    ? "border-r-accent bg-accent-soft text-accent"
                                                    : "border-r-line bg-surface text-faint",
                                                onSelectLine && "cursor-pointer hover:text-ink",
                                            )}
                                            style={{ minWidth: `calc(${gutter} + 1.4rem)` }}
                                        >
                                            {number}
                                        </span>
                                        <code
                                            className="whitespace-pre pr-6"
                                            // highlightLines escapes the source text.
                                            dangerouslySetInnerHTML={{ __html: html || " " }}
                                        />
                                    </div>
                                );
                            })}
                        </div>
                    );
                })}
            </div>
        </div>
    );
});
