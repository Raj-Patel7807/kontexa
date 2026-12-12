"use client";

import * as React from "react";
import { errorMessage } from "@/app/lib/api";
import { ChunkCitation, RAGAnswerResponse, queryRAGApi } from "@/app/lib/rag";
import { Markdown } from "@/components/markdown";
import { Alert, Button, Card, SearchIcon, SparklesIcon } from "@/components/ui";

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
        <section aria-labelledby="ask-heading" className="space-y-5">
            <div className="flex items-start gap-3">
                <span aria-hidden="true" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 text-white shadow-glow">
                    <SparklesIcon className="h-4 w-4" />
                </span>
                <div>
                    <h2 id="ask-heading" className="text-base font-semibold">
                        Ask your documents
                    </h2>
                    <p className="text-sm text-zinc-400">Answers use only this project&apos;s documents and list their sources.</p>
                </div>
            </div>
            <form onSubmit={ask} className="flex gap-2 rounded-xl border border-white/10 bg-zinc-900/70 p-1.5 shadow-card transition-[border-color,box-shadow] focus-within:border-indigo-500/50 focus-within:shadow-[0_0_0_4px_rgb(99_102_241/0.12)]">
                <SearchIcon className="ml-2 h-4 w-4 shrink-0 self-center text-zinc-500" />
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
                    className="min-w-0 flex-1 bg-transparent px-1 py-1.5 text-sm placeholder:text-zinc-500 focus:outline-none focus-visible:outline-none disabled:opacity-60"
                />
                <Button type="submit" size="sm" isLoading={busy} disabled={!hasDocuments || !query.trim()}>
                    Ask
                </Button>
            </form>
            {error && <Alert onRetry={() => void ask()}>{error}</Alert>}
            {result && (
                <div className="space-y-4 animate-slide-up" aria-live="polite">
                    {!result.diagnostics?.is_grounded && (
                        <Alert variant="info">No passage matched well, so this answer is not backed by your documents.</Alert>
                    )}
                    <Card className="p-5">
                        <Markdown source={result.answer} />
                    </Card>
                    {result.citations.length > 0 && (
                        <div>
                            <h3 className="mb-2 text-[11px] font-medium uppercase tracking-wider text-zinc-500">Sources</h3>
                            <ol className="grid gap-2 sm:grid-cols-2">
                                {result.citations.map((c, i) => (
                                    <li key={`${c.document_id}-${c.chunk_index}`}>
                                        <button
                                            type="button"
                                            onClick={() => onOpenCitation(c)}
                                            className="h-full w-full rounded-xl border border-white/[0.07] bg-white/[0.02] p-3 text-left transition-[border-color,background-color,transform] hover:-translate-y-px hover:border-indigo-500/40 hover:bg-indigo-500/[0.04]"
                                        >
                                            <span className="flex items-center justify-between gap-2 text-sm">
                                                <span className="flex min-w-0 items-center gap-2 font-medium text-zinc-200">
                                                    <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-indigo-500/15 text-[11px] text-indigo-300">
                                                        {i + 1}
                                                    </span>
                                                    <span className="truncate">{c.document_title || "Untitled"}</span>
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
