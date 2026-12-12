/**
 * Tool registry, execution and approval API client.
 */

import { api, seg } from "./api";

export type ToolRiskTier =
    "read_only" | "low_risk" | "write_approval_required" | "critical";
export type ToolActionType = "read" | "write";
export type ApprovalStatus = "pending" | "approved" | "rejected" | "expired";

export interface ToolDefinition {
    name: string;
    description: string;
    action_type: ToolActionType;
    risk_tier: ToolRiskTier;
    parameters_schema: Record<string, unknown>;
    timeout_seconds: number;
    requires_approval: boolean;
}

export interface ToolExecutionRequest {
    tool_name: string;
    arguments?: Record<string, unknown>;
    approval_id?: string | null;
}

export interface ToolExecutionResponse {
    run_id: string;
    tool_name: string;
    status: "completed" | "failed" | "approval_required";
    output?: unknown;
    error?: string | null;
    requires_approval: boolean;
    approval_id?: string | null;
    plan_hash?: string | null;
    execution_time_ms: number;
}

export interface ApprovalRequestCreate {
    tool_name: string;
    action_summary: string;
    action_payload: Record<string, unknown>;
    expires_in_minutes?: number;
}

export interface ApprovalDecisionRequest {
    decision: "approved" | "rejected";
    decision_reason?: string | null;
}

export interface ApprovalResponse {
    id: string;
    workspace_id: string;
    project_id: string;
    agent_run_id?: string | null;
    requested_by_user_id?: string | null;
    approved_by_user_id?: string | null;
    tool_name: string;
    action_summary: string;
    action_payload: Record<string, unknown>;
    plan_hash: string;
    status: ApprovalStatus;
    decision_reason?: string | null;
    expires_at: string;
    created_at: string;
    is_expired: boolean;
}

function projPath(workspaceId: string, projectId: string, suffix: string): string {
    return `/workspaces/${seg(workspaceId)}/projects/${seg(projectId)}${suffix}`;
}

export function listToolsApi(workspaceId: string, projectId: string): Promise<ToolDefinition[]> {
    return api(projPath(workspaceId, projectId, "/tools"), { errorMessage: "Failed to load tools." });
}

export function executeToolApi(
    workspaceId: string,
    projectId: string,
    payload: ToolExecutionRequest,
    csrfToken?: string,
): Promise<ToolExecutionResponse> {
    return api(projPath(workspaceId, projectId, "/tools/execute"), {
        method: "POST",
        body: payload,
        csrf: csrfToken,
        errorMessage: "Tool execution failed.",
    });
}

export function requestApprovalApi(
    workspaceId: string,
    projectId: string,
    payload: ApprovalRequestCreate,
    csrfToken?: string,
): Promise<ApprovalResponse> {
    return api(projPath(workspaceId, projectId, "/tools/approvals"), {
        method: "POST",
        body: payload,
        csrf: csrfToken,
        errorMessage: "Failed to request approval.",
    });
}

export function listApprovalsApi(
    workspaceId: string,
    projectId: string,
    status?: string,
): Promise<ApprovalResponse[]> {
    return api(projPath(workspaceId, projectId, "/tools/approvals"), {
        query: { status },
        errorMessage: "Failed to load approvals.",
    });
}

export function decideApprovalApi(
    workspaceId: string,
    projectId: string,
    approvalId: string,
    payload: ApprovalDecisionRequest,
    csrfToken?: string,
): Promise<ApprovalResponse> {
    return api(projPath(workspaceId, projectId, `/tools/approvals/${seg(approvalId)}/decision`), {
        method: "POST",
        body: payload,
        csrf: csrfToken,
        errorMessage: "Failed to record the decision.",
    });
}
