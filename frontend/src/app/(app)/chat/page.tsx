"use client";

import * as React from "react";
import Link from "next/link";
import { errorMessage } from "@/app/lib/api";
import {
    ConversationItem,
    MessageItem,
    createConversationApi,
    deleteConversationApi,
    listConversationsApi,
    listMessagesApi,
    renameConversationApi,
    streamMessageApi,
} from "@/app/lib/conversations";
import { Composer } from "@/components/chat/composer";
import { ConversationList } from "@/components/chat/conversation-list";
import { MessageList } from "@/components/chat/message-list";
import { Alert, Button, ConfirmDialog, Input, Modal } from "@/components/ui";
import { useWorkspace } from "@/components/workspace-provider";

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

    const [conversations, setConversations] = React.useState<ConversationItem[]>([]);
    const [listLoading, setListLoading] = React.useState(true);
    const [selectedId, setSelectedId] = React.useState<string | null>(null);
    const [messages, setMessages] = React.useState<MessageItem[]>([]);
    const [messagesLoading, setMessagesLoading] = React.useState(false);
    const [streamingText, setStreamingText] = React.useState<string | null>(null);
    const [error, setError] = React.useState<{ text: string; retry?: () => void } | null>(null);
    const [lastPrompt, setLastPrompt] = React.useState<string | null>(null);
    const [draft, setDraft] = React.useState("");
    const [historyOpen, setHistoryOpen] = React.useState(false);
    const [renaming, setRenaming] = React.useState<ConversationItem | null>(null);
    const [renameTitle, setRenameTitle] = React.useState("");
    const [deleting, setDeleting] = React.useState<ConversationItem | null>(null);
    const [listAttempt, setListAttempt] = React.useState(0);
    const abortRef = React.useRef<AbortController | null>(null);
    /** The conversation on screen; async work checks it before touching the view. */
    const selectedRef = React.useRef<string | null>(null);
    const pendingCounter = React.useRef(0);

    async function fetchMessages(wsId: string, convId: string): Promise<void> {
        setMessagesLoading(true);
        try {
            const list = await listMessagesApi(wsId, convId);
            if (selectedRef.current === convId) setMessages(list);
        } catch (err) {
            if (selectedRef.current === convId) {
                setError({ text: errorMessage(err), retry: () => void fetchMessages(wsId, convId) });
            }
        } finally {
            setMessagesLoading(false);
        }
    }

    function showConversation(id: string | null, load: boolean): void {
        selectedRef.current = id;
        setSelectedId(id);
        writeConversationParam(id);
        if (!load) return;
        setMessages([]);
        setError(null);
        if (id && workspaceId) void fetchMessages(workspaceId, id);
    }

    // History for this workspace (the shell remounts the page per workspace); reopen ?c= if present.
    React.useEffect(() => {
        if (!workspaceId) return;
        let active = true;
        listConversationsApi(workspaceId)
            .then((list) => {
                if (!active) return;
                setConversations(list);
                const wanted = readConversationParam();
                showConversation(wanted && list.some((c) => c.id === wanted) ? wanted : null, true);
            })
            .catch((err) => {
                if (!active) return;
                setError({
                    text: errorMessage(err),
                    retry: () => {
                        setError(null);
                        setListLoading(true);
                        setListAttempt((n) => n + 1);
                    },
                });
            })
            .finally(() => {
                if (active) setListLoading(false);
            });
        return () => {
            active = false;
        };
        // showConversation only reads refs and setters; re-running on its identity would loop.
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [workspaceId, listAttempt]);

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
                setConversations((prev) => [created, ...prev]);
                showConversation(created.id, false);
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
        setMessages((prev) => [...prev, optimistic]);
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

        void listConversationsApi(workspaceId).then(setConversations).catch(() => undefined);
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
        showConversation(null, true);
        setHistoryOpen(false);
    };

    const rename = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!workspaceId || !renaming || !renameTitle.trim()) return;
        try {
            const updated = await renameConversationApi(workspaceId, renaming.id, renameTitle.trim());
            setConversations((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
            setRenaming(null);
        } catch (err) {
            setError({ text: errorMessage(err) });
        }
    };

    const remove = async () => {
        if (!workspaceId || !deleting) return;
        try {
            await deleteConversationApi(workspaceId, deleting.id);
            setConversations((prev) => prev.filter((c) => c.id !== deleting.id));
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
            loading={listLoading}
            selectedId={selectedId}
            canEdit={canWrite}
            onSelect={(c) => {
                if (c.id !== selectedId) {
                    stop();
                    showConversation(c.id, true);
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
            <aside aria-label="Conversation history" className="hidden w-64 shrink-0 border-r border-zinc-800/80 lg:block">
                {list}
            </aside>
            {historyOpen && (
                <div className="fixed inset-0 z-30 lg:hidden">
                    <div className="absolute inset-0 bg-black/60" aria-hidden="true" onClick={() => setHistoryOpen(false)} />
                    <aside aria-label="Conversation history" className="absolute inset-y-0 right-0 w-72 max-w-[85vw] border-l border-zinc-800 bg-surface">
                        {list}
                    </aside>
                </div>
            )}

            <section className="flex min-w-0 flex-1 flex-col">
                <div className="flex items-center justify-between gap-2 border-b border-zinc-800/80 px-4 py-2">
                    <h1 className="truncate text-sm font-medium text-zinc-200">
                        {selected?.title || (selectedId ? "Conversation" : "New chat")}
                    </h1>
                    <Button variant="ghost" size="sm" className="lg:hidden" onClick={() => setHistoryOpen(true)}>
                        History
                    </Button>
                </div>

                {showWelcome ? (
                    <div className="flex flex-1 flex-col items-center justify-center px-6 text-center">
                        <h2 className="text-xl font-semibold text-zinc-100">What are you working on?</h2>
                        <p className="mt-2 max-w-md text-sm text-zinc-400">
                            Chat answers from the model and this conversation. For answers that cite your
                            uploaded documents, use{" "}
                            <Link href="/knowledge" className="text-indigo-300 underline underline-offset-2">
                                Knowledge
                            </Link>
                            .
                        </p>
                    </div>
                ) : messagesLoading && messages.length === 0 ? (
                    <p role="status" className="flex-1 p-6 text-sm text-zinc-500">
                        Loading messages…
                    </p>
                ) : (
                    <MessageList
                        messages={messages}
                        streamingText={streamingText}
                        onRetry={lastPrompt ? () => void send(lastPrompt) : undefined}
                    />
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
