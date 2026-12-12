/**
 * Knowledge document and ingestion API client.
 */

import { api, seg } from "./api";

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

function docsPath(workspaceId: string, projectId: string): string {
    return `/workspaces/${seg(workspaceId)}/projects/${seg(projectId)}/documents`;
}

export function listDocumentsApi(workspaceId: string, projectId: string): Promise<DocumentItem[]> {
    return api(docsPath(workspaceId, projectId), { errorMessage: "Failed to load documents." });
}

export function listDocumentChunksApi(
    workspaceId: string,
    projectId: string,
    documentId: string,
): Promise<DocumentChunkItem[]> {
    return api(`${docsPath(workspaceId, projectId)}/${seg(documentId)}/chunks`, {
        errorMessage: "Failed to load document chunks.",
    });
}

export function uploadDocumentFileApi(
    workspaceId: string,
    projectId: string,
    file: File,
    title?: string,
    csrfToken?: string,
): Promise<IngestionJobItem> {
    const form = new FormData();
    form.append("file", file);
    if (title) form.append("title", title);
    return api(`${docsPath(workspaceId, projectId)}/upload`, {
        method: "POST",
        form,
        csrf: csrfToken,
        errorMessage: "Upload failed.",
    });
}

export function createTextDocumentApi(
    workspaceId: string,
    projectId: string,
    title: string,
    content: string,
    csrfToken?: string,
): Promise<IngestionJobItem> {
    return api(docsPath(workspaceId, projectId), {
        method: "POST",
        body: { title, content },
        csrf: csrfToken,
        errorMessage: "Failed to create document.",
    });
}

export function deleteDocumentApi(
    workspaceId: string,
    projectId: string,
    documentId: string,
    csrfToken?: string,
): Promise<void> {
    return api(`${docsPath(workspaceId, projectId)}/${seg(documentId)}`, {
        method: "DELETE",
        csrf: csrfToken,
        errorMessage: "Failed to delete document.",
    });
}
