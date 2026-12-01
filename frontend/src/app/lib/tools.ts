/**
 * Client API utilities for Sprint 19 Tool Registry, Execution, and Human Approvals.
 */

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

const API_PREFIX = "/api/v1";

export async function listToolsApi(
    workspaceId: string,
    projectId: string,
): Promise<ToolDefinition[]> {
    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/tools`,
        {
            method: "GET",
            credentials: "include",
        },
    );

    if (!res.ok) {
        const errorBody = await res.json().catch(() => ({}));
        throw new Error(
            errorBody.detail || `Failed to fetch tools: ${res.statusText}`,
        );
    }

    return res.json();
}

export async function executeToolApi(
    workspaceId: string,
    projectId: string,
    payload: ToolExecutionRequest,
    csrfToken?: string,
): Promise<ToolExecutionResponse> {
    const headers: Record<string, string> = {
        "Content-Type": "application/json",
    };
    if (csrfToken) headers["X-CSRF-Token"] = csrfToken;

    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/tools/execute`,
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
            errorBody.detail || `Tool execution failed: ${res.statusText}`,
        );
    }

    return res.json();
}

export async function requestApprovalApi(
    workspaceId: string,
    projectId: string,
    payload: ApprovalRequestCreate,
    csrfToken?: string,
): Promise<ApprovalResponse> {
    const headers: Record<string, string> = {
        "Content-Type": "application/json",
    };
    if (csrfToken) headers["X-CSRF-Token"] = csrfToken;

    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/tools/approvals`,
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
            errorBody.detail || `Approval request failed: ${res.statusText}`,
        );
    }

    return res.json();
}

export async function listApprovalsApi(
    workspaceId: string,
    projectId: string,
    status?: string,
): Promise<ApprovalResponse[]> {
    const url = status
        ? `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/tools/approvals?status=${status}`
        : `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/tools/approvals`;

    const res = await fetch(url, {
        method: "GET",
        credentials: "include",
    });

    if (!res.ok) {
        const errorBody = await res.json().catch(() => ({}));
        throw new Error(
            errorBody.detail || `Failed to list approvals: ${res.statusText}`,
        );
    }

    return res.json();
}

export async function decideApprovalApi(
    workspaceId: string,
    projectId: string,
    approvalId: string,
    payload: ApprovalDecisionRequest,
    csrfToken?: string,
): Promise<ApprovalResponse> {
    const headers: Record<string, string> = {
        "Content-Type": "application/json",
    };
    if (csrfToken) headers["X-CSRF-Token"] = csrfToken;

    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/tools/approvals/${approvalId}/decision`,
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
            errorBody.detail || `Approval decision failed: ${res.statusText}`,
        );
    }

    return res.json();
}
