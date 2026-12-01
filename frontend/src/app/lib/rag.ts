/**
 * Client API utilities for RAG hybrid retrieval and grounded Q&A.
 */

export interface ChunkCitation {
    document_id: string;
    document_title: string;
    chunk_index: number;
    similarity_score: number;
    snippet: string;
    metadata: Record<string, unknown>;
}

export interface RetrievalDiagnostics {
    query: string;
    vector_hits: number;
    lexical_hits: number;
    merged_hits: number;
    applied_cutoff_score: number;
    context_tokens_used: number;
    is_grounded: boolean;
}

export interface RAGQueryRequest {
    query: string;
    top_k?: number;
    min_score?: number;
    max_context_chars?: number;
    include_diagnostics?: boolean;
}

export interface RAGRetrievalResponse {
    query: string;
    citations: ChunkCitation[];
    diagnostics: RetrievalDiagnostics;
}

export interface RAGAnswerResponse {
    query: string;
    answer: string;
    citations: ChunkCitation[];
    diagnostics: RetrievalDiagnostics;
}

const API_PREFIX = "/api/v1";

/**
 * Perform standalone semantic retrieval of ranked chunk citations.
 */
export async function retrieveSourcesApi(
    workspaceId: string,
    projectId: string,
    payload: RAGQueryRequest,
    csrfToken?: string,
): Promise<RAGRetrievalResponse> {
    const headers: Record<string, string> = {
        "Content-Type": "application/json",
    };
    if (csrfToken) {
        headers["X-CSRF-Token"] = csrfToken;
    }

    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/rag/retrieve`,
        {
            method: "POST",
            headers,
            credentials: "include",
            body: JSON.stringify(payload),
        },
    );

    if (!res.ok) {
        const errorData = await res.json().catch(() => ({}));
        throw new Error(
            errorData.detail?.message ||
                errorData.detail ||
                "Failed to retrieve sources.",
        );
    }

    return res.json();
}

/**
 * Generate a grounded answer based strictly on retrievable project knowledge.
 */
export async function queryRAGApi(
    workspaceId: string,
    projectId: string,
    payload: RAGQueryRequest,
    csrfToken?: string,
): Promise<RAGAnswerResponse> {
    const headers: Record<string, string> = {
        "Content-Type": "application/json",
    };
    if (csrfToken) {
        headers["X-CSRF-Token"] = csrfToken;
    }

    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/rag/query`,
        {
            method: "POST",
            headers,
            credentials: "include",
            body: JSON.stringify(payload),
        },
    );

    if (!res.ok) {
        const errorData = await res.json().catch(() => ({}));
        throw new Error(
            errorData.detail?.message ||
                errorData.detail ||
                "Failed to generate grounded answer.",
        );
    }

    return res.json();
}
