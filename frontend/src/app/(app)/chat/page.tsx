"use client";

import * as React from "react";
import Link from "next/link";
import { errorMessage } from "@/app/lib/api";
import {
    ConversationItem,
    MessageItem,
    createConversationApi,
    deleteConversationApi,
    renameConversationApi,
    streamMessageApi,
} from "@/app/lib/conversations";
import { useCommand } from "@/app/lib/commands";
import { queries } from "@/app/lib/queries";
import { fetchQuery, invalidateQueries, setQueryData } from "@/app/lib/query-cache";
import { useQuery } from "@/app/lib/use-query";
import { Composer } from "@/components/chat/composer";
import { ConversationList } from "@/components/chat/conversation-list";
import { MessageList } from "@/components/chat/message-list";
import { Alert, Button, ChatIcon, ConfirmDialog, Input, Modal, SparklesIcon } from "@/components/ui";
import { useWorkspace } from "@/components/workspace-provider";

const SUGGESTIONS = [
    "Explain how a request flows through a FastAPI app",
    "Write a checklist for reviewing a database migration",
    "How should I structure retries for a flaky HTTP call?",
    "Draft a runbook for rolling back a bad release",
];

function newKey(): string {
    return typeof crypto !== "undefined" && "randomUUID" in crypto
        ? crypto.randomUUID()
        : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

/** Keep the open conversation in the URL (?c=) so reloads and shared links reopen it. */
function readConversationParam(): string | null {
    return new URLSearchParams(window.location.search).get("c");
}

function writeConversationParam(id: string | null): void {
    const url = new URL(window.location.href);
    if (id) url.searchParams.set("c", id);
    else url.searchParams.delete("c");
    window.history.replaceState(null, "", url.toString());
}

export default function ChatPage() {
    const { workspace, hasRole } = useWorkspace();
    const workspaceId = workspace?.id ?? null;
    const canWrite = hasRole("member");

    const [selectedId, setSelectedId] = React.useState<string | null>(null);
    const [streamingText, setStreamingText] = React.useState<string | null>(null);
    const [error, setError] = React.useState<{ text: string; retry?: () => void } | null>(null);
    const [lastPrompt, setLastPrompt] = React.useState<string | null>(null);
    const [draft, setDraft] = React.useState("");
    const [historyOpen, setHistoryOpen] = React.useState(false);
    const [renaming, setRenaming] = React.useState<ConversationItem | null>(null);
    const [renameTitle, setRenameTitle] = React.useState("");
    const [deleting, setDeleting] = React.useState<ConversationItem | null>(null);
    const abortRef = React.useRef<AbortController | null>(null);
    /** The conversation on screen; async work checks it before touching the view. */
    const selectedRef = React.useRef<string | null>(null);
    const pendingCounter = React.useRef(0);

    // History and each conversation's messages are cached: reopening either is instant.
    const listQuery = useQuery(workspaceId ? queries.conversations(workspaceId) : null);
    const conversations = listQuery.data ?? [];
    const messagesQuery = useQuery(workspaceId && selectedId ? queries.messages(workspaceId, selectedId) : null);
    const messages = selectedId ? (messagesQuery.data ?? []) : [];
    const messagesLoading = messagesQuery.isLoading;
    const loadError = listQuery.error ?? messagesQuery.error;

    /** Reload a conversation's messages from the server, the source of truth after a reply. */
    async function fetchMessages(wsId: string, convId: string): Promise<void> {
        const q = queries.messages(wsId, convId);
        await fetchQuery(q.key, q.fetch).catch(() => undefined);
    }

    function showConversation(id: string | null): void {
        selectedRef.current = id;
        setSelectedId(id);
        writeConversationParam(id);
        setError(null);
    }

    // Reopen the conversation named in ?c= once the history is known (state adjusted in render).
    const [restored, setRestored] = React.useState(false);
    if (!restored && listQuery.data) {
        setRestored(true);
        const wanted = readConversationParam();
        if (wanted && listQuery.data.some((c) => c.id === wanted)) setSelectedId(wanted);
    }
    React.useEffect(() => {
        selectedRef.current = selectedId;
    }, [selectedId]);

    React.useEffect(() => () => abortRef.current?.abort(), []);

    const send = async (content: string) => {
        if (!workspaceId || streamingText !== null) return;
        setError(null);
        setLastPrompt(content);
        const controller = new AbortController();
        abortRef.current = controller;

        let convId = selectedId;
        if (!convId) {
            try {
                const created = await createConversationApi(workspaceId);
                convId = created.id;
                setQueryData<ConversationItem[]>(queries.conversations(workspaceId).key, (prev) => [created, ...(prev ?? [])]);
                // A new conversation has no messages yet; seed the cache so nothing is fetched.
                setQueryData<MessageItem[]>(queries.messages(workspaceId, created.id).key, []);
                showConversation(created.id);
            } catch (err) {
                abortRef.current = null;
                setDraft(content);
                setError({ text: errorMessage(err) });
                return;
            }
        }

        pendingCounter.current += 1;
        const optimistic: MessageItem = {
            id: `pending-${pendingCounter.current}`,
            conversation_id: convId,
            user_id: null,
            role: "user",
            content,
            created_at: "",
        };
        setQueryData<MessageItem[]>(queries.messages(workspaceId, convId).key, (prev) => [...(prev ?? []), optimistic]);
        setStreamingText("");

        let failure: string | null = null;
        try {
            await streamMessageApi(
                workspaceId,
                convId,
                content,
                {
                    onToken: (delta) => setStreamingText((prev) => (prev ?? "") + delta),
                    onError: (e) => {
                        failure = e.message;
                    },
                },
                controller.signal,
                newKey(),
            );
        } catch (err) {
            if (!controller.signal.aborted) failure = errorMessage(err);
        } finally {
            abortRef.current = null;
            setStreamingText(null);
        }

        // Titles and ordering change after a reply.
        invalidateQueries(queries.conversations(workspaceId).key);
        // The user may have opened another conversation meanwhile; leave that view alone.
        if (selectedRef.current !== convId) return;
        // The server is the source of truth: it saved the prompt and whatever reply was produced.
        await fetchMessages(workspaceId, convId);
        if (controller.signal.aborted) {
            setError({ text: "Stopped. Your message was saved; the partial reply was not." });
        } else if (failure) {
            setError({ text: failure, retry: () => void send(content) });
        }
    };

    const stop = () => abortRef.current?.abort();

    const startNewChat = () => {
        stop();
        showConversation(null);
        setHistoryOpen(false);
    };

    useCommand("new-chat", startNewChat);

    const rename = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!workspaceId || !renaming || !renameTitle.trim()) return;
        try {
            const updated = await renameConversationApi(workspaceId, renaming.id, renameTitle.trim());
            setQueryData<ConversationItem[]>(queries.conversations(workspaceId).key, (prev) =>
                prev?.map((c) => (c.id === updated.id ? updated : c)),
            );
            setRenaming(null);
        } catch (err) {
            setError({ text: errorMessage(err) });
        }
    };

    const remove = async () => {
        if (!workspaceId || !deleting) return;
        try {
            await deleteConversationApi(workspaceId, deleting.id);
            setQueryData<ConversationItem[]>(queries.conversations(workspaceId).key, (prev) =>
                prev?.filter((c) => c.id !== deleting.id),
            );
            if (selectedId === deleting.id) startNewChat();
            setDeleting(null);
        } catch (err) {
            setDeleting(null);
            setError({ text: errorMessage(err) });
        }
    };

    const selected = conversations.find((c) => c.id === selectedId) ?? null;
    const showWelcome = !selectedId && messages.length === 0 && streamingText === null;

    const list = (
        <ConversationList
            conversations={conversations}
            loading={listQuery.isLoading}
            selectedId={selectedId}
            canEdit={canWrite}
            onSelect={(c) => {
                if (c.id !== selectedId) {
                    stop();
                    showConversation(c.id);
                }
                setHistoryOpen(false);
            }}
            onNew={startNewChat}
            onRename={(c) => {
                setRenameTitle(c.title ?? "");
                setRenaming(c);
            }}
            onDelete={setDeleting}
        />
    );

    return (
        <div className="flex min-h-0 flex-1">
            <aside aria-label="Conversation history" className="hidden w-64 shrink-0 border-r border-white/[0.06] bg-surface/30 lg:block">
                {list}
            </aside>
            {historyOpen && (
                <div className="fixed inset-0 z-30 lg:hidden">
                    <div className="absolute inset-0 bg-black/60 backdrop-blur-sm animate-fade-in" aria-hidden="true" onClick={() => setHistoryOpen(false)} />
                    <aside aria-label="Conversation history" className="absolute inset-y-0 right-0 w-72 max-w-[85vw] border-l border-white/[0.06] bg-surface shadow-pop animate-fade-in">
                        {list}
                    </aside>
                </div>
            )}

            <section className="flex min-w-0 flex-1 flex-col">
                <div className="flex h-12 items-center justify-between gap-2 border-b border-white/[0.06] px-4">
                    <h1 className="truncate text-sm font-medium text-zinc-200">
                        {selected?.title || (selectedId ? "Conversation" : "New chat")}
                    </h1>
                    <Button variant="ghost" size="sm" className="lg:hidden" onClick={() => setHistoryOpen(true)}>
                        <ChatIcon className="h-3.5 w-3.5" />
                        History
                    </Button>
                </div>

                {showWelcome ? (
                    <div className="flex flex-1 flex-col items-center justify-center overflow-y-auto px-6 py-10 text-center animate-slide-up">
                        <span
                            aria-hidden="true"
                            className="mb-5 flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500 to-violet-600 text-white shadow-glow"
                        >
                            <SparklesIcon className="h-6 w-6" />
                        </span>
                        <h2 className="text-2xl font-semibold tracking-tight text-gradient">What are you working on?</h2>
                        <p className="mt-2 max-w-md text-sm text-zinc-400">
                            Chat answers from the model and this conversation. For answers that cite your
                            uploaded documents, use{" "}
                            <Link href="/knowledge" className="text-indigo-300 underline-offset-2 hover:underline">
                                Knowledge
                            </Link>
                            .
                        </p>
                        {canWrite && (
                            <ul aria-label="Suggestions" className="mt-8 grid w-full max-w-2xl gap-2 sm:grid-cols-2">
                                {SUGGESTIONS.map((text) => (
                                    <li key={text}>
                                        <button
                                            type="button"
                                            onClick={() => {
                                                setDraft(text);
                                                document.getElementById("chat-input")?.focus();
                                            }}
                                            className="h-full w-full rounded-xl border border-white/[0.07] bg-white/[0.02] px-4 py-3 text-left text-sm text-zinc-300 transition-[border-color,background-color,transform] hover:-translate-y-px hover:border-white/15 hover:bg-white/[0.04] hover:text-zinc-100"
                                        >
                                            {text}
                                        </button>
                                    </li>
                                ))}
                            </ul>
                        )}
                    </div>
                ) : messagesLoading && messages.length === 0 ? (
                    <div role="status" aria-label="Loading messages" className="mx-auto w-full max-w-3xl flex-1 space-y-6 px-4 py-8">
                        <div className="ml-auto h-10 w-2/5 skeleton rounded-2xl" />
                        <div className="flex gap-3">
                            <div className="h-7 w-7 skeleton rounded-lg" />
                            <div className="flex-1 space-y-2">
                                <div className="h-4 w-full skeleton" />
                                <div className="h-4 w-4/5 skeleton" />
                                <div className="h-4 w-3/5 skeleton" />
                            </div>
                        </div>
                    </div>
                ) : (
                    <MessageList
                        messages={messages}
                        streamingText={streamingText}
                        onRetry={lastPrompt ? () => void send(lastPrompt) : undefined}
                    />
                )}

                {loadError !== undefined && !error && (
                    <div className="mx-auto w-full max-w-3xl px-4 pb-2">
                        <Alert
                            onRetry={() => {
                                void listQuery.refetch();
                                void messagesQuery.refetch();
                            }}
                        >
                            {errorMessage(loadError)}
                        </Alert>
                    </div>
                )}
                {error && (
                    <div className="mx-auto w-full max-w-3xl px-4 pb-2">
                        <Alert onRetry={error.retry} onDismiss={() => setError(null)}>
                            {error.text}
                        </Alert>
                    </div>
                )}

                <Composer
                    value={draft}
                    onChange={setDraft}
                    onSend={(content) => void send(content)}
                    onStop={stop}
                    streaming={streamingText !== null}
                    disabled={!canWrite}
                    disabledReason="Viewers can read conversations but not send messages."
                />
            </section>

            <Modal isOpen={renaming !== null} onClose={() => setRenaming(null)} title="Rename conversation">
                <form onSubmit={rename} className="space-y-4">
                    <Input label="Title" required maxLength={200} value={renameTitle} onChange={(e) => setRenameTitle(e.target.value)} />
                    <div className="flex justify-end gap-2">
                        <Button type="button" variant="ghost" size="sm" onClick={() => setRenaming(null)}>
                            Cancel
                        </Button>
                        <Button type="submit" size="sm" disabled={!renameTitle.trim()}>
                            Save
                        </Button>
                    </div>
                </form>
            </Modal>

            <ConfirmDialog
                isOpen={deleting !== null}
                title="Delete conversation?"
                description={`“${deleting?.title || "Untitled conversation"}” and its messages will be removed.`}
                confirmLabel="Delete"
                onConfirm={remove}
                onClose={() => setDeleting(null)}
            />
        </div>
    );
}
