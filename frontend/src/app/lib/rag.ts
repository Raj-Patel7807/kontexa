/**
 * Retrieval and grounded question answering over project knowledge.
 */

import { api, seg } from "./api";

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

function ragPath(workspaceId: string, projectId: string, action: string): string {
    return `/workspaces/${seg(workspaceId)}/projects/${seg(projectId)}/rag/${action}`;
}

export function retrieveSourcesApi(
    workspaceId: string,
    projectId: string,
    payload: RAGQueryRequest,
    csrfToken?: string,
): Promise<RAGRetrievalResponse> {
    return api(ragPath(workspaceId, projectId, "retrieve"), {
        method: "POST",
        body: payload,
        csrf: csrfToken,
        errorMessage: "Failed to search sources.",
    });
}

export function queryRAGApi(
    workspaceId: string,
    projectId: string,
    payload: RAGQueryRequest,
    csrfToken?: string,
): Promise<RAGAnswerResponse> {
    return api(ragPath(workspaceId, projectId, "query"), {
        method: "POST",
        body: payload,
        csrf: csrfToken,
        errorMessage: "Failed to answer from your documents.",
    });
}
