"use client";

import * as React from "react";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { getCurrentUserApi, getCsrfTokenApi, UserProfile } from "../lib/auth";
import {
    listWorkspacesApi,
    listProjectsApi,
    WorkspaceItem,
    ProjectItem,
} from "../lib/workspaces";
import {
    searchCodebaseApi,
    askCodebaseQuestionApi,
    CodeCitation,
    CodeAnswerResponse,
} from "../lib/code";
import { AppShell } from "@/components/app-shell";
import { Button, Badge, Skeleton } from "@/components/ui";

export default function CodeIntelligencePage() {
    const router = useRouter();
    const [user, setUser] = useState<UserProfile | null>(null);
    const [csrfToken, setCsrfToken] = useState<string>("");
    const [workspaces, setWorkspaces] = useState<WorkspaceItem[]>([]);
    const [selectedWorkspace, setSelectedWorkspace] =
        useState<WorkspaceItem | null>(null);
    const [projects, setProjects] = useState<ProjectItem[]>([]);
    const [selectedProjectId, setSelectedProjectId] = useState<string>("");

    const [activeTab, setActiveTab] = useState<"search" | "qa">("search");
    const [searchQuery, setSearchQuery] = useState("");
    const [symbolFilter, setSymbolFilter] = useState("");
    const [filePattern, setFilePattern] = useState("");
    const [qaQuestion, setQaQuestion] = useState("");

    const [loading, setLoading] = useState(true);
    const [submitting, setSubmitting] = useState(false);
    const [errorMsg, setErrorMsg] = useState<string | null>(null);

    // Search Results
    const [searchResults, setSearchResults] = useState<CodeCitation[]>([]);
    const [hasSearched, setHasSearched] = useState(false);

    // Q&A Result
    const [qaResult, setQaResult] = useState<CodeAnswerResponse | null>(null);

    // Initialize user & workspaces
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
                    const first = wsList[0];
                    setSelectedWorkspace(first);
                    const pList = await listProjectsApi(first.id);
                    if (!mounted) return;
                    setProjects(pList);
                    if (pList.length > 0) {
                        setSelectedProjectId(pList[0].id);
                    }
                }
            } catch (err: unknown) {
                if (!mounted) return;
                setErrorMsg(
                    err instanceof Error
                        ? err.message
                        : "Initialization failed",
                );
            } finally {
                if (mounted) setLoading(false);
            }
        }
        init();
        return () => {
            mounted = false;
        };
    }, [router]);

    // Handle Workspace Switch
    const handleWorkspaceChange = async (ws: WorkspaceItem) => {
        setSelectedWorkspace(ws);
        try {
            const pList = await listProjectsApi(ws.id);
            setProjects(pList);
            if (pList.length > 0) {
                setSelectedProjectId(pList[0].id);
            } else {
                setSelectedProjectId("");
            }
            setSearchResults([]);
            setQaResult(null);
            setHasSearched(false);
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error ? err.message : "Failed to load projects",
            );
        }
    };

    // Perform Semantic & Symbol Search
    const handleSearch = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!selectedWorkspace || !selectedProjectId || !searchQuery.trim())
            return;

        setSubmitting(true);
        setErrorMsg(null);
        try {
            const resp = await searchCodebaseApi(
                selectedWorkspace.id,
                selectedProjectId,
                {
                    query: searchQuery.trim(),
                    symbol_name: symbolFilter.trim() || undefined,
                    file_pattern: filePattern.trim() || undefined,
                    top_k: 15,
                },
                csrfToken,
            );
            setSearchResults(resp.citations);
            setHasSearched(true);
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error ? err.message : "Code search failed",
            );
        } finally {
            setSubmitting(false);
        }
    };

    // Ask Codebase Question
    const handleAskQuestion = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!selectedWorkspace || !selectedProjectId || !qaQuestion.trim())
            return;

        setSubmitting(true);
        setErrorMsg(null);
        try {
            const resp = await askCodebaseQuestionApi(
                selectedWorkspace.id,
                selectedProjectId,
                {
                    question: qaQuestion.trim(),
                    top_k: 10,
                },
                csrfToken,
            );
            setQaResult(resp);
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error
                    ? err.message
                    : "Codebase Q&A query failed",
            );
        } finally {
            setSubmitting(false);
        }
    };

    if (loading || !user) {
        return (
            <div className="flex h-screen items-center justify-center bg-slate-950 p-6">
                <div className="w-full max-w-md space-y-4">
                    <Skeleton className="h-8 w-3/4 bg-slate-800" />
                    <Skeleton className="h-32 w-full bg-slate-900" />
                </div>
            </div>
        );
    }

    return (
        <AppShell
            user={user}
            workspaces={workspaces}
            currentWorkspace={selectedWorkspace}
            onSelectWorkspace={handleWorkspaceChange}
            onOpenCreateWorkspace={() => router.push("/workspaces")}
            csrfToken={csrfToken}
        >
            <div className="max-w-6xl mx-auto p-6 space-y-6">
                {/* Top Header */}
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-800">
                    <div>
                        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
                            <span className="p-1.5 rounded-lg bg-indigo-600/20 text-indigo-400 font-mono text-lg">
                                &lt;/&gt;
                            </span>
                            Code Intelligence &amp; Repository Search
                        </h1>
                        <p className="text-sm text-slate-400 mt-1">
                            Language-aware AST parsing, symbol indexing, and
                            commit-grounded codebase Q&amp;A.
                        </p>
                    </div>

                    {/* Project Selector */}
                    <div className="flex items-center gap-3">
                        <label className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
                            Project:
                        </label>
                        <select
                            value={selectedProjectId}
                            onChange={(e) => {
                                setSelectedProjectId(e.target.value);
                                setSearchResults([]);
                                setQaResult(null);
                                setHasSearched(false);
                            }}
                            disabled={projects.length === 0}
                            className="bg-slate-900 border border-slate-800 text-xs text-slate-200 rounded-lg px-3 py-1.5 focus:outline-none focus:border-indigo-500"
                        >
                            {projects.map((p) => (
                                <option key={p.id} value={p.id}>
                                    {p.name}
                                </option>
                            ))}
                            {projects.length === 0 && (
                                <option value="">No projects available</option>
                            )}
                        </select>
                    </div>
                </div>

                {/* Global Notifications */}
                {errorMsg && (
                    <div className="p-3 text-sm bg-rose-950/50 border border-rose-800/80 text-rose-300 rounded-lg flex items-center justify-between">
                        <span>{errorMsg}</span>
                        <button
                            onClick={() => setErrorMsg(null)}
                            className="text-rose-400 hover:text-rose-200 ml-2"
                        >
                            ✕
                        </button>
                    </div>
                )}

                {/* Tab Selector */}
                <div className="flex border-b border-slate-800 space-x-4">
                    <button
                        onClick={() => setActiveTab("search")}
                        className={`pb-3 text-sm font-medium transition-colors border-b-2 flex items-center gap-2 ${
                            activeTab === "search"
                                ? "border-indigo-500 text-indigo-400"
                                : "border-transparent text-slate-400 hover:text-slate-200"
                        }`}
                    >
                        <span>Semantic &amp; Symbol Search</span>
                    </button>
                    <button
                        onClick={() => setActiveTab("qa")}
                        className={`pb-3 text-sm font-medium transition-colors border-b-2 flex items-center gap-2 ${
                            activeTab === "qa"
                                ? "border-indigo-500 text-indigo-400"
                                : "border-transparent text-slate-400 hover:text-slate-200"
                        }`}
                    >
                        <span>Ask Codebase</span>
                        <Badge
                            variant="default"
                            className="text-[10px] bg-indigo-900/60 text-indigo-300 border-indigo-700"
                        >
                            Grounded Q&amp;A
                        </Badge>
                    </button>
                </div>

                {/* TAB 1: Semantic & Symbol Search */}
                {activeTab === "search" && (
                    <div className="space-y-6">
                        <form
                            onSubmit={handleSearch}
                            className="p-5 bg-slate-900/60 border border-slate-800 rounded-xl space-y-4"
                        >
                            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                                <div className="md:col-span-3">
                                    <label className="block text-xs font-semibold text-slate-300 mb-1">
                                        Search Query / Semantic Intent
                                    </label>
                                    <input
                                        type="text"
                                        value={searchQuery}
                                        onChange={(e) =>
                                            setSearchQuery(e.target.value)
                                        }
                                        placeholder="e.g. where is authentication handled? or user session validation"
                                        required
                                        className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500"
                                    />
                                </div>
                                <div>
                                    <label className="block text-xs font-semibold text-slate-400 mb-1">
                                        Symbol Name (Function / Class)
                                    </label>
                                    <input
                                        type="text"
                                        value={symbolFilter}
                                        onChange={(e) =>
                                            setSymbolFilter(e.target.value)
                                        }
                                        placeholder="e.g. validate_session or AuthService"
                                        className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500 font-mono text-xs"
                                    />
                                </div>
                                <div>
                                    <label className="block text-xs font-semibold text-slate-400 mb-1">
                                        File Path Pattern
                                    </label>
                                    <input
                                        type="text"
                                        value={filePattern}
                                        onChange={(e) =>
                                            setFilePattern(e.target.value)
                                        }
                                        placeholder="e.g. backend/ or .py"
                                        className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500 font-mono text-xs"
                                    />
                                </div>
                                <div className="flex items-end">
                                    <Button
                                        type="submit"
                                        disabled={
                                            submitting ||
                                            !searchQuery.trim() ||
                                            !selectedProjectId
                                        }
                                        className="w-full bg-indigo-600 hover:bg-indigo-500 text-white font-medium text-sm py-2"
                                    >
                                        {submitting
                                            ? "Searching Codebase..."
                                            : "Search Code"}
                                    </Button>
                                </div>
                            </div>
                        </form>

                        {/* Results Grid */}
                        <div className="space-y-4">
                            <div className="flex items-center justify-between">
                                <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
                                    Search Citations{" "}
                                    {hasSearched &&
                                        `(${searchResults.length} matches)`}
                                </h2>
                            </div>

                            {hasSearched && searchResults.length === 0 && (
                                <div className="p-8 text-center bg-slate-900/30 border border-slate-800 rounded-xl text-slate-500 text-sm">
                                    No indexed code chunks matched the query or
                                    active filters.
                                </div>
                            )}

                            <div className="grid grid-cols-1 gap-4">
                                {searchResults.map((citation, idx) => (
                                    <div
                                        key={`${citation.file_path}-${citation.line_start}-${idx}`}
                                        className="p-4 bg-slate-900/40 border border-slate-800 rounded-xl space-y-3 hover:border-slate-700 transition-colors"
                                    >
                                        <div className="flex flex-wrap items-center justify-between gap-2">
                                            <div className="flex items-center gap-2 font-mono text-xs text-indigo-400">
                                                <span className="font-semibold text-white">
                                                    {citation.file_path}
                                                </span>
                                                <span className="text-slate-500">
                                                    :
                                                </span>
                                                <span className="bg-slate-800 px-1.5 py-0.5 rounded text-indigo-300">
                                                    Lines {citation.line_start}–
                                                    {citation.line_end}
                                                </span>
                                                {citation.language && (
                                                    <Badge
                                                        variant="default"
                                                        className="text-[10px] bg-slate-800 text-slate-300"
                                                    >
                                                        {citation.language}
                                                    </Badge>
                                                )}
                                            </div>
                                            <div className="flex items-center gap-2">
                                                {citation.commit_sha && (
                                                    <span className="text-[11px] font-mono text-slate-500">
                                                        commit{" "}
                                                        {citation.commit_sha.slice(
                                                            0,
                                                            7,
                                                        )}
                                                    </span>
                                                )}
                                                <span className="text-[11px] font-mono text-emerald-400 bg-emerald-950/60 px-2 py-0.5 rounded border border-emerald-800/40">
                                                    score{" "}
                                                    {(
                                                        citation.similarity_score *
                                                        100
                                                    ).toFixed(0)}
                                                    %
                                                </span>
                                            </div>
                                        </div>

                                        {/* Extracted Symbols */}
                                        {citation.symbols.length > 0 && (
                                            <div className="flex flex-wrap items-center gap-1.5">
                                                <span className="text-[11px] text-slate-400">
                                                    Symbols:
                                                </span>
                                                {citation.symbols.map((sym) => (
                                                    <span
                                                        key={sym}
                                                        className="text-[11px] font-mono bg-indigo-950/60 text-indigo-300 border border-indigo-800/50 px-1.5 py-0.5 rounded"
                                                    >
                                                        {sym}
                                                    </span>
                                                ))}
                                            </div>
                                        )}

                                        {/* Snippet Viewer */}
                                        <div className="relative group">
                                            <pre className="p-3 bg-slate-950 rounded-lg text-xs font-mono text-slate-200 overflow-x-auto max-h-48 border border-slate-800/80">
                                                <code>
                                                    {citation.code_snippet}
                                                </code>
                                            </pre>
                                        </div>
                                    </div>
                                ))}
                            </div>
                        </div>
                    </div>
                )}

                {/* TAB 2: Ask Codebase Grounded Q&A */}
                {activeTab === "qa" && (
                    <div className="space-y-6">
                        <form
                            onSubmit={handleAskQuestion}
                            className="p-5 bg-slate-900/60 border border-slate-800 rounded-xl space-y-4"
                        >
                            <div>
                                <label className="block text-xs font-semibold text-slate-300 mb-1">
                                    Ask a Question About the Codebase
                                </label>
                                <div className="flex gap-2">
                                    <input
                                        type="text"
                                        value={qaQuestion}
                                        onChange={(e) =>
                                            setQaQuestion(e.target.value)
                                        }
                                        placeholder="e.g. How does the user session validation work and what errors are raised?"
                                        required
                                        className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500"
                                    />
                                    <Button
                                        type="submit"
                                        disabled={
                                            submitting ||
                                            !qaQuestion.trim() ||
                                            !selectedProjectId
                                        }
                                        className="bg-indigo-600 hover:bg-indigo-500 text-white font-medium text-sm px-6 py-2 shrink-0"
                                    >
                                        {submitting
                                            ? "Analyzing Code..."
                                            : "Ask Question"}
                                    </Button>
                                </div>
                            </div>
                        </form>

                        {/* Answer Display */}
                        {qaResult && (
                            <div className="space-y-6">
                                <div className="p-5 bg-slate-900/50 border border-slate-800 rounded-xl space-y-3">
                                    <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
                                        <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                            Grounded Answer
                                        </span>
                                        <Badge
                                            variant="default"
                                            className={`text-[10px] ${
                                                qaResult.grounded
                                                    ? "bg-emerald-950 text-emerald-300 border-emerald-800"
                                                    : "bg-amber-950 text-amber-300 border-amber-800"
                                            }`}
                                        >
                                            {qaResult.grounded
                                                ? "Verified Grounded"
                                                : "Partial Evidence"}
                                        </Badge>
                                    </div>
                                    <div className="text-sm text-slate-200 leading-relaxed whitespace-pre-wrap">
                                        {qaResult.answer}
                                    </div>
                                </div>

                                {/* Grounding Source Citations */}
                                <div className="space-y-3">
                                    <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                        Source Citations (
                                        {qaResult.citations.length} files
                                        referenced)
                                    </h3>
                                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                                        {qaResult.citations.map((cite, idx) => (
                                            <div
                                                key={idx}
                                                className="p-3 bg-slate-900/40 border border-slate-800 rounded-lg space-y-2 hover:border-slate-700 transition-colors"
                                            >
                                                <div className="flex items-center justify-between text-xs font-mono">
                                                    <span className="font-semibold text-indigo-400 truncate max-w-[240px]">
                                                        {cite.file_path}
                                                    </span>
                                                    <span className="text-slate-400">
                                                        Lines {cite.line_start}–
                                                        {cite.line_end}
                                                    </span>
                                                </div>
                                                {cite.symbols.length > 0 && (
                                                    <div className="flex flex-wrap gap-1">
                                                        {cite.symbols.map(
                                                            (sym) => (
                                                                <span
                                                                    key={sym}
                                                                    className="text-[10px] font-mono bg-slate-800 text-slate-300 px-1 py-0.5 rounded"
                                                                >
                                                                    {sym}
                                                                </span>
                                                            ),
                                                        )}
                                                    </div>
                                                )}
                                                <pre className="p-2 bg-slate-950 rounded text-[11px] font-mono text-slate-400 overflow-x-auto max-h-24">
                                                    <code>
                                                        {cite.code_snippet}
                                                    </code>
                                                </pre>
                                            </div>
                                        ))}
                                    </div>
                                </div>
                            </div>
                        )}
                    </div>
                )}
            </div>
        </AppShell>
    );
}
