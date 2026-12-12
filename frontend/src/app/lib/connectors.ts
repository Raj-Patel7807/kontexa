/**
 * Client API utilities for connectors, OAuth integration, and repository linking.
 */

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
    created_at: string;
}

const API_PREFIX = "/api/v1";

/**
 * List all available connector providers for a workspace.
 */
export async function listConnectorsApi(
    workspaceId: string,
): Promise<ConnectorSummary[]> {
    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/connectors`,
        {
            method: "GET",
            headers: { "Content-Type": "application/json" },
            credentials: "include",
        },
    );
    if (!res.ok) {
        throw new Error("Failed to list connectors.");
    }
    return res.json();
}

/**
 * Initiate OAuth flow for a connector.
 */
export async function initConnectorOAuthApi(
    workspaceId: string,
    provider: string,
    csrfToken: string,
): Promise<OAuthInitResponse> {
    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/connectors/${provider}/oauth/init`,
        {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": csrfToken,
            },
            credentials: "include",
        },
    );
    if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(
            data.detail?.message ||
                data.detail ||
                "Failed to initialize OAuth.",
        );
    }
    return res.json();
}

/**
 * Disconnect an active integration.
 */
export async function disconnectConnectorApi(
    workspaceId: string,
    provider: string,
    csrfToken: string,
): Promise<void> {
    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/connectors/${provider}`,
        {
            method: "DELETE",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": csrfToken,
            },
            credentials: "include",
        },
    );
    if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(
            data.detail?.message ||
                data.detail ||
                "Failed to disconnect connector.",
        );
    }
}

/**
 * List remote repositories accessible through the connector.
 */
export async function listRemoteRepositoriesApi(
    workspaceId: string,
    provider: string,
): Promise<DiscoveredRepository[]> {
    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/connectors/${provider}/repositories`,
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
                "Failed to fetch remote repositories.",
        );
    }
    return res.json();
}

/**
 * Link selected repositories to a project.
 */
export async function linkRepositoriesApi(
    workspaceId: string,
    provider: string,
    projectId: string,
    repositories: DiscoveredRepository[],
    csrfToken: string,
): Promise<ConnectedRepository[]> {
    const res = await fetch(
        `${API_PREFIX}/workspaces/${workspaceId}/connectors/${provider}/repositories/link`,
        {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": csrfToken,
            },
            credentials: "include",
            body: JSON.stringify({
                project_id: projectId,
                repositories,
            }),
        },
    );
    if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(
            data.detail?.message ||
                data.detail ||
                "Failed to link repositories.",
        );
    }
    return res.json();
}

/** sessionStorage key holding the workspace a connector OAuth flow was started from. */
export const CONNECTOR_WORKSPACE_KEY = "kontexa_connector_ws";

/**
 * Complete connector OAuth callback by exchanging authorization code on the backend.
 */
export async function completeConnectorOAuthApi(
  workspaceId: string,
  provider: string,
  code: string,
  state: string,
  csrfToken: string
): Promise<{ status: string }> {
  const res = await fetch(
    `${API_PREFIX}/workspaces/${workspaceId}/connectors/${provider}/oauth/callback`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": csrfToken,
      },
      credentials: "include",
      body: JSON.stringify({ code, state }),
    }
  );
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.detail || "Failed to complete connector OAuth.");
  }
  return res.json();
}
