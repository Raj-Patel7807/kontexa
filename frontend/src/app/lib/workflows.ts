/**
 * Client API utilities for Sprint 18 Developer Intelligence Workflows.
 */

import { CodeCitation } from "./code";

export type WorkflowType =
    | "explain_code"
    | "explain_architecture"
    | "investigate_bug"
    | "suggest_tests"
    | "review_diff";

export type ConfidenceLevel = "high" | "medium" | "low" | "uncertain";

export interface StaticAnalysisFinding {
    tool_name: string;
    rule_or_check: string;
    severity: "info" | "warning" | "error";
    file_path?: string | null;
    line_number?: number | null;
    message: string;
}

export interface WorkflowResultResponse {
    workflow_type: WorkflowType;
    summary: string;
    detailed_analysis: string;
    verified_evidence: string[];
    hypotheses: string[];
    citations: CodeCitation[];
    static_findings: StaticAnalysisFinding[];
    confidence: ConfidenceLevel;
    uncertainty_notes?: string | null;
    metadata: Record<string, unknown>;
}

export interface ExplainCodeRequest {
    code_snippet: string;
    file_path?: string | null;
    line_start?: number | null;
    line_end?: number | null;
    repository_id?: string | null;
}

export interface ExplainArchitectureRequest {
    subsystem_or_topic: string;
    repository_id?: string | null;
    depth?: "high_level" | "standard" | "in_depth";
}

export interface InvestigateBugRequest {
    error_message_or_trace: string;
    observed_behavior: string;
    relevant_files?: string[];
    repository_id?: string | null;
}

export interface SuggestTestsRequest {
    target_file_or_symbol: string;
    source_code?: string | null;
    framework?: string | null;
    repository_id?: string | null;
}

export interface ReviewDiffRequest {
    diff_content: string;
    commit_or_pr_title?: string | null;
    repository_id?: string | null;
}

const API_PREFIX = "/api/v1";

async function postWorkflowApi<TReq, TRes>(
    workspaceId: string,
    projectId: string,
    endpoint: string,
    payload: TReq,
    csrfToken?: string,
): Promise<TRes> {
    const headers: Record<string, string> = {
        "Content-Type": "application/json",
    };
    if (csrfToken) {
        headers["X-CSRF-Token"] = csrfToken;
    }

    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/workflows/${endpoint}`,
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
            errorBody.detail || `Workflow request failed: ${res.statusText}`,
        );
    }

    return res.json();
}

export async function explainCodeWorkflowApi(
    workspaceId: string,
    projectId: string,
    payload: ExplainCodeRequest,
    csrfToken?: string,
): Promise<WorkflowResultResponse> {
    return postWorkflowApi(
        workspaceId,
        projectId,
        "explain-code",
        payload,
        csrfToken,
    );
}

export async function explainArchitectureWorkflowApi(
    workspaceId: string,
    projectId: string,
    payload: ExplainArchitectureRequest,
    csrfToken?: string,
): Promise<WorkflowResultResponse> {
    return postWorkflowApi(
        workspaceId,
        projectId,
        "explain-architecture",
        payload,
        csrfToken,
    );
}

export async function investigateBugWorkflowApi(
    workspaceId: string,
    projectId: string,
    payload: InvestigateBugRequest,
    csrfToken?: string,
): Promise<WorkflowResultResponse> {
    return postWorkflowApi(
        workspaceId,
        projectId,
        "investigate-bug",
        payload,
        csrfToken,
    );
}

export async function suggestTestsWorkflowApi(
    workspaceId: string,
    projectId: string,
    payload: SuggestTestsRequest,
    csrfToken?: string,
): Promise<WorkflowResultResponse> {
    return postWorkflowApi(
        workspaceId,
        projectId,
        "suggest-tests",
        payload,
        csrfToken,
    );
}

export async function reviewDiffWorkflowApi(
    workspaceId: string,
    projectId: string,
    payload: ReviewDiffRequest,
    csrfToken?: string,
): Promise<WorkflowResultResponse> {
    return postWorkflowApi(
        workspaceId,
        projectId,
        "review-diff",
        payload,
        csrfToken,
    );
}
