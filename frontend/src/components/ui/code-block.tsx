"use client";

import * as React from "react";

export interface CodeBlockProps {
    code: string;
    language?: string;
    filename?: string;
}

/**
 * Monospace code block with language/filename header and copy-to-clipboard button.
 */
export function CodeBlock({ code, language = "text", filename }: CodeBlockProps) {
    const [copied, setCopied] = React.useState(false);

    const handleCopy = async () => {
        try {
            await navigator.clipboard.writeText(code);
            setCopied(true);
            setTimeout(() => setCopied(false), 1800);
        } catch {
            // Clipboard API may be unavailable in non-HTTPS contexts
        }
    };

    return (
        <div className="rounded-lg border border-slate-800 bg-slate-950 overflow-hidden">
            <div className="flex items-center justify-between px-3 py-1.5 bg-slate-900/80 border-b border-slate-800 text-xs text-slate-400">
                <span className="font-mono">{filename || language}</span>
                <button
                    type="button"
                    onClick={handleCopy}
                    className="px-2 py-0.5 rounded hover:bg-slate-800 text-slate-300 transition-colors"
                    aria-label="Copy code"
                >
                    {copied ? "Copied" : "Copy"}
                </button>
            </div>
            <pre className="p-3 overflow-x-auto text-xs font-mono text-slate-200 leading-relaxed">
                <code>{code}</code>
            </pre>
        </div>
    );
}
