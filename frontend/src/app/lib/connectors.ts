/**
 * Connector (GitHub, Linear) OAuth and repository linking API client.
 */

import { api, seg } from "./api";

export interface ConnectorSummary {
    provider: string;
    name: string;
    capabilities: string[];
    is_connected: boolean;
    connection_id: string | null;
    created_at: string | null;
    metadata: {
        account_login?: string;
        connected_scopes?: string[];
    };
}

export interface OAuthInitResponse {
    authorization_url: string;
    state: string;
    provider: string;
}

export interface DiscoveredRepository {
    remote_id: string;
    name: string;
    full_name: string;
    default_branch: string;
    clone_url: string | null;
    private: boolean;
    description: string | null;
    is_linked: boolean;
    linked_project_id: string | null;
}

export interface ConnectedRepository {
    id: string;
    workspace_id: string;
    project_id: string;
    integration_id: string | null;
    remote_id: string;
    name: string;
    full_name: string;
    default_branch: string;
    clone_url: string | null;
    status: string;
    last_synced_at: string | null;
    created_at: string;
}

function connPath(workspaceId: string, suffix = ""): string {
    return `/workspaces/${seg(workspaceId)}/connectors${suffix}`;
}

export function listConnectorsApi(workspaceId: string): Promise<ConnectorSummary[]> {
    return api(connPath(workspaceId), { errorMessage: "Failed to load connections." });
}

export function initConnectorOAuthApi(
    workspaceId: string,
    provider: string,
    csrfToken?: string,
): Promise<OAuthInitResponse> {
    return api(connPath(workspaceId, `/${seg(provider)}/oauth/init`), {
        method: "POST",
        csrf: csrfToken,
        errorMessage: "Failed to start the connection.",
    });
}

export function disconnectConnectorApi(
    workspaceId: string,
    provider: string,
    csrfToken?: string,
): Promise<void> {
    return api(connPath(workspaceId, `/${seg(provider)}`), {
        method: "DELETE",
        csrf: csrfToken,
        errorMessage: "Failed to disconnect.",
    });
}

export function listRemoteRepositoriesApi(
    workspaceId: string,
    provider: string,
): Promise<DiscoveredRepository[]> {
    return api(connPath(workspaceId, `/${seg(provider)}/repositories`), {
        errorMessage: "Failed to load repositories from the provider.",
    });
}

export function linkRepositoriesApi(
    workspaceId: string,
    provider: string,
    projectId: string,
    repositories: DiscoveredRepository[],
    csrfToken?: string,
): Promise<ConnectedRepository[]> {
    return api(connPath(workspaceId, `/${seg(provider)}/repositories/link`), {
        method: "POST",
        body: { project_id: projectId, repositories },
        csrf: csrfToken,
        errorMessage: "Failed to link repositories.",
    });
}

/** sessionStorage key holding the workspace a connector OAuth flow was started from. */
export const CONNECTOR_WORKSPACE_KEY = "kontexa_connector_ws";

export function completeConnectorOAuthApi(
    workspaceId: string,
    provider: string,
    code: string,
    state: string,
    csrfToken?: string,
): Promise<{ status: string }> {
    return api(connPath(workspaceId, `/${seg(provider)}/oauth/callback`), {
        method: "POST",
        body: { code, state },
        csrf: csrfToken,
        errorMessage: "Failed to complete the connection.",
    });
}
