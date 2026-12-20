"use client";

import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, apiFetch, ApiError, errorMessage } from "./api";
import { useSession } from "./session";
import { SseParser } from "./sse";
import type { AgentStep, ChatMessage, ChatMode, Conversation } from "./types";

interface Stream {
    status: string | null;
    active: boolean;
}

type ServerEvent =
    | { type: "meta"; conversation_id: string }
    | { type: "status"; text: string }
    | ({ type: "step" } & AgentStep)
    | { type: "delta"; text: string }
    | { type: "done"; message_id: string; content: string; citations: ChatMessage["citations"] }
    | { type: "error"; message: string }
    | { type: "evidence" };

const message = (
    role: ChatMessage["role"],
    content: string,
    mode: ChatMode,
): ChatMessage => ({
    id: crypto.randomUUID(),
    role,
    content,
    mode,
    citations: [],
    steps: [],
    error: null,
});

/** State of one open conversation: loads it, sends questions and follows the streamed answer. */
export function useChat(repositoryId: string, onStarted: (conversationId: string) => void) {
    const { path, workspace } = useSession();
    const client = useQueryClient();
    const [messages, setMessages] = React.useState<ChatMessage[]>([]);
    const [stream, setStream] = React.useState<Stream>({ status: null, active: false });
    const [loadError, setLoadError] = React.useState<unknown>(null);
    const [loading, setLoading] = React.useState(false);
    const conversation = React.useRef<string | null>(null);
    const request = React.useRef<AbortController | null>(null);
    const base = path(`/repositories/${repositoryId}`);

    const open = React.useCallback(
        async (id: string | null) => {
            if (id === conversation.current) return;
            request.current?.abort();
            const controller = new AbortController();
            request.current = controller;
            conversation.current = id;
            setMessages([]);
            setLoadError(null);
            setStream({ status: null, active: false });
            setLoading(id !== null);
            if (!id) return;
            try {
                const data = await api<Conversation & { messages: ChatMessage[] }>(
                    `${base}/conversations/${id}`,
                    { signal: controller.signal },
                );
                setMessages(data.messages);
            } catch (error) {
                if (!controller.signal.aborted) setLoadError(error);
            } finally {
                if (!controller.signal.aborted) setLoading(false);
            }
        },
        [base],
    );

    const send = React.useCallback(
        async (text: string, mode: ChatMode) => {
            request.current?.abort();
            const controller = new AbortController();
            request.current = controller;
            const answer = message("assistant", "", mode);
            const update = (change: (current: ChatMessage) => Partial<ChatMessage>) => {
                if (controller.signal.aborted) return;
                setMessages((all) =>
                    all.map((m) => (m.id === answer.id ? { ...m, ...change(m) } : m)),
                );
            };
            setMessages((all) => [...all, message("user", text, mode), answer]);
            setStream({ status: "Reading the question", active: true });

            let finished = false;
            const handle = (event: ServerEvent) => {
                switch (event.type) {
                    case "meta":
                        if (conversation.current !== event.conversation_id) {
                            conversation.current = event.conversation_id;
                            onStarted(event.conversation_id);
                        }
                        break;
                    case "status":
                        setStream({ status: event.text, active: true });
                        break;
                    case "step": {
                        const step = { tool: event.tool, target: event.target, reason: event.reason };
                        update((m) => ({ steps: [...m.steps, step] }));
                        break;
                    }
                    case "delta":
                        update((m) => ({ content: m.content + event.text }));
                        break;
                    case "done":
                        finished = true;
                        update(() => ({ content: event.content, citations: event.citations }));
                        break;
                    case "error":
                        finished = true;
                        update(() => ({ error: event.message }));
                }
            };

            try {
                const response = await apiFetch(`${base}/chat`, {
                    method: "POST",
                    body: { message: text, mode, conversation_id: conversation.current },
                    accept: "text/event-stream",
                    signal: controller.signal,
                });
                const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
                const parser = new SseParser();
                for (;;) {
                    const { done, value } = await reader.read();
                    if (done) break;
                    for (const { event, data } of parser.push(value)) {
                        if (controller.signal.aborted) return;
                        handle({ type: event, ...JSON.parse(data) } as ServerEvent);
                    }
                }
                if (!finished) throw new ApiError("The connection closed before the answer was complete.", 0);
            } catch (error) {
                if (!controller.signal.aborted) update(() => ({ error: errorMessage(error) }));
            } finally {
                if (!controller.signal.aborted) {
                    setStream({ status: null, active: false });
                    void client.invalidateQueries({
                        queryKey: [workspace.workspace_id, "conversations", repositoryId],
                    });
                }
            }
        },
        [base, client, workspace.workspace_id, repositoryId, onStarted],
    );

    const stop = React.useCallback(() => {
        request.current?.abort();
        setStream({ status: null, active: false });
        setMessages((all) =>
            all.map((m, i) =>
                i === all.length - 1 && m.role === "assistant" && !m.error
                    ? { ...m, error: "Stopped." }
                    : m,
            ),
        );
    }, []);

    React.useEffect(() => () => request.current?.abort(), []);
    return { messages, stream, loading, loadError, open, send, stop };
}
