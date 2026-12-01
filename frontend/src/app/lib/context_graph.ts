/**
 * Client API utilities for Sprint 22 Cross-Tool Context Graph & Multi-Source Intelligence.
 */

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

const API_PREFIX = "/api/v1";

export async function listContextNodesApi(
    workspaceId: string,
    params?: { projectId?: string; nodeType?: string; provider?: string },
): Promise<ContextNodeItem[]> {
    const searchParams = new URLSearchParams();
    if (params?.projectId) searchParams.set("project_id", params.projectId);
    if (params?.nodeType) searchParams.set("node_type", params.nodeType);
    if (params?.provider) searchParams.set("provider", params.provider);

    const queryStr = searchParams.toString();
    const url = `${API_PREFIX}/workspaces/${workspaceId}/context-graph/nodes${queryStr ? `?${queryStr}` : ""}`;
    const res = await fetch(url, {
        method: "GET",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
    });
    if (!res.ok) {
        throw new Error("Failed to list context graph nodes.");
    }
    return res.json();
}

export async function getContextNodeDetailApi(
    workspaceId: string,
    nodeId: string,
): Promise<ContextNodeWithRelations> {
    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/context-graph/nodes/${nodeId}`,
        {
            method: "GET",
            headers: { "Content-Type": "application/json" },
            credentials: "include",
        },
    );
    if (!res.ok) {
        throw new Error("Failed to get context node details.");
    }
    return res.json();
}

export async function syncLinearAndGitHubApi(
    workspaceId: string,
    projectId: string,
    csrfToken: string,
): Promise<{ nodes_synced: number; edges_created: number; status: string }> {
    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/context-graph/sync-linear-github?project_id=${projectId}`,
        {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": csrfToken,
            },
            credentials: "include",
        },
    );
    if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(
            data.detail?.message ||
                data.detail ||
                "Failed to sync Linear & GitHub.",
        );
    }
    return res.json();
}

export async function queryCrossSourceContextApi(
    workspaceId: string,
    query: string,
    csrfToken: string,
    projectId?: string,
): Promise<CrossSourceQueryResponse> {
    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/context-graph/query`,
        {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": csrfToken,
            },
            credentials: "include",
            body: JSON.stringify({
                query,
                project_id: projectId || null,
                limit: 10,
            }),
        },
    );
    if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(
            data.detail?.message ||
                data.detail ||
                "Failed to query cross-source context.",
        );
    }
    return res.json();
}
