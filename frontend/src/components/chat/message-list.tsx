"use client";

import * as React from "react";
import type { MessageItem } from "@/app/lib/conversations";
import { Markdown } from "@/components/markdown";
import { CheckIcon, CopyIcon } from "@/components/ui";

export interface MessageListProps {
    messages: MessageItem[];
    streamingText: string | null;
    onRetry?: () => void;
}

/** Keeps the view pinned to the newest message unless the reader has scrolled up. */
function useStickToBottom(deps: unknown[]) {
    const ref = React.useRef<HTMLDivElement>(null);
    const pinned = React.useRef(true);
    React.useEffect(() => {
        const el = ref.current;
        if (el && pinned.current) el.scrollTop = el.scrollHeight;
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, deps);
    const onScroll = () => {
        const el = ref.current;
        if (el) pinned.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
    };
    return { ref, onScroll };
}

function CopyButton({ text }: { text: string }) {
    const [copied, setCopied] = React.useState(false);
    return (
        <button
            type="button"
            onClick={() => {
                void navigator.clipboard?.writeText(text).then(() => {
                    setCopied(true);
                    window.setTimeout(() => setCopied(false), 1500);
                });
            }}
            aria-label={copied ? "Copied" : "Copy reply"}
            title={copied ? "Copied" : "Copy"}
            className="inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-xs text-zinc-500 transition-colors hover:bg-white/[0.06] hover:text-zinc-200"
        >
            {copied ? <CheckIcon className="h-3.5 w-3.5 text-emerald-400" /> : <CopyIcon className="h-3.5 w-3.5" />}
            {copied ? "Copied" : "Copy"}
        </button>
    );
}

function AssistantMessage({
    content,
    failed,
    streaming,
    onRetry,
}: {
    content: string;
    failed?: boolean;
    streaming?: boolean;
    onRetry?: () => void;
}) {
    return (
        <div className="group flex gap-3">
            <span
                aria-hidden="true"
                className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 font-mono text-[11px] font-semibold text-white shadow-glow"
            >
                K
            </span>
            <div className="min-w-0 flex-1 pt-0.5">
                <p className="sr-only">Kontexa said:</p>
                {failed ? (
                    <div className="rounded-xl border border-amber-500/25 bg-amber-500/[0.07] p-3 text-sm text-amber-100">
                        <Markdown source={content || "The reply failed."} />
                        {onRetry && (
                            <button type="button" onClick={onRetry} className="mt-2 text-sm font-medium text-amber-200 underline underline-offset-2">
                                Retry
                            </button>
                        )}
                    </div>
                ) : (
                    <>
                        <Markdown source={content} />
                        {streaming ? (
                            <span aria-hidden="true" className="ml-0.5 inline-block h-4 w-[3px] translate-y-0.5 rounded-sm bg-indigo-400 animate-caret" />
                        ) : (
                            content && (
                                <div className="mt-1 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100 max-md:opacity-100">
                                    <CopyButton text={content} />
                                </div>
                            )
                        )}
                    </>
                )}
            </div>
        </div>
    );
}

export function MessageList({ messages, streamingText, onRetry }: MessageListProps) {
    const { ref, onScroll } = useStickToBottom([messages, streamingText]);
    const lastIndex = messages.length - 1;
    return (
        <div ref={ref} onScroll={onScroll} className="min-h-0 flex-1 overflow-y-auto">
            <ol aria-label="Messages" className="mx-auto max-w-3xl space-y-7 px-4 py-8">
                {messages.map((m, i) => (
                    <li key={m.id} className="animate-slide-up">
                        {m.role === "user" ? (
                            <div className="flex justify-end">
                                <p className="sr-only">You said:</p>
                                <div className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl rounded-br-md border border-white/[0.06] bg-zinc-800/80 px-4 py-2.5 text-[15px] leading-relaxed text-zinc-100">
                                    {m.content}
                                </div>
                            </div>
                        ) : (
                            <AssistantMessage
                                content={m.content}
                                failed={Boolean(m.metadata?.error)}
                                onRetry={i === lastIndex && streamingText === null ? onRetry : undefined}
                            />
                        )}
                    </li>
                ))}
                {streamingText !== null && (
                    <li aria-live="polite" aria-busy="true">
                        {streamingText ? (
                            <AssistantMessage content={streamingText} streaming />
                        ) : (
                            <p className="flex items-center gap-2.5 pl-10 text-sm text-zinc-500">
                                <span className="flex gap-1" aria-hidden="true">
                                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-indigo-400 [animation-delay:-0.3s]" />
                                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-indigo-400 [animation-delay:-0.15s]" />
                                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-indigo-400" />
                                </span>
                                Thinking…
                            </p>
                        )}
                    </li>
                )}
            </ol>
        </div>
    );
}
