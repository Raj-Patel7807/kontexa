/**
 * Client API utilities for Sprint 20 Agent Task Planning and Isolated Execution.
 */

import { CodeCitation } from "./code";

export type TaskStatus =
    | "planned"
    | "approved"
    | "executing"
    | "repairing"
    | "verifying"
    | "completed"
    | "failed"
    | "cancelled";

export interface PlannedStep {
    step_number: number;
    title: string;
    description: string;
    target_files: string[];
    risk_level: string;
}

export interface TaskPlan {
    task_id: string;
    task_goal: string;
    plan_hash: string;
    context_citations: CodeCitation[];
    steps: PlannedStep[];
    proposed_files_to_modify: string[];
    test_command: string;
    max_repair_attempts: number;
    safety_notes: string;
}

export interface TestRunOutcome {
    attempt_number: number;
    command: string;
    exit_code: number;
    passed: boolean;
    stdout: string;
    stderr: string;
    duration_ms: number;
}

export interface GeneratedPatch {
    file_path: string;
    patch_diff: string;
    base_commit?: string | null;
}

export interface AgentTaskResponse {
    id: string;
    workspace_id: string;
    project_id: string;
    user_id: string;
    task_goal: string;
    status: TaskStatus;
    plan: TaskPlan;
    approval_id?: string | null;
    patches: GeneratedPatch[];
    test_runs: TestRunOutcome[];
    repair_attempts_used: number;
    independent_verification_passed: boolean;
    summary?: string | null;
    created_at: string;
    updated_at: string;
    is_ready_for_pr: boolean;
}

export interface AgentTaskCreateRequest {
    task_goal: string;
    repository_id?: string | null;
    test_command?: string;
    relevant_files?: string[];
}

export interface AgentTaskApproveRequest {
    plan_hash: string;
    max_repair_attempts?: number;
}

const API_PREFIX = "/api/v1";

export async function planTaskApi(
    workspaceId: string,
    projectId: string,
    payload: AgentTaskCreateRequest,
    csrfToken?: string,
): Promise<AgentTaskResponse> {
    const headers: Record<string, string> = {
        "Content-Type": "application/json",
    };
    if (csrfToken) headers["X-CSRF-Token"] = csrfToken;

    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/tasks/plan`,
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
            errorBody.detail || `Task planning failed: ${res.statusText}`,
        );
    }

    return res.json();
}

export async function approveAndExecuteTaskApi(
    workspaceId: string,
    projectId: string,
    taskId: string,
    payload: AgentTaskApproveRequest,
    csrfToken?: string,
): Promise<AgentTaskResponse> {
    const headers: Record<string, string> = {
        "Content-Type": "application/json",
    };
    if (csrfToken) headers["X-CSRF-Token"] = csrfToken;

    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/tasks/${taskId}/approve`,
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
            errorBody.detail || `Task execution failed: ${res.statusText}`,
        );
    }

    return res.json();
}

export async function getTaskApi(
    workspaceId: string,
    projectId: string,
    taskId: string,
): Promise<AgentTaskResponse> {
    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/tasks/${taskId}`,
        {
            method: "GET",
            credentials: "include",
        },
    );

    if (!res.ok) {
        const errorBody = await res.json().catch(() => ({}));
        throw new Error(
            errorBody.detail || `Failed to fetch task: ${res.statusText}`,
        );
    }

    return res.json();
}

export async function listTasksApi(
    workspaceId: string,
    projectId: string,
): Promise<AgentTaskResponse[]> {
    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/tasks`,
        {
            method: "GET",
            credentials: "include",
        },
    );

    if (!res.ok) {
        const errorBody = await res.json().catch(() => ({}));
        throw new Error(
            errorBody.detail || `Failed to list tasks: ${res.statusText}`,
        );
    }

    return res.json();
}
