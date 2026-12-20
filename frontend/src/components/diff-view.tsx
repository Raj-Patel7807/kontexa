"use client";

import * as React from "react";
import { ChevronDown } from "lucide-react";
import { parseDiff, type DiffFile } from "@/lib/diff";
import { escapeHtml, highlightLines, languageOf } from "@/lib/highlight";
import { cx } from "@/lib/format";

const ROW = {
    add: "bg-ok-soft",
    del: "bg-bad-soft",
    context: "",
    hunk: "bg-sunken text-faint",
};

function FileDiff({
    file,
    annotations,
}: {
    file: DiffFile;
    annotations?: Map<number, React.ReactNode>;
}) {
    const [open, setOpen] = React.useState(file.lines.length < 600);
    const html = React.useMemo(() => {
        // Highlight the text without markers; hunks break syntax, so this is best effort.
        const text = file.lines.map((l) => (l.type === "hunk" ? "" : l.text)).join("\n");
        return highlightLines(text, languageOf(file.path));
    }, [file]);
    return (
        <section className="overflow-hidden rounded-md border bg-surface">
            <button
                type="button"
                onClick={() => setOpen(!open)}
                aria-expanded={open}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-[13px] hover:bg-sunken"
            >
                <ChevronDown size={15} className={cx("text-faint", !open && "-rotate-90")} />
                <span className="min-w-0 flex-1 truncate font-mono">{file.path}</span>
                {file.status !== "modified" && <span className="text-muted">{file.status}</span>}
                <span className="text-ok">+{file.additions}</span>
                <span className="text-bad">−{file.deletions}</span>
            </button>
            {open && (
                <div className="overflow-x-auto border-t font-mono text-[12.5px] leading-5">
                    <div className="w-max min-w-full">
                        {file.lines.map((line, i) => (
                            <React.Fragment key={i}>
                                <div className={cx("flex", ROW[line.type])}>
                                    <span className="w-11 shrink-0 select-none pr-2 text-right text-faint">
                                        {line.oldLine}
                                    </span>
                                    <span className="w-11 shrink-0 select-none border-r-2 pr-2 text-right text-faint">
                                        {line.newLine}
                                    </span>
                                    <span className="w-5 shrink-0 select-none text-center text-muted">
                                        {line.type === "add" ? "+" : line.type === "del" ? "−" : ""}
                                    </span>
                                    <code
                                        className="whitespace-pre pr-6"
                                        dangerouslySetInnerHTML={{
                                            __html:
                                                line.type === "hunk"
                                                    ? escapeHtml(line.text)
                                                    : html[i] || " ",
                                        }}
                                    />
                                </div>
                                {line.newLine && line.type !== "del" && annotations?.get(line.newLine)}
                            </React.Fragment>
                        ))}
                        {file.lines.length === 0 && (
                            <p className="px-3 py-2 font-sans text-muted">No text changes.</p>
                        )}
                    </div>
                </div>
            )}
        </section>
    );
}

/** A unified diff, one collapsible section per file. */
export function DiffView({
    diff,
    annotations,
}: {
    diff: string;
    /** Content shown below a line of the new file: path → line → node. */
    annotations?: Map<string, Map<number, React.ReactNode>>;
}) {
    const files = React.useMemo(() => parseDiff(diff), [diff]);
    return (
        <div className="space-y-3">
            {files.map((file) => (
                <FileDiff key={file.path} file={file} annotations={annotations?.get(file.path)} />
            ))}
        </div>
    );
}
