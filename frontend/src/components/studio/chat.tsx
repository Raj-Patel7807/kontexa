"use client";

import * as React from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowUp, History, Plus, Square, Trash2 } from "lucide-react";
import { useChat } from "@/lib/chat";
import { cx, fileName, lineRange, timeAgo } from "@/lib/format";
import { useConversations, useSend } from "@/lib/queries";
import { useSession } from "@/lib/session";
import type { AgentStep, ChatMessage, ChatMode } from "@/lib/types";
import { CopyButton } from "@/components/copy-button";
import { Markdown, type OpenSource } from "@/components/markdown";
import { Button, IconButton } from "@/components/ui/button";
import { EmptyState, ErrorState, Notice, Skeleton } from "@/components/ui/states";
import { useStudioRepository } from "./shell";
import { SourcePeek, type Source } from "./source-peek";

const SUGGESTIONS = [
    "What does this project do, and how is it organised?",
    "Where does execution start, and what happens next?",
    "How are errors handled?",
    "Which parts have no tests?",
];

const MODES: { value: ChatMode; label: string; hint: string }[] = [
    { value: "ask", label: "Quick", hint: "Answers from one search of the code." },
    { value: "agent", label: "Deep", hint: "Reads files and follows calls before answering. Slower." },
];

const TOOL_LABELS: Record<string, string> = {
    search_code: "Searched for",
    read_file: "Read",
    find_symbol: "Looked up",
    list_files: "Listed",
    find_references: "Traced uses of",
};

export function Steps({ steps, open }: { steps: AgentStep[]; open?: boolean }) {
    if (steps.length === 0) return null;
    return (
        <details open={open} className="mb-3 text-[13px] text-muted">
            <summary className="w-fit cursor-pointer hover:text-ink">
                Explored the code in {steps.length} {steps.length === 1 ? "step" : "steps"}
            </summary>
            <ol className="ml-1.5 mt-2 space-y-1.5 border-l pl-4">
                {steps.map((step, i) => (
                    <li key={i}>
                        {TOOL_LABELS[step.tool] ?? step.tool}{" "}
                        <span className="break-all font-mono text-ink">{step.target}</span>
                        {step.reason && <span className="block text-faint">{step.reason}</span>}
                    </li>
                ))}
            </ol>
        </details>
    );
}

function Answer({
    message,
    status,
    onOpen,
}: {
    message: ChatMessage;
    /** Set while this answer is being written. */
    status: string | null;
    onOpen: OpenSource;
}) {
    return (
        <article className="min-w-0">
            <Steps steps={message.steps} open={status !== null && !message.content} />
            {message.content && <Markdown source={message.content} onOpen={onOpen} />}
            {status !== null && !message.content && (
                <p className="animate-pulse text-muted" role="status">
                    {status}…
                </p>
            )}
            {message.error && (
                <div className="mt-3">
                    <Notice tone={message.error === "Stopped." ? "neutral" : "bad"}>
                        {message.error}
                    </Notice>
                </div>
            )}
            {status === null && message.content && (
                <footer className="mt-4 flex items-start gap-2">
                    {message.citations.length > 0 && (
                        <ul aria-label="Sources" className="flex min-w-0 flex-1 flex-wrap gap-1.5">
                            {message.citations.map((c) => (
                                <li key={`${c.path}:${c.start_line}-${c.end_line}`}>
                                    <button
                                        type="button"
                                        title={c.path}
                                        onClick={() => onOpen(c.path, c.start_line, c.end_line)}
                                        className="flex max-w-64 items-center rounded-sm border bg-surface text-left text-xs hover:border-accent"
                                    >
                                        <span className="border-r-2 border-accent px-1.5 py-1 font-mono text-accent">
                                            {lineRange(c.start_line, c.end_line)}
                                        </span>
                                        <span className="truncate px-2">{fileName(c.path)}</span>
                                    </button>
                                </li>
                            ))}
                        </ul>
                    )}
                    <CopyButton text={message.content} label="Copy answer" />
                </footer>
            )}
        </article>
    );
}

function Composer({
    busy,
    onSend,
    onStop,
}: {
    busy: boolean;
    onSend: (text: string, mode: ChatMode) => void;
    onStop: () => void;
}) {
    const [text, setText] = React.useState("");
    const [mode, setMode] = React.useState<ChatMode>("ask");
    const submit = () => {
        if (!text.trim() || busy) return;
        onSend(text.trim(), mode);
        setText("");
    };
    return (
        <form
            onSubmit={(event) => {
                event.preventDefault();
                submit();
            }}
            className="rounded-lg border border-line-strong bg-surface focus-within:border-accent focus-within:ring-1 focus-within:ring-accent"
        >
            <textarea
                value={text}
                onChange={(event) => setText(event.target.value)}
                onKeyDown={(event) => {
                    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                        event.preventDefault();
                        submit();
                    }
                }}
                rows={2}
                maxLength={8000}
                aria-label="Question"
                placeholder="Ask about this repository"
                className="field-sizing-content block max-h-52 w-full resize-none bg-transparent px-4 pt-3 text-[15px] placeholder:text-faint focus:outline-none"
            />
            <div className="flex items-center gap-3 p-2 pl-3">
                <div role="radiogroup" aria-label="Answer depth" className="flex rounded-md bg-sunken p-0.5">
                    {MODES.map((m) => (
                        <button
                            key={m.value}
                            type="button"
                            role="radio"
                            aria-checked={mode === m.value}
                            title={m.hint}
                            onClick={() => setMode(m.value)}
                            className={cx(
                                "rounded-sm px-2.5 py-0.5 text-[13px]",
                                mode === m.value ? "bg-surface font-medium shadow-sm" : "text-muted",
                            )}
                        >
                            {m.label}
                        </button>
                    ))}
                </div>
                <span className="hidden min-w-0 truncate text-[13px] text-faint sm:block">
                    {MODES.find((m) => m.value === mode)?.hint}
                </span>
                {busy ? (
                    <Button size="sm" className="ml-auto" onClick={onStop}>
                        <Square size={12} fill="currentColor" /> Stop
                    </Button>
                ) : (
                    <Button
                        type="submit"
                        size="sm"
                        variant="primary"
                        className="ml-auto"
                        disabled={!text.trim()}
                    >
                        <ArrowUp size={15} /> Ask
                    </Button>
                )}
            </div>
        </form>
    );
}

export function Chat() {
    const repo = useStudioRepository();
    const { can } = useSession();
    const router = useRouter();
    const params = useSearchParams();
    const selected = params.get("c");
    const base = `/repositories/${repo.id}/chat`;
    const conversations = useConversations(repo.id, can("member"));
    const [source, setSource] = React.useState<Source | null>(null);
    const [showHistory, setShowHistory] = React.useState(false);
    const scroller = React.useRef<HTMLDivElement>(null);
    const follow = React.useRef(true);

    const started = React.useCallback(
        (id: string) => router.replace(`${base}?c=${id}`, { scroll: false }),
        [router, base],
    );
    const { messages, stream, loading, loadError, open, send, stop } = useChat(repo.id, started);
    React.useEffect(() => void open(selected), [open, selected]);

    // Follow the answer unless the reader scrolled up.
    React.useEffect(() => {
        const element = scroller.current;
        if (element && follow.current) element.scrollTop = element.scrollHeight;
    }, [messages]);

    const remove = useSend<string>(
        (id) => [`/repositories/${repo.id}/conversations/${id}`, { method: "DELETE" }],
        {
            invalidate: [["conversations", repo.id]],
            onSuccess: (_, id) => id === selected && router.replace(base),
        },
    );
    const ask = (text: string, mode: ChatMode) => {
        follow.current = true;
        void send(text, mode);
    };
    const openSource: OpenSource = (path, start, end) => setSource({ path, start, end });

    if (!can("member")) {
        return (
            <EmptyState title="Chat is for members">
                You can view this workspace. Ask an admin for the member role to use chat.
            </EmptyState>
        );
    }
    return (
        <div className="flex min-h-0 flex-1">
            <aside
                aria-label="Conversations"
                className={cx(
                    "w-60 shrink-0 flex-col border-r bg-surface lg:flex",
                    showHistory ? "absolute inset-y-0 left-0 z-20 flex" : "hidden",
                )}
            >
                <div className="p-2">
                    <Button
                        size="sm"
                        className="w-full"
                        onClick={() => {
                            setShowHistory(false);
                            void open(null);
                            router.push(base);
                        }}
                    >
                        <Plus size={14} /> New conversation
                    </Button>
                </div>
                <ul className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
                    {conversations.data?.map((c) => (
                        <li key={c.id} className="group relative">
                            <button
                                type="button"
                                aria-current={c.id === selected || undefined}
                                onClick={() => {
                                    setShowHistory(false);
                                    router.push(`${base}?c=${c.id}`);
                                }}
                                className={cx(
                                    "w-full rounded-md py-1.5 pl-2 pr-8 text-left text-[13px] hover:bg-sunken",
                                    c.id === selected && "bg-sunken",
                                )}
                            >
                                <span className="block truncate">{c.title}</span>
                                <span className="text-xs text-faint">{timeAgo(c.updated_at)}</span>
                            </button>
                            <IconButton
                                label={`Delete "${c.title}"`}
                                onClick={() => remove.mutate(c.id)}
                                className="absolute right-1 top-1.5 h-7 w-7 opacity-0 focus-visible:opacity-100 group-hover:opacity-100"
                            >
                                <Trash2 size={14} />
                            </IconButton>
                        </li>
                    ))}
                    {conversations.data?.length === 0 && (
                        <li className="px-2 py-3 text-[13px] text-faint">
                            Your conversations appear here. Only you can see them.
                        </li>
                    )}
                </ul>
            </aside>
            <div className="flex min-w-0 flex-1 flex-col">
                <button
                    type="button"
                    className="flex items-center gap-2 border-b bg-surface px-4 py-2 text-[13px] lg:hidden"
                    aria-expanded={showHistory}
                    onClick={() => setShowHistory(!showHistory)}
                >
                    <History size={14} /> Conversations
                </button>
                <div
                    ref={scroller}
                    onScroll={(event) => {
                        const e = event.currentTarget;
                        follow.current = e.scrollHeight - e.scrollTop - e.clientHeight < 60;
                    }}
                    className="min-h-0 flex-1 overflow-y-auto"
                >
                    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">
                        {loadError ? (
                            <ErrorState error={loadError} />
                        ) : loading ? (
                            <Skeleton rows={6} />
                        ) : messages.length === 0 ? (
                            <div className="pt-[6vh]">
                                <h1 className="text-2xl font-semibold tracking-tight">
                                    What do you want to know about {repo.full_name.split("/")[1]}?
                                </h1>
                                <p className="mt-1.5 text-muted">
                                    Answers cite the lines they come from. Select a citation to read them.
                                </p>
                                <ul className="mt-6 divide-y border-y">
                                    {SUGGESTIONS.map((s) => (
                                        <li key={s}>
                                            <button
                                                type="button"
                                                onClick={() => ask(s, "ask")}
                                                className="w-full py-2.5 text-left hover:text-accent"
                                            >
                                                {s}
                                            </button>
                                        </li>
                                    ))}
                                </ul>
                            </div>
                        ) : (
                            <div className="space-y-8">
                                {messages.map((m, i) =>
                                    m.role === "user" ? (
                                        <p
                                            key={m.id}
                                            className="whitespace-pre-wrap break-words border-t pt-6 text-[17px] font-medium first:border-t-0 first:pt-0"
                                        >
                                            {m.content}
                                        </p>
                                    ) : (
                                        <Answer
                                            key={m.id}
                                            message={m}
                                            onOpen={openSource}
                                            status={
                                                stream.active && i === messages.length - 1
                                                    ? (stream.status ?? "")
                                                    : null
                                            }
                                        />
                                    ),
                                )}
                            </div>
                        )}
                    </div>
                </div>
                <div className="mx-auto w-full max-w-3xl px-3 pb-3 sm:px-6 sm:pb-5">
                    <Composer busy={stream.active} onSend={ask} onStop={stop} />
                </div>
            </div>
            {source && (
                <SourcePeek repositoryId={repo.id} source={source} onClose={() => setSource(null)} />
            )}
        </div>
    );
}
