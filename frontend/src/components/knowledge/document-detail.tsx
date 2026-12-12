"use client";

import * as React from "react";
import { errorMessage } from "@/app/lib/api";
import type { DocumentItem } from "@/app/lib/knowledge";
import { queries } from "@/app/lib/queries";
import { useQuery } from "@/app/lib/use-query";
import { Alert, Button, ChevronRightIcon, Skeleton, TrashIcon } from "@/components/ui";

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
        <section aria-labelledby="doc-heading" className="space-y-4 animate-fade-in">
            <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                    <button type="button" onClick={onBack} className="mb-1.5 inline-flex items-center gap-1 text-xs text-zinc-400 hover:text-zinc-200">
                        <ChevronRightIcon className="h-3.5 w-3.5 rotate-180" />
                        Ask your documents
                    </button>
                    <h2 id="doc-heading" className="truncate text-base font-semibold">
                        {document.title || document.filename || "Untitled document"}
                    </h2>
                    <p className="text-xs text-zinc-500">
                        {document.source_type}
                        {document.filename ? ` · ${document.filename}` : ""} · {document.total_chunks} {document.total_chunks === 1 ? "chunk" : "chunks"} · added{" "}
                        {new Date(document.created_at).toLocaleDateString()}
                    </p>
                </div>
                <Button
                    variant="outline"
                    size="sm"
                    onClick={onDelete}
                    disabled={!canDelete}
                    title={canDelete ? undefined : "Only members can delete documents"}
                    className="hover:border-rose-500/40 hover:text-rose-300"
                >
                    <TrashIcon className="h-3.5 w-3.5" />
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
                            className={`rounded-xl border p-4 transition-colors ${c.chunk_index === highlightChunk ? "border-indigo-500/60 bg-indigo-500/[0.06] shadow-[0_0_0_4px_rgb(99_102_241/0.08)]" : "border-white/[0.07] bg-white/[0.015]"}`}
                        >
                            <p className="mb-2 text-[11px] font-medium uppercase tracking-wider text-zinc-500">Chunk {c.chunk_index + 1}</p>
                            <p className="whitespace-pre-wrap break-words font-mono text-xs leading-relaxed text-zinc-300">{c.content}</p>
                        </li>
                    ))}
                </ol>
            )}
        </section>
    );
}
