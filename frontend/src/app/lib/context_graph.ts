/**
 * Cross-source context graph API client.
 */

import { api, seg } from "./api";

export interface ContextNodeItem {
    id: string;
    workspace_id: string;
    project_id?: string | null;
    provider: string;
    node_type: string;
    source_id: string;
    title: string;
    summary?: string | null;
    url?: string | null;
    sync_cursor?: string | null;
    required_permission: string;
    metadata: Record<string, unknown>;
    created_at: string;
    updated_at: string;
}

export interface ContextEdgeItem {
    id: string;
    workspace_id: string;
    source_node_id: string;
    target_node_id: string;
    relation_type: string;
    confidence: number;
    explanation: string;
    metadata: Record<string, unknown>;
    created_at: string;
    target_node?: ContextNodeItem | null;
    source_node?: ContextNodeItem | null;
}

export interface ContextNodeWithRelations extends ContextNodeItem {
    outgoing_relations: ContextEdgeItem[];
    incoming_relations: ContextEdgeItem[];
}

export interface CrossSourceCitationItem {
    source_id: string;
    provider: string;
    node_type: string;
    title: string;
    url?: string | null;
    snippet: string;
    relation_to_query: string;
}

export interface CrossSourceQueryResponse {
    query: string;
    synthesized_answer: string;
    is_grounded: boolean;
    sources_cited: CrossSourceCitationItem[];
    correlated_graph: ContextEdgeItem[];
}

function graphPath(workspaceId: string, suffix: string): string {
    return `/workspaces/${seg(workspaceId)}/context-graph${suffix}`;
}

export function listContextNodesApi(
    workspaceId: string,
    params?: { projectId?: string; nodeType?: string; provider?: string },
): Promise<ContextNodeItem[]> {
    return api(graphPath(workspaceId, "/nodes"), {
        query: {
            project_id: params?.projectId,
            node_type: params?.nodeType,
            provider: params?.provider,
        },
        errorMessage: "Failed to load context graph nodes.",
    });
}

export function getContextNodeDetailApi(
    workspaceId: string,
    nodeId: string,
): Promise<ContextNodeWithRelations> {
    return api(graphPath(workspaceId, `/nodes/${seg(nodeId)}`), {
        errorMessage: "Failed to load node details.",
    });
}

export function syncLinearAndGitHubApi(
    workspaceId: string,
    projectId: string,
    csrfToken?: string,
): Promise<{ nodes_synced: number; edges_created: number; status: string }> {
    return api(graphPath(workspaceId, "/sync-linear-github"), {
        method: "POST",
        query: { project_id: projectId },
        csrf: csrfToken,
        errorMessage: "Failed to sync Linear and GitHub context.",
    });
}

export function queryCrossSourceContextApi(
    workspaceId: string,
    query: string,
    csrfToken?: string,
    projectId?: string,
): Promise<CrossSourceQueryResponse> {
    return api(graphPath(workspaceId, "/query"), {
        method: "POST",
        body: { query, project_id: projectId || null, limit: 10 },
        csrf: csrfToken,
        errorMessage: "Context query failed.",
    });
}
