/**
 * Client API utilities for Code Intelligence, symbol search, and repository Q&A.
 */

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

const API_PREFIX = "/api/v1";

/**
 * Perform semantic and symbol-filtered code search.
 */
export async function searchCodebaseApi(
    workspaceId: string,
    projectId: string,
    payload: CodeSearchRequest,
    csrfToken?: string,
): Promise<CodeSearchResponse> {
    const headers: Record<string, string> = {
        "Content-Type": "application/json",
    };
    if (csrfToken) {
        headers["X-CSRF-Token"] = csrfToken;
    }

    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/code/search`,
        {
            method: "POST",
            headers,
            credentials: "include",
            body: JSON.stringify(payload),
        },
    );

    if (!res.ok) {
        const errorBody = await res.json().catch(() => ({}));
        throw new Error(
            errorBody.detail || `Code search failed: ${res.statusText}`,
        );
    }

    return res.json();
}

/**
 * Ask a commit-grounded codebase question with exact line citations.
 */
export async function askCodebaseQuestionApi(
    workspaceId: string,
    projectId: string,
    payload: CodeQuestionRequest,
    csrfToken?: string,
): Promise<CodeAnswerResponse> {
    const headers: Record<string, string> = {
        "Content-Type": "application/json",
    };
    if (csrfToken) {
        headers["X-CSRF-Token"] = csrfToken;
    }

    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/code/query`,
        {
            method: "POST",
            headers,
            credentials: "include",
            body: JSON.stringify(payload),
        },
    );

    if (!res.ok) {
        const errorBody = await res.json().catch(() => ({}));
        throw new Error(
            errorBody.detail || `Codebase query failed: ${res.statusText}`,
        );
    }

    return res.json();
}
