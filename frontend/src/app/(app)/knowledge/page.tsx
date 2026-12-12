"use client";

import * as React from "react";
import { errorMessage } from "@/app/lib/api";
import { isCommandPending, useCommand } from "@/app/lib/commands";
import { DocumentItem, deleteDocumentApi } from "@/app/lib/knowledge";
import { queries } from "@/app/lib/queries";
import { setQueryData } from "@/app/lib/query-cache";
import { useQuery } from "@/app/lib/use-query";
import type { ChunkCitation } from "@/app/lib/rag";
import { NeedsProject } from "@/components/app-shell";
import { AskPanel } from "@/components/knowledge/ask-panel";
import { DocumentDetail } from "@/components/knowledge/document-detail";
import { UploadDialog } from "@/components/knowledge/upload-dialog";
import { Alert, Button, ConfirmDialog, Skeleton } from "@/components/ui";
import { useWorkspace } from "@/components/workspace-provider";

export default function KnowledgePage() {
    const { workspace, project, hasRole } = useWorkspace();
    const canWrite = hasRole("member");
    const [error, setError] = React.useState<string | null>(null);
    const [notice, setNotice] = React.useState<string | null>(null);
    const [filter, setFilter] = React.useState("");
    const [openDoc, setOpenDoc] = React.useState<{ id: string; chunk: number | null } | null>(null);
    // Opened from the command menu: start with the upload dialog showing.
    const [uploading, setUploading] = React.useState(() => isCommandPending("upload-document"));
    useCommand("upload-document", () => setUploading(true));
    const [deleting, setDeleting] = React.useState<DocumentItem | null>(null);

    const workspaceId = workspace?.id;
    const projectId = project?.id;

    // Cached per project: returning to this page shows the list at once and refreshes it quietly.
    const docsQuery = useQuery(workspaceId && projectId ? queries.documents(workspaceId, projectId) : null);
    const documents = docsQuery.data ?? (docsQuery.error ? [] : null);
    const loadError = docsQuery.error && !docsQuery.data ? errorMessage(docsQuery.error) : null;

    if (!workspaceId || !projectId) return <NeedsProject what="Documents" />;
    const docsKey = queries.documents(workspaceId, projectId).key;

    const visible = (documents ?? []).filter((d) =>
        `${d.title ?? ""} ${d.filename ?? ""}`.toLowerCase().includes(filter.trim().toLowerCase()),
    );
    const current = documents?.find((d) => d.id === openDoc?.id) ?? null;

    const remove = async () => {
        if (!deleting) return;
        try {
            await deleteDocumentApi(workspaceId, projectId, deleting.id);
            setQueryData<DocumentItem[]>(docsKey, (prev) => prev?.filter((d) => d.id !== deleting.id));
            if (openDoc?.id === deleting.id) setOpenDoc(null);
            setNotice(`Deleted “${deleting.title || deleting.filename || "document"}”.`);
        } catch (err) {
            setError(errorMessage(err));
        } finally {
            setDeleting(null);
        }
    };

    return (
        <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-4 p-4 md:p-6">
            <header className="flex flex-wrap items-center justify-between gap-3">
                <div>
                    <h1 className="text-xl font-semibold">Knowledge</h1>
                    <p className="text-sm text-zinc-400">Documents in {project?.name}.</p>
                </div>
                <Button
                    size="sm"
                    onClick={() => setUploading(true)}
                    disabled={!canWrite}
                    title={canWrite ? undefined : "Viewers cannot add documents"}
                >
                    Add document
                </Button>
            </header>

            {loadError && <Alert onRetry={() => void docsQuery.refetch()}>{loadError}</Alert>}
            {error && <Alert onDismiss={() => setError(null)}>{error}</Alert>}
            {notice && <Alert variant="success" onDismiss={() => setNotice(null)}>{notice}</Alert>}

            <div className="grid min-h-0 flex-1 gap-4 md:grid-cols-[18rem_1fr]">
                <aside aria-label="Documents" className="space-y-2">
                    <label htmlFor="doc-filter" className="sr-only">
                        Filter documents
                    </label>
                    <input
                        id="doc-filter"
                        type="search"
                        value={filter}
                        onChange={(e) => setFilter(e.target.value)}
                        placeholder="Filter by name"
                        className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-sm focus:border-indigo-500 focus:outline-none"
                    />
                    {documents === null ? (
                        <div className="space-y-2">
                            <Skeleton className="h-10 w-full" />
                            <Skeleton className="h-10 w-full" />
                        </div>
                    ) : documents.length === 0 ? (
                        <p className="rounded-lg border border-dashed border-zinc-800 p-4 text-sm text-zinc-500">
                            No documents yet. Add runbooks, specs or notes so answers can cite them.
                        </p>
                    ) : visible.length === 0 ? (
                        <p className="p-2 text-sm text-zinc-500">No documents match “{filter}”.</p>
                    ) : (
                        <ul className="space-y-1">
                            {visible.map((d) => (
                                <li key={d.id}>
                                    <button
                                        type="button"
                                        onClick={() => setOpenDoc({ id: d.id, chunk: null })}
                                        aria-current={openDoc?.id === d.id ? "true" : undefined}
                                        className={`w-full rounded-lg px-3 py-2 text-left ${openDoc?.id === d.id ? "bg-zinc-800" : "hover:bg-zinc-900"}`}
                                    >
                                        <span className="block truncate text-sm text-zinc-200">{d.title || d.filename || "Untitled"}</span>
                                        <span className="block text-xs text-zinc-500">
                                            {d.total_chunks} chunks · {new Date(d.created_at).toLocaleDateString()}
                                        </span>
                                    </button>
                                </li>
                            ))}
                        </ul>
                    )}
                </aside>

                <div className="min-w-0">
                    {current ? (
                        <DocumentDetail
                            key={current.id}
                            workspaceId={workspaceId}
                            projectId={projectId}
                            document={current}
                            highlightChunk={openDoc?.chunk ?? null}
                            canDelete={canWrite}
                            onDelete={() => setDeleting(current)}
                            onBack={() => setOpenDoc(null)}
                        />
                    ) : (
                        <AskPanel
                            key={projectId}
                            workspaceId={workspaceId}
                            projectId={projectId}
                            hasDocuments={(documents?.length ?? 0) > 0}
                            onOpenCitation={(c: ChunkCitation) => setOpenDoc({ id: c.document_id, chunk: c.chunk_index })}
                        />
                    )}
                </div>
            </div>

            <UploadDialog
                open={uploading}
                onClose={() => setUploading(false)}
                workspaceId={workspaceId}
                projectId={projectId}
                onUploaded={(job) => {
                    setUploading(false);
                    setNotice(job.is_duplicate ? "This document was already indexed." : job.message || "Document indexed.");
                    void docsQuery.refetch().then(() => job.document_id && setOpenDoc({ id: job.document_id, chunk: null }));
                }}
            />
            <ConfirmDialog
                isOpen={deleting !== null}
                title="Delete document?"
                description={`“${deleting?.title || deleting?.filename || "This document"}” and its indexed chunks will be removed. Answers will no longer cite it.`}
                confirmLabel="Delete"
                onConfirm={remove}
                onClose={() => setDeleting(null)}
            />
        </div>
    );
}
