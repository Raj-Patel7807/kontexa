"use client";

import * as React from "react";
import { errorMessage } from "@/app/lib/api";
import { ChunkCitation, RAGAnswerResponse, queryRAGApi } from "@/app/lib/rag";
import { Markdown } from "@/components/markdown";
import { Alert, Button } from "@/components/ui";

/** Grounded Q&A over the project's documents, with the passages the answer used. */
export function AskPanel({
    workspaceId,
    projectId,
    hasDocuments,
    onOpenCitation,
}: {
    workspaceId: string;
    projectId: string;
    hasDocuments: boolean;
    onOpenCitation: (citation: ChunkCitation) => void;
}) {
    const [query, setQuery] = React.useState("");
    const [busy, setBusy] = React.useState(false);
    const [result, setResult] = React.useState<RAGAnswerResponse | null>(null);
    const [error, setError] = React.useState<string | null>(null);

    const ask = async (e?: React.FormEvent) => {
        e?.preventDefault();
        if (!query.trim()) return;
        setBusy(true);
        setError(null);
        try {
            setResult(await queryRAGApi(workspaceId, projectId, { query: query.trim(), top_k: 5 }));
        } catch (err) {
            setError(errorMessage(err));
        } finally {
            setBusy(false);
        }
    };

    return (
        <section aria-labelledby="ask-heading" className="space-y-4">
            <div>
                <h2 id="ask-heading" className="text-base font-semibold">
                    Ask your documents
                </h2>
                <p className="text-sm text-zinc-400">Answers use only this project&apos;s documents and list their sources.</p>
            </div>
            <form onSubmit={ask} className="flex gap-2">
                <label htmlFor="ask-input" className="sr-only">
                    Question
                </label>
                <input
                    id="ask-input"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    maxLength={2000}
                    placeholder={hasDocuments ? "e.g. How do we rotate API keys?" : "Add a document first"}
                    disabled={!hasDocuments}
                    className="min-w-0 flex-1 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none disabled:opacity-60"
                />
                <Button type="submit" size="sm" isLoading={busy} disabled={!hasDocuments || !query.trim()}>
                    Ask
                </Button>
            </form>
            {error && <Alert onRetry={() => void ask()}>{error}</Alert>}
            {result && (
                <div className="space-y-4" aria-live="polite">
                    {!result.diagnostics?.is_grounded && (
                        <Alert variant="info">No passage matched well, so this answer is not backed by your documents.</Alert>
                    )}
                    <div className="rounded-lg border border-zinc-800 bg-zinc-900/50 p-4">
                        <Markdown source={result.answer} />
                    </div>
                    {result.citations.length > 0 && (
                        <div>
                            <h3 className="mb-2 text-xs font-medium text-zinc-400">Sources</h3>
                            <ol className="space-y-2">
                                {result.citations.map((c, i) => (
                                    <li key={`${c.document_id}-${c.chunk_index}`}>
                                        <button
                                            type="button"
                                            onClick={() => onOpenCitation(c)}
                                            className="w-full rounded-lg border border-zinc-800 p-3 text-left hover:border-zinc-600"
                                        >
                                            <span className="flex items-center justify-between gap-2 text-sm">
                                                <span className="truncate font-medium text-zinc-200">
                                                    [{i + 1}] {c.document_title || "Untitled"}
                                                </span>
                                                <span className="shrink-0 text-xs text-zinc-500">
                                                    chunk {c.chunk_index + 1} · score {c.similarity_score.toFixed(2)}
                                                </span>
                                            </span>
                                            <span className="mt-1 line-clamp-3 block text-xs text-zinc-400">{c.snippet}</span>
                                        </button>
                                    </li>
                                ))}
                            </ol>
                        </div>
                    )}
                </div>
            )}
        </section>
    );
}
