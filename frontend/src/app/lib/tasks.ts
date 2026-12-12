/**
 * Agent task planning, approval and status API client.
 */

import { api, seg } from "./api";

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

function projPath(workspaceId: string, projectId: string, suffix: string): string {
    return `/workspaces/${seg(workspaceId)}/projects/${seg(projectId)}${suffix}`;
}

export function planTaskApi(
    workspaceId: string,
    projectId: string,
    payload: AgentTaskCreateRequest,
    csrfToken?: string,
): Promise<AgentTaskResponse> {
    return api(projPath(workspaceId, projectId, "/tasks/plan"), {
        method: "POST",
        body: payload,
        csrf: csrfToken,
        errorMessage: "Failed to plan the task.",
    });
}

export function approveAndExecuteTaskApi(
    workspaceId: string,
    projectId: string,
    taskId: string,
    payload: AgentTaskApproveRequest,
    csrfToken?: string,
): Promise<AgentTaskResponse> {
    return api(projPath(workspaceId, projectId, `/tasks/${seg(taskId)}/approve`), {
        method: "POST",
        body: payload,
        csrf: csrfToken,
        errorMessage: "Failed to approve the task.",
    });
}

export function getTaskApi(
    workspaceId: string,
    projectId: string,
    taskId: string,
): Promise<AgentTaskResponse> {
    return api(projPath(workspaceId, projectId, `/tasks/${seg(taskId)}`), {
        errorMessage: "Failed to load the task.",
    });
}

export function listTasksApi(workspaceId: string, projectId: string): Promise<AgentTaskResponse[]> {
    return api(projPath(workspaceId, projectId, "/tasks"), {
        errorMessage: "Failed to load tasks.",
    });
}
