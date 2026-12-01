/**
 * Client API utilities for Sprint 21 GitHub Branch and Draft Pull Request Workflow.
 */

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

const API_PREFIX = "/api/v1";

export async function getPRReviewSummaryApi(
    workspaceId: string,
    projectId: string,
    taskId: string,
    repositoryId: string,
): Promise<DraftPRReviewSummary> {
    const url = `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/pull-requests/review-summary?task_id=${taskId}&repository_id=${repositoryId}`;
    const res = await fetch(url, {
        method: "GET",
        credentials: "include",
    });

    if (!res.ok) {
        const errorBody = await res.json().catch(() => ({}));
        throw new Error(
            errorBody.detail ||
                `Failed to fetch PR review summary: ${res.statusText}`,
        );
    }

    return res.json();
}

export async function createDraftPRApi(
    workspaceId: string,
    projectId: string,
    payload: CreateDraftPRRequest,
    csrfToken?: string,
): Promise<DraftPRResponse> {
    const headers: Record<string, string> = {
        "Content-Type": "application/json",
    };
    if (csrfToken) headers["X-CSRF-Token"] = csrfToken;

    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/pull-requests/create-draft`,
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
            errorBody.detail || `Failed to create draft PR: ${res.statusText}`,
        );
    }

    return res.json();
}
