"use client";

import * as React from "react";
import type { MessageItem } from "@/app/lib/conversations";
import { Markdown } from "@/components/markdown";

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

function AssistantMessage({ content, failed, onRetry }: { content: string; failed?: boolean; onRetry?: () => void }) {
    return (
        <div className="flex gap-3">
            <span aria-hidden="true" className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-indigo-600 font-mono text-[11px] font-semibold">
                K
            </span>
            <div className="min-w-0 flex-1">
                <p className="sr-only">Kontexa said:</p>
                {failed ? (
                    <div className="rounded-lg border border-amber-900/60 bg-amber-950/30 p-3 text-sm text-amber-100">
                        <Markdown source={content || "The reply failed."} />
                        {onRetry && (
                            <button type="button" onClick={onRetry} className="mt-2 text-sm font-medium text-amber-200 underline underline-offset-2">
                                Retry
                            </button>
                        )}
                    </div>
                ) : (
                    <Markdown source={content} />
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
            <ol aria-label="Messages" className="mx-auto max-w-3xl space-y-6 px-4 py-6">
                {messages.map((m, i) => (
                    <li key={m.id}>
                        {m.role === "user" ? (
                            <div className="flex justify-end">
                                <p className="sr-only">You said:</p>
                                <div className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl bg-zinc-800 px-4 py-2 text-sm text-zinc-100">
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
                            <AssistantMessage content={streamingText} />
                        ) : (
                            <p className="flex items-center gap-2 pl-9 text-sm text-zinc-500">
                                <span className="h-2 w-2 animate-pulse rounded-full bg-indigo-400" aria-hidden="true" />
                                Thinking…
                            </p>
                        )}
                    </li>
                )}
            </ol>
        </div>
    );
}
