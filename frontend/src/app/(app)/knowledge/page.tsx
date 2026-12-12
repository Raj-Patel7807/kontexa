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
import { Alert, Button, ConfirmDialog, FileIcon, PageHeader, SearchIcon, Skeleton, UploadIcon, useToast } from "@/components/ui";
import { useWorkspace } from "@/components/workspace-provider";

export default function KnowledgePage() {
    const { workspace, project, hasRole } = useWorkspace();
    const canWrite = hasRole("member");
    const notify = useToast();
    const [error, setError] = React.useState<string | null>(null);
    const [droppedFile, setDroppedFile] = React.useState<File | null>(null);
    const [dragOver, setDragOver] = React.useState(false);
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
            notify(`Deleted “${deleting.title || deleting.filename || "document"}”.`);
        } catch (err) {
            setError(errorMessage(err));
        } finally {
            setDeleting(null);
        }
    };

    return (
        <div
            className="relative mx-auto flex w-full max-w-6xl flex-1 flex-col gap-5 p-4 md:p-8"
            onDragOver={(e) => {
                if (!canWrite || !e.dataTransfer.types.includes("Files")) return;
                e.preventDefault();
                setDragOver(true);
            }}
            onDragLeave={(e) => {
                if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragOver(false);
            }}
            onDrop={(e) => {
                if (!canWrite) return;
                e.preventDefault();
                setDragOver(false);
                const dropped = e.dataTransfer.files?.[0];
                if (dropped) {
                    setDroppedFile(dropped);
                    setUploading(true);
                }
            }}
        >
            {dragOver && (
                <div
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-2 z-20 flex items-center justify-center rounded-2xl border-2 border-dashed border-indigo-400/60 bg-indigo-500/[0.08] backdrop-blur-[2px] animate-fade-in"
                >
                    <span className="flex items-center gap-2 rounded-full bg-zinc-900/90 px-4 py-2 text-sm text-indigo-200 shadow-pop">
                        <UploadIcon className="h-4 w-4" />
                        Drop to add to {project?.name}
                    </span>
                </div>
            )}
            <PageHeader
                title="Knowledge"
                description={`Documents in ${project?.name ?? "this project"}. Answers cite the passages they use.`}
                actions={
                    <Button
                        size="sm"
                        onClick={() => setUploading(true)}
                        disabled={!canWrite}
                        title={canWrite ? "Add a document (or drop a file on this page)" : "Viewers cannot add documents"}
                    >
                        <UploadIcon className="h-3.5 w-3.5" />
                        Add document
                    </Button>
                }
            />

            {loadError && <Alert onRetry={() => void docsQuery.refetch()}>{loadError}</Alert>}
            {error && <Alert onDismiss={() => setError(null)}>{error}</Alert>}

            <div className="grid min-h-0 flex-1 gap-6 md:grid-cols-[17rem_1fr]">
                <aside aria-label="Documents" className="space-y-3">
                    <label htmlFor="doc-filter" className="sr-only">
                        Filter documents
                    </label>
                    <div className="relative">
                        <SearchIcon className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-500" />
                        <input
                            id="doc-filter"
                            type="search"
                            value={filter}
                            onChange={(e) => setFilter(e.target.value)}
                            placeholder="Filter by name"
                            className="h-8 w-full rounded-lg border border-white/[0.08] bg-white/[0.03] pl-8 pr-3 text-sm placeholder:text-zinc-500 transition-colors hover:border-white/15 focus:border-indigo-500/80 focus:outline-none"
                        />
                    </div>
                    {documents === null ? (
                        <div className="space-y-2">
                            <Skeleton className="h-12 w-full rounded-lg" />
                            <Skeleton className="h-12 w-full rounded-lg" />
                            <Skeleton className="h-12 w-4/5 rounded-lg" />
                        </div>
                    ) : documents.length === 0 ? (
                        <div className="rounded-xl border border-dashed border-white/10 p-5 text-center">
                            <FileIcon className="mx-auto mb-2 h-5 w-5 text-zinc-500" />
                            <p className="text-sm text-zinc-400">No documents yet.</p>
                            <p className="mt-1 text-xs text-zinc-500">Add runbooks, specs or notes so answers can cite them. You can drop files anywhere on this page.</p>
                        </div>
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
                                        className={`flex w-full items-center gap-3 rounded-lg px-2.5 py-2 text-left transition-colors ${
                                            openDoc?.id === d.id ? "bg-white/[0.07]" : "hover:bg-white/[0.03]"
                                        }`}
                                    >
                                        <span
                                            className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border ${
                                                openDoc?.id === d.id ? "border-indigo-500/30 bg-indigo-500/10 text-indigo-300" : "border-white/[0.07] bg-white/[0.03] text-zinc-400"
                                            }`}
                                        >
                                            <FileIcon className="h-4 w-4" />
                                        </span>
                                        <span className="min-w-0 flex-1">
                                            <span className="block truncate text-sm text-zinc-200">{d.title || d.filename || "Untitled"}</span>
                                            <span className="block text-xs text-zinc-500">
                                                {d.total_chunks} {d.total_chunks === 1 ? "chunk" : "chunks"} · {new Date(d.created_at).toLocaleDateString()}
                                            </span>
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
                onClose={() => {
                    setUploading(false);
                    setDroppedFile(null);
                }}
                workspaceId={workspaceId}
                projectId={projectId}
                droppedFile={droppedFile}
                onUploaded={(job) => {
                    setUploading(false);
                    setDroppedFile(null);
                    notify(job.is_duplicate ? "This document was already indexed." : job.message || "Document indexed.", job.is_duplicate ? "info" : "success");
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
