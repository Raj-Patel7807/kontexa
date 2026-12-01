"use client";

import * as React from "react";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { getCurrentUserApi, getCsrfTokenApi, UserProfile } from "../lib/auth";
import {
    listWorkspacesApi,
    listProjectsApi,
    WorkspaceItem,
} from "../lib/workspaces";
import {
    listContextNodesApi,
    getContextNodeDetailApi,
    syncLinearAndGitHubApi,
    queryCrossSourceContextApi,
    ContextNodeItem,
    ContextNodeWithRelations,
    CrossSourceQueryResponse,
} from "../lib/context_graph";
import { AppShell } from "@/components/app-shell";
import { Button, Badge, Skeleton } from "@/components/ui";

export default function ContextGraphPage() {
    const router = useRouter();
    const [user, setUser] = useState<UserProfile | null>(null);
    const [csrfToken, setCsrfToken] = useState<string>("");
    const [workspaces, setWorkspaces] = useState<WorkspaceItem[]>([]);
    const [selectedWorkspace, setSelectedWorkspace] =
        useState<WorkspaceItem | null>(null);
    const [selectedProjectId, setSelectedProjectId] = useState<string>("");

    const [nodes, setNodes] = useState<ContextNodeItem[]>([]);
    const [selectedNode, setSelectedNode] =
        useState<ContextNodeWithRelations | null>(null);
    const [filterProvider, setFilterProvider] = useState<string>("");

    // Cross-tool search query
    const [searchQuery, setSearchQuery] = useState("timing leak auth");
    const [queryResult, setQueryResult] =
        useState<CrossSourceQueryResponse | null>(null);

    const [loading, setLoading] = useState(true);
    const [syncing, setSyncing] = useState(false);
    const [searching, setSearching] = useState(false);
    const [errorMsg, setErrorMsg] = useState<string | null>(null);
    const [successMsg, setSuccessMsg] = useState<string | null>(null);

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
                    if (pList.length > 0) {
                        setSelectedProjectId(pList[0].id);
                    }
                    const nodeList = await listContextNodesApi(first.id);
                    if (!mounted) return;
                    setNodes(nodeList);
                    if (nodeList.length > 0) {
                        const detail = await getContextNodeDetailApi(
                            first.id,
                            nodeList[0].id,
                        );
                        if (mounted) setSelectedNode(detail);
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

    const loadNodes = async (wsId: string, providerFilter?: string) => {
        try {
            const nodeList = await listContextNodesApi(wsId, {
                provider: providerFilter || undefined,
            });
            setNodes(nodeList);
            if (nodeList.length > 0) {
                const detail = await getContextNodeDetailApi(
                    wsId,
                    nodeList[0].id,
                );
                setSelectedNode(detail);
            } else {
                setSelectedNode(null);
            }
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error ? err.message : "Failed to load nodes",
            );
        }
    };

    const handleWorkspaceChange = async (ws: WorkspaceItem) => {
        setSelectedWorkspace(ws);
        try {
            const pList = await listProjectsApi(ws.id);
            if (pList.length > 0) setSelectedProjectId(pList[0].id);
            await loadNodes(ws.id, filterProvider);
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error
                    ? err.message
                    : "Failed to switch workspace",
            );
        }
    };

    const handleSelectNode = async (nodeId: string) => {
        if (!selectedWorkspace) return;
        try {
            const detail = await getContextNodeDetailApi(
                selectedWorkspace.id,
                nodeId,
            );
            setSelectedNode(detail);
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error
                    ? err.message
                    : "Failed to fetch node detail",
            );
        }
    };

    const handleSyncLinearAndGitHub = async () => {
        if (!selectedWorkspace || !selectedProjectId) {
            setErrorMsg("Please select a workspace and project to sync.");
            return;
        }
        setSyncing(true);
        setErrorMsg(null);
        setSuccessMsg(null);
        try {
            const res = await syncLinearAndGitHubApi(
                selectedWorkspace.id,
                selectedProjectId,
                csrfToken,
            );
            setSuccessMsg(
                `Successfully correlated Linear & GitHub! Synced ${res.nodes_synced} nodes and established ${res.edges_created} explainable relations.`,
            );
            await loadNodes(selectedWorkspace.id, filterProvider);
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error
                    ? err.message
                    : "Failed to sync Linear & GitHub",
            );
        } finally {
            setSyncing(false);
        }
    };

    const handleCrossSourceQuery = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!selectedWorkspace || !searchQuery.trim()) return;
        setSearching(true);
        setErrorMsg(null);
        try {
            const res = await queryCrossSourceContextApi(
                selectedWorkspace.id,
                searchQuery,
                csrfToken,
                selectedProjectId || undefined,
            );
            setQueryResult(res);
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error ? err.message : "Query execution failed",
            );
        } finally {
            setSearching(false);
        }
    };

    return (
        <AppShell
            user={user || ({ id: "", email: "", name: "" } as UserProfile)}
            workspaces={workspaces}
            currentWorkspace={selectedWorkspace}
            onSelectWorkspace={handleWorkspaceChange}
            onOpenCreateWorkspace={() => {}}
            csrfToken={csrfToken}
        >
            <div className="p-6 max-w-7xl mx-auto space-y-6">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                    <div>
                        <h1 className="text-2xl font-bold tracking-tight text-white">
                            Cross-Tool Context Graph
                        </h1>
                        <p className="text-sm text-slate-400 mt-1">
                            Normalized artifact graph connecting GitHub code/PRs
                            with Linear project management issues.
                        </p>
                    </div>
                    <div className="flex items-center gap-2">
                        <Button
                            variant="outline"
                            onClick={handleSyncLinearAndGitHub}
                            disabled={syncing || !selectedProjectId}
                            className="bg-indigo-950/40 border-indigo-700/80 text-indigo-300 hover:bg-indigo-900/60"
                        >
                            {syncing
                                ? "Correlating Sources..."
                                : "Sync & Correlate Linear + GitHub"}
                        </Button>
                    </div>
                </div>

                {errorMsg && (
                    <div className="p-4 rounded-lg bg-red-950/40 border border-red-800/80 text-sm text-red-200">
                        {errorMsg}
                    </div>
                )}

                {successMsg && (
                    <div className="p-4 rounded-lg bg-emerald-950/40 border border-emerald-800/80 text-sm text-emerald-200">
                        {successMsg}
                    </div>
                )}

                {/* Cross-Tool Unified Inquiry Bar */}
                <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 shadow-sm">
                    <form
                        onSubmit={handleCrossSourceQuery}
                        className="flex flex-col sm:flex-row gap-3"
                    >
                        <input
                            type="text"
                            placeholder="Ask a cross-source question (e.g. 'timing leak auth', 'ENG-101')"
                            className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-4 py-2.5 text-sm text-slate-200 focus:outline-none focus:border-indigo-500 font-mono"
                            value={searchQuery}
                            onChange={(e) => setSearchQuery(e.target.value)}
                        />
                        <Button
                            type="submit"
                            disabled={searching || !searchQuery.trim()}
                            className="bg-indigo-600 hover:bg-indigo-500 text-white"
                        >
                            {searching
                                ? "Searching Graph..."
                                : "Cross-Source Query"}
                        </Button>
                    </form>

                    {/* Inquiry Synthesis Outcome */}
                    {queryResult && (
                        <div className="mt-4 pt-4 border-t border-slate-800 space-y-4">
                            <div className="flex items-center justify-between">
                                <h3 className="text-sm font-semibold text-white">
                                    Synthesized Cross-Source Answer
                                </h3>
                                <Badge
                                    variant={
                                        queryResult.is_grounded
                                            ? "default"
                                            : "warning"
                                    }
                                    className={
                                        queryResult.is_grounded
                                            ? "bg-emerald-950 text-emerald-400 border border-emerald-800"
                                            : ""
                                    }
                                >
                                    {queryResult.is_grounded
                                        ? "Grounded in Citations"
                                        : "Refused / Ungrounded"}
                                </Badge>
                            </div>

                            <div className="bg-slate-950 border border-slate-800/80 rounded-lg p-4 text-sm text-slate-200 whitespace-pre-line leading-relaxed">
                                {queryResult.synthesized_answer}
                            </div>

                            {/* Citations from both tools */}
                            <div>
                                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
                                    Retrieved Provenance Citations (
                                    {queryResult.sources_cited.length})
                                </h4>
                                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                                    {queryResult.sources_cited.map(
                                        (cite, i) => (
                                            <div
                                                key={i}
                                                className="p-3 rounded-lg bg-slate-950 border border-slate-800/80 flex flex-col justify-between"
                                            >
                                                <div>
                                                    <div className="flex items-center justify-between mb-1.5">
                                                        <Badge
                                                            variant="outline"
                                                            className={
                                                                cite.provider ===
                                                                "github"
                                                                    ? "text-indigo-400 border-indigo-800"
                                                                    : "text-amber-400 border-amber-800"
                                                            }
                                                        >
                                                            {cite.provider} ·{" "}
                                                            {cite.node_type}
                                                        </Badge>
                                                        <span className="text-[11px] font-mono text-slate-400">
                                                            {cite.source_id}
                                                        </span>
                                                    </div>
                                                    <h5 className="text-xs font-medium text-slate-200 mb-1">
                                                        {cite.title}
                                                    </h5>
                                                    <p className="text-[11px] text-slate-400 line-clamp-2">
                                                        {cite.snippet}
                                                    </p>
                                                </div>
                                                {cite.url && (
                                                    <a
                                                        href={cite.url}
                                                        target="_blank"
                                                        rel="noopener noreferrer"
                                                        className="mt-2 text-xs text-indigo-400 hover:text-indigo-300 inline-flex items-center gap-1"
                                                    >
                                                        View source
                                                        <svg
                                                            className="w-3 h-3"
                                                            fill="none"
                                                            viewBox="0 0 24 24"
                                                            stroke="currentColor"
                                                        >
                                                            <path
                                                                strokeLinecap="round"
                                                                strokeLinejoin="round"
                                                                strokeWidth={2}
                                                                d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"
                                                            />
                                                        </svg>
                                                    </a>
                                                )}
                                            </div>
                                        ),
                                    )}
                                </div>
                            </div>
                        </div>
                    )}
                </div>

                {/* Graph Explorer Grid */}
                {loading ? (
                    <div className="space-y-4">
                        <Skeleton className="h-10 w-full bg-slate-800" />
                        <Skeleton className="h-64 w-full bg-slate-800" />
                    </div>
                ) : (
                    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                        {/* Left Column: Normalized Artifact Nodes List */}
                        <div className="lg:col-span-1 bg-slate-900 border border-slate-800 rounded-xl p-4 space-y-3">
                            <div className="flex items-center justify-between pb-2 border-b border-slate-800">
                                <h2 className="text-sm font-semibold text-white">
                                    Graph Nodes ({nodes.length})
                                </h2>
                                <select
                                    className="bg-slate-950 border border-slate-800 rounded px-2 py-1 text-xs text-slate-300"
                                    value={filterProvider}
                                    onChange={(e) => {
                                        setFilterProvider(e.target.value);
                                        if (selectedWorkspace)
                                            loadNodes(
                                                selectedWorkspace.id,
                                                e.target.value,
                                            );
                                    }}
                                >
                                    <option value="">All Providers</option>
                                    <option value="github">GitHub</option>
                                    <option value="linear">Linear</option>
                                </select>
                            </div>

                            {nodes.length === 0 ? (
                                <div className="py-8 text-center text-xs text-slate-400">
                                    No normalized context nodes found. Click
                                    Sync & Correlate above to ingest.
                                </div>
                            ) : (
                                <div className="space-y-2 max-h-[500px] overflow-y-auto pr-1">
                                    {nodes.map((node) => (
                                        <button
                                            key={node.id}
                                            onClick={() =>
                                                handleSelectNode(node.id)
                                            }
                                            className={`w-full text-left p-3 rounded-lg border transition-colors ${
                                                selectedNode?.id === node.id
                                                    ? "bg-indigo-950/40 border-indigo-700/80"
                                                    : "bg-slate-950/60 border-slate-800/80 hover:bg-slate-950"
                                            }`}
                                        >
                                            <div className="flex items-center justify-between gap-2 mb-1">
                                                <Badge
                                                    variant="outline"
                                                    className={
                                                        node.provider ===
                                                        "github"
                                                            ? "text-indigo-400 border-indigo-800 text-[10px]"
                                                            : "text-amber-400 border-amber-800 text-[10px]"
                                                    }
                                                >
                                                    {node.provider} ·{" "}
                                                    {node.node_type}
                                                </Badge>
                                                <span className="text-[10px] font-mono text-slate-400 truncate max-w-[100px]">
                                                    {node.source_id}
                                                </span>
                                            </div>
                                            <h3 className="text-xs font-medium text-slate-200 line-clamp-1">
                                                {node.title}
                                            </h3>
                                            {node.summary && (
                                                <p className="text-[11px] text-slate-400 line-clamp-1 mt-0.5">
                                                    {node.summary}
                                                </p>
                                            )}
                                        </button>
                                    ))}
                                </div>
                            )}
                        </div>

                        {/* Right Column: Node Details & Explainable Relationships */}
                        <div className="lg:col-span-2 space-y-4">
                            {selectedNode ? (
                                <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-5">
                                    <div className="flex items-center justify-between border-b border-slate-800 pb-3">
                                        <div>
                                            <div className="flex items-center gap-2 mb-1">
                                                <Badge
                                                    variant="outline"
                                                    className={
                                                        selectedNode.provider ===
                                                        "github"
                                                            ? "text-indigo-400 border-indigo-800"
                                                            : "text-amber-400 border-amber-800"
                                                    }
                                                >
                                                    {selectedNode.provider}
                                                </Badge>
                                                <Badge
                                                    variant="outline"
                                                    className="text-slate-300 border-slate-700"
                                                >
                                                    {selectedNode.node_type}
                                                </Badge>
                                                <span className="text-xs font-mono text-slate-400">
                                                    Source ID:{" "}
                                                    {selectedNode.source_id}
                                                </span>
                                            </div>
                                            <h2 className="text-lg font-bold text-white">
                                                {selectedNode.title}
                                            </h2>
                                        </div>
                                        {selectedNode.url && (
                                            <a
                                                href={selectedNode.url}
                                                target="_blank"
                                                rel="noopener noreferrer"
                                                className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 inline-flex items-center gap-1.5"
                                            >
                                                Open Source
                                                <svg
                                                    className="w-3.5 h-3.5"
                                                    fill="none"
                                                    viewBox="0 0 24 24"
                                                    stroke="currentColor"
                                                >
                                                    <path
                                                        strokeLinecap="round"
                                                        strokeLinejoin="round"
                                                        strokeWidth={2}
                                                        d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"
                                                    />
                                                </svg>
                                            </a>
                                        )}
                                    </div>

                                    {selectedNode.summary && (
                                        <div>
                                            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                                                Artifact Summary
                                            </h3>
                                            <div className="bg-slate-950 p-3 rounded-lg border border-slate-800 text-xs text-slate-300">
                                                {selectedNode.summary}
                                            </div>
                                        </div>
                                    )}

                                    {/* Explainable Semantic Relations */}
                                    <div className="space-y-3">
                                        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                            Why Are Artifacts Related?
                                            (Explainable Directed Edges)
                                        </h3>

                                        {selectedNode.outgoing_relations
                                            .length === 0 &&
                                        selectedNode.incoming_relations
                                            .length === 0 ? (
                                            <p className="text-xs text-slate-400 italic bg-slate-950 p-3 rounded-lg border border-slate-800/80">
                                                No semantic edges connected to
                                                this node yet.
                                            </p>
                                        ) : (
                                            <div className="space-y-2">
                                                {selectedNode.outgoing_relations.map(
                                                    (rel) => (
                                                        <div
                                                            key={rel.id}
                                                            className="p-3 rounded-lg bg-slate-950 border border-slate-800 space-y-1.5"
                                                        >
                                                            <div className="flex items-center justify-between">
                                                                <span className="text-xs font-medium text-indigo-400">
                                                                    ➔{" "}
                                                                    {rel.relation_type.toUpperCase()}
                                                                </span>
                                                                <span className="text-[11px] font-mono text-emerald-400">
                                                                    {(
                                                                        rel.confidence *
                                                                        100
                                                                    ).toFixed(
                                                                        0,
                                                                    )}
                                                                    % confidence
                                                                </span>
                                                            </div>
                                                            <p className="text-xs text-slate-300 font-mono bg-slate-900 p-2 rounded border border-slate-800/60">
                                                                {
                                                                    rel.explanation
                                                                }
                                                            </p>
                                                            {rel.target_node && (
                                                                <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
                                                                    <span>
                                                                        Target:
                                                                    </span>
                                                                    <Badge
                                                                        variant="outline"
                                                                        className="text-[10px] py-0"
                                                                    >
                                                                        {
                                                                            rel
                                                                                .target_node
                                                                                .provider
                                                                        }
                                                                        :
                                                                        {
                                                                            rel
                                                                                .target_node
                                                                                .source_id
                                                                        }
                                                                    </Badge>
                                                                    <span className="text-slate-300 truncate">
                                                                        {
                                                                            rel
                                                                                .target_node
                                                                                .title
                                                                        }
                                                                    </span>
                                                                </div>
                                                            )}
                                                        </div>
                                                    ),
                                                )}

                                                {selectedNode.incoming_relations.map(
                                                    (rel) => (
                                                        <div
                                                            key={rel.id}
                                                            className="p-3 rounded-lg bg-slate-950 border border-slate-800 space-y-1.5"
                                                        >
                                                            <div className="flex items-center justify-between">
                                                                <span className="text-xs font-medium text-amber-400">
                                                                    ⬅ INCOMING{" "}
                                                                    {rel.relation_type.toUpperCase()}
                                                                </span>
                                                                <span className="text-[11px] font-mono text-emerald-400">
                                                                    {(
                                                                        rel.confidence *
                                                                        100
                                                                    ).toFixed(
                                                                        0,
                                                                    )}
                                                                    % confidence
                                                                </span>
                                                            </div>
                                                            <p className="text-xs text-slate-300 font-mono bg-slate-900 p-2 rounded border border-slate-800/60">
                                                                {
                                                                    rel.explanation
                                                                }
                                                            </p>
                                                            {rel.source_node && (
                                                                <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
                                                                    <span>
                                                                        Origin:
                                                                    </span>
                                                                    <Badge
                                                                        variant="outline"
                                                                        className="text-[10px] py-0"
                                                                    >
                                                                        {
                                                                            rel
                                                                                .source_node
                                                                                .provider
                                                                        }
                                                                        :
                                                                        {
                                                                            rel
                                                                                .source_node
                                                                                .source_id
                                                                        }
                                                                    </Badge>
                                                                    <span className="text-slate-300 truncate">
                                                                        {
                                                                            rel
                                                                                .source_node
                                                                                .title
                                                                        }
                                                                    </span>
                                                                </div>
                                                            )}
                                                        </div>
                                                    ),
                                                )}
                                            </div>
                                        )}
                                    </div>
                                </div>
                            ) : (
                                <div className="bg-slate-900 border border-slate-800 rounded-xl p-12 text-center text-slate-400 text-sm">
                                    Select an artifact node on the left to
                                    inspect its cross-tool graph edges and
                                    semantic explanations.
                                </div>
                            )}
                        </div>
                    </div>
                )}
            </div>
        </AppShell>
    );
}
