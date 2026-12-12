/**
 * Draft pull request review and creation API client.
 */

import { api, seg } from "./api";

export interface DraftPRReviewSummary {
    task_id: string;
    task_goal: string;
    repository_id: string;
    repository_full_name: string;
    base_branch: string;
    proposed_branch: string;
    changed_files: string[];
    unified_diff: string;
    test_runs_passed: boolean;
    test_summary: string;
    approval_required: boolean;
    draft: boolean;
}

export interface CreateDraftPRRequest {
    task_id: string;
    repository_id: string;
    title: string;
    body: string;
    proposed_branch: string;
    base_branch?: string | null;
    plan_hash: string;
}

export interface DraftPRResponse {
    pr_id: number;
    pr_number: number;
    title: string;
    html_url: string;
    head_branch: string;
    base_branch: string;
    draft: boolean;
    state: string;
    repository_full_name: string;
    task_id: string;
    created_at: string;
    audit_id?: number | null;
    metadata: Record<string, unknown>;
}

function projPath(workspaceId: string, projectId: string, suffix: string): string {
    return `/workspaces/${seg(workspaceId)}/projects/${seg(projectId)}${suffix}`;
}

export function getPRReviewSummaryApi(
    workspaceId: string,
    projectId: string,
    taskId: string,
    repositoryId: string,
): Promise<DraftPRReviewSummary> {
    return api(projPath(workspaceId, projectId, "/pull-requests/review-summary"), {
        query: { task_id: taskId, repository_id: repositoryId },
        errorMessage: "Failed to load the pull request review.",
    });
}

export function createDraftPRApi(
    workspaceId: string,
    projectId: string,
    payload: CreateDraftPRRequest,
    csrfToken?: string,
): Promise<DraftPRResponse> {
    return api(projPath(workspaceId, projectId, "/pull-requests/create-draft"), {
        method: "POST",
        body: payload,
        csrf: csrfToken,
        errorMessage: "Failed to create the draft pull request.",
    });
}
