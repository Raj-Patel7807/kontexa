"use client";

import * as React from "react";
import { errorMessage } from "@/app/lib/api";
import { DocumentChunkItem, DocumentItem, listDocumentChunksApi } from "@/app/lib/knowledge";
import { Alert, Button, Skeleton } from "@/components/ui";

export function DocumentDetail({
    workspaceId,
    projectId,
    document,
    highlightChunk,
    canDelete,
    onDelete,
    onBack,
}: {
    workspaceId: string;
    projectId: string;
    document: DocumentItem;
    highlightChunk: number | null;
    canDelete: boolean;
    onDelete: () => void;
    onBack: () => void;
}) {
    const [chunks, setChunks] = React.useState<DocumentChunkItem[] | null>(null);
    const [error, setError] = React.useState<string | null>(null);
    const [attempt, setAttempt] = React.useState(0);

    React.useEffect(() => {
        let active = true;
        listDocumentChunksApi(workspaceId, projectId, document.id)
            .then((list) => active && setChunks(list))
            .catch((err) => active && setError(errorMessage(err)));
        return () => {
            active = false;
        };
    }, [workspaceId, projectId, document.id, attempt]);

    React.useEffect(() => {
        if (chunks && highlightChunk !== null) {
            window.document.getElementById(`chunk-${highlightChunk}`)?.scrollIntoView({ block: "center" });
        }
    }, [chunks, highlightChunk]);

    return (
        <section aria-labelledby="doc-heading" className="space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                    <button type="button" onClick={onBack} className="mb-1 text-xs text-zinc-400 hover:text-zinc-200">
                        ← Ask your documents
                    </button>
                    <h2 id="doc-heading" className="truncate text-base font-semibold">
                        {document.title || document.filename || "Untitled document"}
                    </h2>
                    <p className="text-xs text-zinc-500">
                        {document.source_type}
                        {document.filename ? ` · ${document.filename}` : ""} · {document.total_chunks} chunks · added{" "}
                        {new Date(document.created_at).toLocaleDateString()}
                    </p>
                </div>
                <Button
                    variant="outline"
                    size="sm"
                    onClick={onDelete}
                    disabled={!canDelete}
                    title={canDelete ? undefined : "Only members can delete documents"}
                >
                    Delete
                </Button>
            </div>
            {error && (
                <Alert
                    onRetry={() => {
                        setError(null);
                        setAttempt((n) => n + 1);
                    }}
                >
                    {error}
                </Alert>
            )}
            {!chunks && !error && (
                <div className="space-y-2">
                    <Skeleton className="h-16 w-full" />
                    <Skeleton className="h-16 w-full" />
                </div>
            )}
            {chunks && chunks.length === 0 && <p className="text-sm text-zinc-500">This document has no indexed chunks.</p>}
            {chunks && chunks.length > 0 && (
                <ol className="space-y-2">
                    {chunks.map((c) => (
                        <li
                            key={c.id}
                            id={`chunk-${c.chunk_index}`}
                            className={`rounded-lg border p-3 ${c.chunk_index === highlightChunk ? "border-indigo-500/70 bg-indigo-950/20" : "border-zinc-800"}`}
                        >
                            <p className="mb-1 text-xs text-zinc-500">Chunk {c.chunk_index + 1}</p>
                            <p className="whitespace-pre-wrap break-words font-mono text-xs leading-relaxed text-zinc-300">{c.content}</p>
                        </li>
                    ))}
                </ol>
            )}
        </section>
    );
}
