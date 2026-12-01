"use client";

import * as React from "react";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { getCurrentUserApi, getCsrfTokenApi, UserProfile } from "../lib/auth";
import { listWorkspacesApi, WorkspaceItem } from "../lib/workspaces";
import {
    queryRAGApi,
    retrieveSourcesApi,
    ChunkCitation,
    RetrievalDiagnostics,
} from "../lib/rag";
import { AppShell } from "@/components/app-shell";
import { Skeleton } from "@/components/ui";

export default function RAGSearchPage() {
    const router = useRouter();
    const [user, setUser] = useState<UserProfile | null>(null);
    const [csrfToken, setCsrfToken] = useState<string>("");
    const [workspaces, setWorkspaces] = useState<WorkspaceItem[]>([]);
    const [selectedWorkspace, setSelectedWorkspace] =
        useState<WorkspaceItem | null>(null);
    const [projectId, setProjectId] = useState<string>("");

    const [query, setQuery] = useState("");
    const [isSearching, setIsSearching] = useState(false);
    const [mode, setMode] = useState<"answer" | "retrieve">("answer");

    const [answer, setAnswer] = useState<string | null>(null);
    const [citations, setCitations] = useState<ChunkCitation[]>([]);
    const [diagnostics, setDiagnostics] = useState<RetrievalDiagnostics | null>(
        null,
    );
    const [errorMsg, setErrorMsg] = useState<string | null>(null);
    const [loading, setLoading] = useState(true);

    // Load user & workspaces
    useEffect(() => {
        let mounted = true;
        async function init() {
            try {
                const currentUser = await getCurrentUserApi();
                if (!currentUser) {
                    router.replace("/login");
                    return;
                }
                if (!mounted) return;
                setUser(currentUser);

                const [tokenRes, wsList] = await Promise.all([
                    getCsrfTokenApi(),
                    listWorkspacesApi(),
                ]);
                if (!mounted) return;
                setCsrfToken(tokenRes.csrf_token);
                setWorkspaces(wsList);
                if (wsList.length > 0) {
                    setSelectedWorkspace(wsList[0]);
                    setProjectId(wsList[0].id);
                }
            } catch (err: unknown) {
                console.error("Initialization error:", err);
            } finally {
                if (mounted) setLoading(false);
            }
        }
        init();
        return () => {
            mounted = false;
        };
    }, [router]);

    const handleSearch = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!query.trim() || !selectedWorkspace || !projectId) return;

        setIsSearching(true);
        setErrorMsg(null);
        setAnswer(null);
        setCitations([]);
        setDiagnostics(null);

        try {
            if (mode === "answer") {
                const res = await queryRAGApi(
                    selectedWorkspace.id,
                    projectId,
                    { query: query.trim(), top_k: 5, min_score: 0.1 },
                    csrfToken || undefined,
                );
                setAnswer(res.answer);
                setCitations(res.citations);
                setDiagnostics(res.diagnostics);
            } else {
                const res = await retrieveSourcesApi(
                    selectedWorkspace.id,
                    projectId,
                    { query: query.trim(), top_k: 6, min_score: 0.05 },
                    csrfToken || undefined,
                );
                setCitations(res.citations);
                setDiagnostics(res.diagnostics);
            }
        } catch (err: unknown) {
            const msg = err instanceof Error ? err.message : "Search failed.";
            setErrorMsg(msg);
        } finally {
            setIsSearching(false);
        }
    };

    if (loading || !user) {
        return (
            <div className="flex min-h-screen items-center justify-center bg-gray-50 dark:bg-gray-900">
                <Skeleton className="h-12 w-48" />
            </div>
        );
    }

    return (
        <AppShell
            user={user}
            workspaces={workspaces}
            currentWorkspace={selectedWorkspace}
            onSelectWorkspace={(ws: WorkspaceItem) => {
                setSelectedWorkspace(ws);
                setProjectId(ws.id);
            }}
            csrfToken={csrfToken}
            onOpenCreateWorkspace={() => {}}
        >
            <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6 lg:px-8">
                {/* Header */}
                <div className="mb-6 flex flex-col justify-between gap-4 md:flex-row md:items-center">
                    <div>
                        <h1 className="text-2xl font-bold tracking-tight text-gray-900 dark:text-white">
                            Grounded Retrieval & Citations
                        </h1>
                        <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
                            Query your indexed knowledge documents with hybrid
                            vector & lexical search, provenance citations, and
                            anti-hallucination policies.
                        </p>
                    </div>
                </div>

                {/* Search input card */}
                <div className="rounded-xl border border-gray-200 bg-white p-6 shadow-sm dark:border-gray-800 dark:bg-gray-800">
                    <form onSubmit={handleSearch} className="space-y-4">
                        <div className="flex items-center gap-4">
                            <div className="flex items-center gap-2">
                                <input
                                    type="radio"
                                    id="mode-answer"
                                    name="search-mode"
                                    checked={mode === "answer"}
                                    onChange={() => setMode("answer")}
                                    className="text-indigo-600 focus:ring-indigo-500"
                                />
                                <label
                                    htmlFor="mode-answer"
                                    className="text-sm font-medium text-gray-700 dark:text-gray-300"
                                >
                                    Grounded Answer (RAG)
                                </label>
                            </div>
                            <div className="flex items-center gap-2">
                                <input
                                    type="radio"
                                    id="mode-retrieve"
                                    name="search-mode"
                                    checked={mode === "retrieve"}
                                    onChange={() => setMode("retrieve")}
                                    className="text-indigo-600 focus:ring-indigo-500"
                                />
                                <label
                                    htmlFor="mode-retrieve"
                                    className="text-sm font-medium text-gray-700 dark:text-gray-300"
                                >
                                    Raw Citations Only
                                </label>
                            </div>
                        </div>

                        <div className="relative">
                            <input
                                type="text"
                                value={query}
                                onChange={(e) => setQuery(e.target.value)}
                                placeholder="Ask a technical question about your project codebase or documents..."
                                disabled={isSearching || !projectId}
                                className="w-full rounded-lg border border-gray-300 bg-gray-50 px-4 py-3 text-base text-gray-900 placeholder-gray-400 focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-1 focus:ring-indigo-500 dark:border-gray-700 dark:bg-gray-900 dark:text-white dark:placeholder-gray-500"
                            />
                            <button
                                type="submit"
                                disabled={
                                    isSearching || !query.trim() || !projectId
                                }
                                className="absolute right-2 top-2 rounded-md bg-indigo-600 px-4 py-1.5 text-sm font-medium text-white shadow-sm hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                            >
                                {isSearching
                                    ? "Searching..."
                                    : mode === "answer"
                                      ? "Ask AI"
                                      : "Retrieve"}
                            </button>
                        </div>
                    </form>

                    {errorMsg && (
                        <div className="mt-4 rounded-md bg-red-50 p-3 text-sm text-red-700 dark:bg-red-900/30 dark:text-red-400">
                            {errorMsg}
                        </div>
                    )}
                </div>

                {/* Diagnostics banner */}
                {diagnostics && (
                    <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-gray-200 bg-gray-50 px-4 py-2.5 text-xs text-gray-600 dark:border-gray-800 dark:bg-gray-900/50 dark:text-gray-400">
                        <div className="flex items-center gap-4">
                            <span>
                                <strong>Vector Hits:</strong>{" "}
                                {diagnostics.vector_hits}
                            </span>
                            <span>
                                <strong>Lexical Hits:</strong>{" "}
                                {diagnostics.lexical_hits}
                            </span>
                            <span>
                                <strong>Merged Candidates:</strong>{" "}
                                {diagnostics.merged_hits}
                            </span>
                            <span>
                                <strong>Context Tokens:</strong> ~
                                {diagnostics.context_tokens_used}
                            </span>
                        </div>
                        <div>
                            <span
                                className={`inline-flex items-center rounded-full px-2 py-0.5 font-medium ${
                                    diagnostics.is_grounded
                                        ? "bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-300"
                                        : "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300"
                                }`}
                            >
                                {diagnostics.is_grounded
                                    ? "Grounded in Sources"
                                    : "Zero Confident Evidence"}
                            </span>
                        </div>
                    </div>
                )}

                {/* Answer section */}
                {answer && (
                    <div className="mt-6 rounded-xl border border-indigo-100 bg-indigo-50/30 p-6 shadow-sm dark:border-indigo-900/30 dark:bg-indigo-950/20">
                        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-indigo-900 dark:text-indigo-300">
                            Grounded AI Response
                        </h2>
                        <div className="prose prose-sm max-w-none text-gray-800 dark:text-gray-200 whitespace-pre-wrap leading-relaxed">
                            {answer}
                        </div>
                    </div>
                )}

                {/* Citations section */}
                {citations.length > 0 && (
                    <div className="mt-6">
                        <h3 className="mb-4 text-base font-semibold text-gray-900 dark:text-white">
                            Retrieved Source Citations ({citations.length})
                        </h3>
                        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                            {citations.map((cite, idx) => (
                                <div
                                    key={`${cite.document_id}-${cite.chunk_index}`}
                                    className="flex flex-col justify-between rounded-lg border border-gray-200 bg-white p-4 shadow-sm transition-hover hover:border-indigo-300 dark:border-gray-800 dark:bg-gray-800"
                                >
                                    <div>
                                        <div className="flex items-center justify-between text-xs text-gray-500 dark:text-gray-400 mb-2">
                                            <span className="font-semibold text-indigo-600 dark:text-indigo-400">
                                                [{idx + 1}]{" "}
                                                {cite.document_title}
                                            </span>
                                            <span className="rounded bg-gray-100 px-1.5 py-0.5 font-mono text-[10px] dark:bg-gray-700">
                                                Chunk #{cite.chunk_index}
                                            </span>
                                        </div>
                                        <p className="text-xs text-gray-700 dark:text-gray-300 line-clamp-4 font-mono bg-gray-50 dark:bg-gray-900 p-2 rounded border border-gray-100 dark:border-gray-800">
                                            {cite.snippet}
                                        </p>
                                    </div>
                                    <div className="mt-3 flex items-center justify-between border-t border-gray-100 pt-2 text-[11px] text-gray-400 dark:border-gray-700">
                                        <span>
                                            Score: {cite.similarity_score}
                                        </span>
                                        <span className="font-mono truncate max-w-[150px]">
                                            ID: {cite.document_id.slice(0, 8)}
                                            ...
                                        </span>
                                    </div>
                                </div>
                            ))}
                        </div>
                    </div>
                )}
            </div>
        </AppShell>
    );
}
