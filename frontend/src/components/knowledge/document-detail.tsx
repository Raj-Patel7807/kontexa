"use client";

import * as React from "react";
import { errorMessage } from "@/app/lib/api";
import type { DocumentItem } from "@/app/lib/knowledge";
import { queries } from "@/app/lib/queries";
import { useQuery } from "@/app/lib/use-query";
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
    // Chunks never change after indexing, so a cached copy stays valid for the session.
    const chunksQuery = useQuery(queries.chunks(workspaceId, projectId, document.id), Infinity);
    const chunks = chunksQuery.data ?? null;
    const error = chunksQuery.error && !chunks ? errorMessage(chunksQuery.error) : null;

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
                <Alert onRetry={() => void chunksQuery.refetch()}>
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
