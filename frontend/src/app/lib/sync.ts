/**
 * Repository listing, sync and sync-job API client.
 */

import { api, seg } from "./api";
import type { ConnectedRepository } from "./connectors";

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

function repoPath(workspaceId: string, projectId: string, suffix = ""): string {
    return `/workspaces/${seg(workspaceId)}/projects/${seg(projectId)}/repositories${suffix}`;
}

/** Repositories linked to a project, with status and last successful sync. */
export function listProjectRepositoriesApi(
    workspaceId: string,
    projectId: string,
): Promise<ConnectedRepository[]> {
    return api(repoPath(workspaceId, projectId), { errorMessage: "Failed to load repositories." });
}

/** Queue a sync job for the worker (HTTP 202). `repositoryId` is Kontexa's id, not GitHub's. */
export function triggerRepoSyncApi(
    workspaceId: string,
    projectId: string,
    repositoryId: string,
    forceReindex: boolean,
    csrfToken?: string,
): Promise<SyncJobItem> {
    return api(repoPath(workspaceId, projectId, `/${seg(repositoryId)}/sync`), {
        method: "POST",
        body: { force_reindex: forceReindex },
        csrf: csrfToken,
        errorMessage: "Failed to queue the sync.",
    });
}

export function listRepoSyncJobsApi(
    workspaceId: string,
    projectId: string,
    repositoryId: string,
): Promise<SyncJobItem[]> {
    return api(repoPath(workspaceId, projectId, `/${seg(repositoryId)}/jobs`), {
        errorMessage: "Failed to load sync history.",
    });
}
