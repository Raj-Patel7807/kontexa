/**
 * Workspace, member and project API client.
 */

import { api, seg } from "./api";

export interface WorkspaceItem {
    id: string;
    name: string;
    slug: string;
    created_at: string;
    updated_at: string;
    current_user_role: string;
    member_count?: number;
}

export interface WorkspaceMember {
    workspace_id: string;
    user_id: string;
    email: string;
    name: string | null;
    role: string;
}

export interface ProjectItem {
    id: string;
    workspace_id: string;
    name: string;
    slug: string;
    description: string | null;
    status: string;
    created_at: string;
    updated_at: string;
}

export function listWorkspacesApi(): Promise<WorkspaceItem[]> {
    return api("/workspaces", { errorMessage: "Failed to load workspaces." });
}

export function createWorkspaceApi(
    name: string,
    slug?: string,
    csrfToken?: string,
): Promise<WorkspaceItem> {
    return api("/workspaces", {
        method: "POST",
        body: { name, slug: slug || undefined },
        csrf: csrfToken,
        errorMessage: "Failed to create workspace.",
    });
}

export function getWorkspaceApi(workspaceId: string): Promise<WorkspaceItem> {
    return api(`/workspaces/${seg(workspaceId)}`, { errorMessage: "Failed to load workspace." });
}

export function updateWorkspaceApi(
    workspaceId: string,
    data: { name?: string; slug?: string },
    csrfToken?: string,
): Promise<WorkspaceItem> {
    return api(`/workspaces/${seg(workspaceId)}`, {
        method: "PATCH",
        body: data,
        csrf: csrfToken,
        errorMessage: "Failed to update workspace.",
    });
}

export function listMembersApi(workspaceId: string): Promise<WorkspaceMember[]> {
    return api(`/workspaces/${seg(workspaceId)}/members`, {
        errorMessage: "Failed to load members.",
    });
}

export function addMemberApi(
    workspaceId: string,
    email: string,
    role: string,
    csrfToken?: string,
): Promise<WorkspaceMember> {
    return api(`/workspaces/${seg(workspaceId)}/members`, {
        method: "POST",
        body: { email, role },
        csrf: csrfToken,
        errorMessage: "Failed to add member.",
    });
}

export function listProjectsApi(workspaceId: string): Promise<ProjectItem[]> {
    return api(`/workspaces/${seg(workspaceId)}/projects`, {
        errorMessage: "Failed to load projects.",
    });
}

export function createProjectApi(
    workspaceId: string,
    name: string,
    slug?: string,
    description?: string,
    csrfToken?: string,
): Promise<ProjectItem> {
    return api(`/workspaces/${seg(workspaceId)}/projects`, {
        method: "POST",
        body: { name, slug: slug || undefined, description: description || undefined },
        csrf: csrfToken,
        errorMessage: "Failed to create project.",
    });
}

export function updateMemberRoleApi(
    workspaceId: string,
    userId: string,
    role: string,
): Promise<WorkspaceMember> {
    return api(`/workspaces/${seg(workspaceId)}/members/${seg(userId)}`, {
        method: "PATCH",
        body: { role },
        errorMessage: "Failed to change the role.",
    });
}

export function removeMemberApi(workspaceId: string, userId: string): Promise<void> {
    return api(`/workspaces/${seg(workspaceId)}/members/${seg(userId)}`, {
        method: "DELETE",
        errorMessage: "Failed to remove the member.",
    });
}

/** Workspace metadata, projects, repositories and audit log as JSON (admins only, no secrets). */
export function exportWorkspaceApi(workspaceId: string): Promise<Record<string, unknown>> {
    return api(`/workspaces/${seg(workspaceId)}/privacy/export`, {
        errorMessage: "Failed to export workspace data.",
    });
}

/** Delete the workspace and wipe its integration tokens (owners only). */
export function purgeWorkspaceApi(workspaceId: string): Promise<{ status: string }> {
    return api(`/workspaces/${seg(workspaceId)}/privacy/purge`, {
        method: "DELETE",
        errorMessage: "Failed to delete the workspace.",
    });
}
