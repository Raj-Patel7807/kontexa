/**
 * Developer workflow (explain, investigate, review) API client.
 */

import { api, seg } from "./api";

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

function postWorkflow<T>(
    workspaceId: string,
    projectId: string,
    endpoint: string,
    payload: T,
    csrfToken?: string,
): Promise<WorkflowResultResponse> {
    return api(`/workspaces/${seg(workspaceId)}/projects/${seg(projectId)}/workflows/${endpoint}`, {
        method: "POST",
        body: payload,
        csrf: csrfToken,
        errorMessage: "Workflow request failed.",
    });
}

export function explainCodeWorkflowApi(
    workspaceId: string,
    projectId: string,
    payload: ExplainCodeRequest,
    csrfToken?: string,
): Promise<WorkflowResultResponse> {
    return postWorkflow(workspaceId, projectId, "explain-code", payload, csrfToken);
}

export function explainArchitectureWorkflowApi(
    workspaceId: string,
    projectId: string,
    payload: ExplainArchitectureRequest,
    csrfToken?: string,
): Promise<WorkflowResultResponse> {
    return postWorkflow(workspaceId, projectId, "explain-architecture", payload, csrfToken);
}

export function investigateBugWorkflowApi(
    workspaceId: string,
    projectId: string,
    payload: InvestigateBugRequest,
    csrfToken?: string,
): Promise<WorkflowResultResponse> {
    return postWorkflow(workspaceId, projectId, "investigate-bug", payload, csrfToken);
}

export function suggestTestsWorkflowApi(
    workspaceId: string,
    projectId: string,
    payload: SuggestTestsRequest,
    csrfToken?: string,
): Promise<WorkflowResultResponse> {
    return postWorkflow(workspaceId, projectId, "suggest-tests", payload, csrfToken);
}

export function reviewDiffWorkflowApi(
    workspaceId: string,
    projectId: string,
    payload: ReviewDiffRequest,
    csrfToken?: string,
): Promise<WorkflowResultResponse> {
    return postWorkflow(workspaceId, projectId, "review-diff", payload, csrfToken);
}
