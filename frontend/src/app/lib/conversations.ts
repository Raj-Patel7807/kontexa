/**
 * Conversation and message API client, including the SSE chat stream.
 */

import { api, apiFetch, seg } from "./api";
import { SseParser } from "./sse";

export interface ConversationItem {
    id: string;
    workspace_id: string;
    project_id: string | null;
    title: string | null;
    is_active: boolean;
    created_at: string;
    updated_at: string;
}

export interface MessageItem {
    id: string;
    conversation_id: string;
    user_id: string | null;
    role: "user" | "assistant" | "system";
    content: string;
    metadata?: Record<string, unknown> | null;
    created_at: string;
}

function convPath(workspaceId: string, conversationId?: string): string {
    const base = `/workspaces/${seg(workspaceId)}/conversations`;
    return conversationId ? `${base}/${seg(conversationId)}` : base;
}

export function listConversationsApi(
    workspaceId: string,
    projectId?: string,
): Promise<ConversationItem[]> {
    return api(convPath(workspaceId), {
        query: { project_id: projectId },
        errorMessage: "Failed to load conversations.",
    });
}

export function createConversationApi(
    workspaceId: string,
    projectId?: string,
    title?: string,
    csrfToken?: string,
): Promise<ConversationItem> {
    return api(convPath(workspaceId), {
        method: "POST",
        body: { project_id: projectId || undefined, title: title || undefined },
        csrf: csrfToken,
        errorMessage: "Failed to create conversation.",
    });
}

export function renameConversationApi(
    workspaceId: string,
    conversationId: string,
    title: string,
    csrfToken?: string,
): Promise<ConversationItem> {
    return api(convPath(workspaceId, conversationId), {
        method: "PATCH",
        body: { title },
        csrf: csrfToken,
        errorMessage: "Failed to rename conversation.",
    });
}

export function deleteConversationApi(
    workspaceId: string,
    conversationId: string,
    csrfToken?: string,
): Promise<void> {
    return api(convPath(workspaceId, conversationId), {
        method: "DELETE",
        csrf: csrfToken,
        errorMessage: "Failed to delete conversation.",
    });
}

export function listMessagesApi(
    workspaceId: string,
    conversationId: string,
): Promise<MessageItem[]> {
    return api(`${convPath(workspaceId, conversationId)}/messages`, {
        errorMessage: "Failed to load messages.",
    });
}

export function sendMessageApi(
    workspaceId: string,
    conversationId: string,
    content: string,
    idempotencyKey?: string,
    csrfToken?: string,
): Promise<MessageItem[]> {
    return api(`${convPath(workspaceId, conversationId)}/messages`, {
        method: "POST",
        body: { content, idempotency_key: idempotencyKey || undefined },
        csrf: csrfToken,
        errorMessage: "Failed to send message.",
    });
}

export interface StreamChatCallbacks {
    onToken: (delta: string) => void;
    onUsage?: (usage: {
        prompt_tokens: number;
        completion_tokens: number;
        total_tokens: number;
        model: string;
        cost_usd: number;
    }) => void;
    onError?: (error: { code: string; message: string }) => void;
    onDone?: () => void;
}

/**
 * Stream an assistant reply over SSE. Resolves when the stream ends or is aborted.
 * Rejects with ApiError if the request is refused, or a network error if the connection drops.
 */
export async function streamMessageApi(
    workspaceId: string,
    conversationId: string,
    content: string,
    callbacks: StreamChatCallbacks,
    signal?: AbortSignal,
    idempotencyKey?: string,
    csrfToken?: string,
): Promise<void> {
    const res = await apiFetch(`${convPath(workspaceId, conversationId)}/messages/stream`, {
        method: "POST",
        body: { content, idempotency_key: idempotencyKey || undefined },
        accept: "text/event-stream",
        csrf: csrfToken,
        signal,
        errorMessage: "Failed to start the response.",
    });
    if (!res.body) throw new Error("The server returned an empty stream.");

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    const parser = new SseParser();
    try {
        while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            for (const { event, data } of parser.push(decoder.decode(value, { stream: true }))) {
                if (event === "done") {
                    callbacks.onDone?.();
                    return;
                }
                let payload: Record<string, unknown>;
                try {
                    payload = JSON.parse(data) as Record<string, unknown>;
                } catch {
                    continue;
                }
                if (event === "token" && typeof payload.delta === "string") {
                    callbacks.onToken(payload.delta);
                } else if (event === "usage") {
                    callbacks.onUsage?.(payload as never);
                } else if (event === "error") {
                    callbacks.onError?.({
                        code: String(payload.code ?? "ERROR"),
                        message: String(payload.message ?? "The response failed."),
                    });
                }
            }
        }
        throw new Error("The connection closed before the response finished.");
    } catch (err) {
        if (signal?.aborted) return;
        throw err;
    } finally {
        reader.releaseLock();
    }
}
