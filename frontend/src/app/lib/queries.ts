/**
 * The cached reads, one place for each key and its loader. Pages read them with useQuery,
 * the navigation warms them on hover, and writes update or invalidate them by key.
 */

import { listConnectorsApi } from "@/app/lib/connectors";
import { listConversationsApi, listMessagesApi } from "@/app/lib/conversations";
import { listDocumentChunksApi, listDocumentsApi } from "@/app/lib/knowledge";
import { prefetchQuery } from "@/app/lib/query-cache";
import { listProjectRepositoriesApi } from "@/app/lib/sync";
import type { QueryDescriptor } from "@/app/lib/use-query";
import { listMembersApi } from "@/app/lib/workspaces";

export const queryKeys = {
    conversations: (workspaceId: string) => ["conversations", workspaceId] as const,
    messages: (workspaceId: string, conversationId: string) => ["messages", workspaceId, conversationId] as const,
    documents: (workspaceId: string, projectId: string) => ["documents", workspaceId, projectId] as const,
    chunks: (workspaceId: string, projectId: string, documentId: string) =>
        ["chunks", workspaceId, projectId, documentId] as const,
    connectors: (workspaceId: string) => ["connectors", workspaceId] as const,
    repositories: (workspaceId: string, projectId: string) => ["repositories", workspaceId, projectId] as const,
    members: (workspaceId: string) => ["members", workspaceId] as const,
};

export const queries = {
    conversations: (workspaceId: string) => ({
        key: queryKeys.conversations(workspaceId),
        fetch: () => listConversationsApi(workspaceId),
    }),
    messages: (workspaceId: string, conversationId: string) => ({
        key: queryKeys.messages(workspaceId, conversationId),
        fetch: () => listMessagesApi(workspaceId, conversationId),
    }),
    documents: (workspaceId: string, projectId: string) => ({
        key: queryKeys.documents(workspaceId, projectId),
        fetch: () => listDocumentsApi(workspaceId, projectId),
    }),
    chunks: (workspaceId: string, projectId: string, documentId: string) => ({
        key: queryKeys.chunks(workspaceId, projectId, documentId),
        fetch: () => listDocumentChunksApi(workspaceId, projectId, documentId),
    }),
    connectors: (workspaceId: string) => ({
        key: queryKeys.connectors(workspaceId),
        fetch: () => listConnectorsApi(workspaceId),
    }),
    repositories: (workspaceId: string, projectId: string) => ({
        key: queryKeys.repositories(workspaceId, projectId),
        fetch: () => listProjectRepositoriesApi(workspaceId, projectId),
    }),
    members: (workspaceId: string) => ({
        key: queryKeys.members(workspaceId),
        fetch: () => listMembersApi(workspaceId),
    }),
} satisfies Record<string, (...ids: string[]) => QueryDescriptor<unknown>>;

/** Warm the main list of a page before the user opens it (navigation hover or focus). */
export function prefetchPage(href: string, workspaceId: string | null, projectId: string | null): void {
    if (!workspaceId) return;
    const warm = (q: QueryDescriptor<unknown>) => prefetchQuery(q.key, q.fetch);
    if (href === "/chat") warm(queries.conversations(workspaceId));
    else if (href === "/knowledge" && projectId) warm(queries.documents(workspaceId, projectId));
    else if (href === "/connectors") warm(queries.connectors(workspaceId));
    else if (href === "/settings") warm(queries.members(workspaceId));
}
