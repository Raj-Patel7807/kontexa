/**
 * Knowledge document and ingestion API client functions for Kontexa.
 */

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface DocumentItem {
    id: string;
    workspace_id: string;
    project_id: string;
    title: string | null;
    source_type: string;
    filename: string | null;
    content_hash: string | null;
    total_chunks: number;
    metadata?: Record<string, unknown> | null;
    created_at: string;
}

export interface DocumentChunkItem {
    id: string;
    document_version_id: string;
    chunk_index: number;
    content: string;
    token_count_approx?: number | null;
    created_at: string;
}

export interface IngestionJobItem {
    job_id: string;
    workspace_id: string;
    project_id: string | null;
    document_id: string | null;
    status: string;
    is_duplicate: boolean;
    chunks_indexed: number;
    message: string;
    created_at: string;
}

export async function listDocumentsApi(
    workspaceId: string,
    projectId: string,
): Promise<DocumentItem[]> {
    const res = await fetch(
        `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/projects/${projectId}/documents`,
        {
            method: "GET",
            credentials: "include",
            headers: { Accept: "application/json" },
        },
    );

    if (!res.ok) {
        const errorData = await res.json().catch(() => ({}));
        throw new Error(
            errorData.detail || `Failed to fetch documents: ${res.status}`,
        );
    }
    return res.json();
}

export async function listDocumentChunksApi(
    workspaceId: string,
    projectId: string,
    documentId: string,
): Promise<DocumentChunkItem[]> {
    const res = await fetch(
        `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/projects/${projectId}/documents/${documentId}/chunks`,
        {
            method: "GET",
            credentials: "include",
            headers: { Accept: "application/json" },
        },
    );

    if (!res.ok) {
        const errorData = await res.json().catch(() => ({}));
        throw new Error(
            errorData.detail || `Failed to fetch chunks: ${res.status}`,
        );
    }
    return res.json();
}

export async function uploadDocumentFileApi(
    workspaceId: string,
    projectId: string,
    file: File,
    title?: string,
    csrfToken?: string,
): Promise<IngestionJobItem> {
    const formData = new FormData();
    formData.append("file", file);
    if (title) {
        formData.append("title", title);
    }

    const headers: Record<string, string> = {
        Accept: "application/json",
    };
    if (csrfToken) {
        headers["X-CSRF-Token"] = csrfToken;
    }

    const res = await fetch(
        `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/projects/${projectId}/documents/upload`,
        {
            method: "POST",
            credentials: "include",
            headers,
            body: formData,
        },
    );

    if (!res.ok) {
        const errorData = await res.json().catch(() => ({}));
        throw new Error(errorData.detail || `Upload failed: ${res.status}`);
    }
    return res.json();
}

export async function createTextDocumentApi(
    workspaceId: string,
    projectId: string,
    title: string,
    content: string,
    csrfToken?: string,
): Promise<IngestionJobItem> {
    const headers: Record<string, string> = {
        "Content-Type": "application/json",
        Accept: "application/json",
    };
    if (csrfToken) {
        headers["X-CSRF-Token"] = csrfToken;
    }

    const res = await fetch(
        `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/projects/${projectId}/documents`,
        {
            method: "POST",
            credentials: "include",
            headers,
            body: JSON.stringify({
                title,
                content,
            }),
        },
    );

    if (!res.ok) {
        const errorData = await res.json().catch(() => ({}));
        throw new Error(
            errorData.detail || `Failed to create document: ${res.status}`,
        );
    }
    return res.json();
}

export async function deleteDocumentApi(
    workspaceId: string,
    projectId: string,
    documentId: string,
    csrfToken?: string,
): Promise<void> {
    const headers: Record<string, string> = {};
    if (csrfToken) {
        headers["X-CSRF-Token"] = csrfToken;
    }

    const res = await fetch(
        `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/projects/${projectId}/documents/${documentId}`,
        {
            method: "DELETE",
            credentials: "include",
            headers,
        },
    );

    if (!res.ok) {
        const errorData = await res.json().catch(() => ({}));
        throw new Error(
            errorData.detail || `Failed to delete document: ${res.status}`,
        );
    }
}
