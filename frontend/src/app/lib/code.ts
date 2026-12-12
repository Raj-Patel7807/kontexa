/**
 * Code search and code question answering API client.
 */

import { api, seg } from "./api";

export interface CodeCitation {
    file_path: string;
    line_start: number;
    line_end: number;
    commit_sha?: string | null;
    symbols: string[];
    language?: string | null;
    similarity_score: number;
    code_snippet: string;
}

export interface CodeSearchRequest {
    query: string;
    symbol_name?: string | null;
    file_pattern?: string | null;
    top_k?: number;
    min_score?: number;
}

export interface CodeSearchResponse {
    query: string;
    symbol_filter?: string | null;
    file_pattern?: string | null;
    citations: CodeCitation[];
    total_results: number;
}

export interface CodeQuestionRequest {
    question: string;
    top_k?: number;
}

export interface CodeAnswerResponse {
    question: string;
    answer: string;
    citations: CodeCitation[];
    grounded: boolean;
}

function projPath(workspaceId: string, projectId: string, suffix: string): string {
    return `/workspaces/${seg(workspaceId)}/projects/${seg(projectId)}${suffix}`;
}

export function searchCodebaseApi(
    workspaceId: string,
    projectId: string,
    payload: CodeSearchRequest,
    csrfToken?: string,
): Promise<CodeSearchResponse> {
    return api(projPath(workspaceId, projectId, "/code/search"), {
        method: "POST",
        body: payload,
        csrf: csrfToken,
        errorMessage: "Code search failed.",
    });
}

export function askCodebaseQuestionApi(
    workspaceId: string,
    projectId: string,
    payload: CodeQuestionRequest,
    csrfToken?: string,
): Promise<CodeAnswerResponse> {
    return api(projPath(workspaceId, projectId, "/code/query"), {
        method: "POST",
        body: payload,
        csrf: csrfToken,
        errorMessage: "Code question failed.",
    });
}
