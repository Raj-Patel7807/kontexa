/**
 * Client API utilities for repository synchronization and sync job monitoring.
 */

export interface SyncJobItem {
    id: string;
    workspace_id: string;
    project_id: string | null;
    job_type: string;
    status: string;
    trigger: string;
    started_at: string | null;
    ended_at: string | null;
    records_processed: number;
    error_message: string | null;
    metadata: Record<string, unknown>;
    created_at: string;
}

const API_PREFIX = "/api/v1";

/**
 * Trigger repository synchronization or incremental indexing.
 */
export async function triggerRepoSyncApi(
    workspaceId: string,
    projectId: string,
    repositoryId: string,
    forceReindex: boolean,
    csrfToken: string,
): Promise<SyncJobItem> {
    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/repositories/${repositoryId}/sync`,
        {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": csrfToken,
            },
            credentials: "include",
            body: JSON.stringify({ force_reindex: forceReindex }),
        },
    );

    if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(
            data.detail?.message ||
                data.detail ||
                "Failed to trigger sync job.",
        );
    }
    return res.json();
}

/**
 * Fetch synchronization job history for a repository.
 */
export async function listRepoSyncJobsApi(
    workspaceId: string,
    projectId: string,
    repositoryId: string,
): Promise<SyncJobItem[]> {
    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/projects/${projectId}/repositories/${repositoryId}/jobs`,
        {
            method: "GET",
            headers: { "Content-Type": "application/json" },
            credentials: "include",
        },
    );

    if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(
            data.detail?.message ||
                data.detail ||
                "Failed to fetch sync job history.",
        );
    }
    return res.json();
}
