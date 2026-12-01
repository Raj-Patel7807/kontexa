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
    explainCodeWorkflowApi,
    explainArchitectureWorkflowApi,
    investigateBugWorkflowApi,
    suggestTestsWorkflowApi,
    reviewDiffWorkflowApi,
    WorkflowResultResponse,
    WorkflowType,
} from "../lib/workflows";
import { AppShell } from "@/components/app-shell";
import { Button, Badge, Skeleton } from "@/components/ui";

export default function WorkflowsPage() {
    const router = useRouter();
    const [user, setUser] = useState<UserProfile | null>(null);
    const [csrfToken, setCsrfToken] = useState<string>("");
    const [workspaces, setWorkspaces] = useState<WorkspaceItem[]>([]);
    const [selectedWorkspace, setSelectedWorkspace] =
        useState<WorkspaceItem | null>(null);
    const [projects, setProjects] = useState<ProjectItem[]>([]);
    const [selectedProjectId, setSelectedProjectId] = useState<string>("");

    const [activeWorkflow, setActiveWorkflow] =
        useState<WorkflowType>("explain_code");
    const [loading, setLoading] = useState(true);
    const [submitting, setSubmitting] = useState(false);
    const [errorMsg, setErrorMsg] = useState<string | null>(null);
    const [result, setResult] = useState<WorkflowResultResponse | null>(null);

    // Form states
    // Explain Code
    const [codeSnippet, setCodeSnippet] = useState("");
    const [codeFilePath, setCodeFilePath] = useState("");

    // Explain Architecture
    const [architectureTopic, setArchitectureTopic] = useState("");
    const [architectureDepth, setArchitectureDepth] = useState<
        "standard" | "high_level" | "in_depth"
    >("standard");

    // Investigate Bug
    const [bugTrace, setBugTrace] = useState("");
    const [bugObserved, setBugObserved] = useState("");

    // Suggest Tests
    const [testTarget, setTestTarget] = useState("");
    const [testFramework, setTestFramework] = useState("pytest");
    const [testInlineSource, setTestInlineSource] = useState("");

    // Review Diff
    const [diffContent, setDiffContent] = useState("");
    const [diffTitle, setDiffTitle] = useState("");

    // Initialize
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
            setResult(null);
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error ? err.message : "Failed to load projects",
            );
        }
    };

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!selectedWorkspace || !selectedProjectId) return;

        setSubmitting(true);
        setErrorMsg(null);
        setResult(null);

        try {
            let res: WorkflowResultResponse;
            if (activeWorkflow === "explain_code") {
                res = await explainCodeWorkflowApi(
                    selectedWorkspace.id,
                    selectedProjectId,
                    {
                        code_snippet: codeSnippet,
                        file_path: codeFilePath || undefined,
                    },
                    csrfToken,
                );
            } else if (activeWorkflow === "explain_architecture") {
                res = await explainArchitectureWorkflowApi(
                    selectedWorkspace.id,
                    selectedProjectId,
                    {
                        subsystem_or_topic: architectureTopic,
                        depth: architectureDepth,
                    },
                    csrfToken,
                );
            } else if (activeWorkflow === "investigate_bug") {
                res = await investigateBugWorkflowApi(
                    selectedWorkspace.id,
                    selectedProjectId,
                    {
                        error_message_or_trace: bugTrace,
                        observed_behavior: bugObserved,
                    },
                    csrfToken,
                );
            } else if (activeWorkflow === "suggest_tests") {
                res = await suggestTestsWorkflowApi(
                    selectedWorkspace.id,
                    selectedProjectId,
                    {
                        target_file_or_symbol: testTarget,
                        framework: testFramework,
                        source_code: testInlineSource || undefined,
                    },
                    csrfToken,
                );
            } else {
                res = await reviewDiffWorkflowApi(
                    selectedWorkspace.id,
                    selectedProjectId,
                    {
                        diff_content: diffContent,
                        commit_or_pr_title: diffTitle || undefined,
                    },
                    csrfToken,
                );
            }
            setResult(res);
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error
                    ? err.message
                    : "Workflow execution failed",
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

    const confidenceBadgeColor = (conf: string) => {
        switch (conf) {
            case "high":
                return "bg-emerald-950 text-emerald-300 border-emerald-800";
            case "medium":
                return "bg-indigo-950 text-indigo-300 border-indigo-800";
            case "low":
                return "bg-amber-950 text-amber-300 border-amber-800";
            default:
                return "bg-rose-950 text-rose-300 border-rose-800";
        }
    };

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
                {/* Header */}
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-800">
                    <div>
                        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
                            <span className="p-1.5 rounded-lg bg-indigo-600/20 text-indigo-400 font-mono text-lg">
                                ⚡
                            </span>
                            Developer Intelligence Workflows
                        </h1>
                        <p className="text-sm text-slate-400 mt-1">
                            Grounded, multi-step engineering analysis with
                            explicit evidence and separated hypotheses.
                        </p>
                    </div>

                    <div className="flex items-center gap-3">
                        <label className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
                            Project:
                        </label>
                        <select
                            value={selectedProjectId}
                            onChange={(e) => {
                                setSelectedProjectId(e.target.value);
                                setResult(null);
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

                {/* Workflow Tabs */}
                <div className="grid grid-cols-2 md:grid-cols-5 gap-2 border-b border-slate-800 pb-3">
                    {[
                        {
                            id: "explain_code",
                            label: "Explain Code",
                            icon: "🔍",
                        },
                        {
                            id: "explain_architecture",
                            label: "Architecture",
                            icon: "🏛️",
                        },
                        {
                            id: "investigate_bug",
                            label: "Investigate Bug",
                            icon: "🐛",
                        },
                        {
                            id: "suggest_tests",
                            label: "Suggest Tests",
                            icon: "🧪",
                        },
                        { id: "review_diff", label: "Review Diff", icon: "📝" },
                    ].map((tab) => (
                        <button
                            key={tab.id}
                            onClick={() => {
                                setActiveWorkflow(tab.id as WorkflowType);
                                setResult(null);
                            }}
                            className={`p-2.5 rounded-lg text-xs font-medium transition-all text-left flex items-center gap-2 border ${
                                activeWorkflow === tab.id
                                    ? "bg-indigo-600/20 border-indigo-500/80 text-white shadow-sm"
                                    : "bg-slate-900/40 border-slate-800 text-slate-400 hover:text-slate-200 hover:border-slate-700"
                            }`}
                        >
                            <span>{tab.icon}</span>
                            <span className="truncate">{tab.label}</span>
                        </button>
                    ))}
                </div>

                {/* Form Area */}
                <form
                    onSubmit={handleSubmit}
                    className="p-5 bg-slate-900/60 border border-slate-800 rounded-xl space-y-4"
                >
                    {activeWorkflow === "explain_code" && (
                        <div className="space-y-4">
                            <div>
                                <label className="block text-xs font-semibold text-slate-300 mb-1">
                                    File Path (Optional Context Link)
                                </label>
                                <input
                                    type="text"
                                    value={codeFilePath}
                                    onChange={(e) =>
                                        setCodeFilePath(e.target.value)
                                    }
                                    placeholder="e.g. backend/src/kontexa/services/auth.py"
                                    className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500 font-mono text-xs"
                                />
                            </div>
                            <div>
                                <label className="block text-xs font-semibold text-slate-300 mb-1">
                                    Source Code Snippet to Analyze *
                                </label>
                                <textarea
                                    value={codeSnippet}
                                    onChange={(e) =>
                                        setCodeSnippet(e.target.value)
                                    }
                                    placeholder="Paste function, class, or logic block..."
                                    rows={8}
                                    required
                                    className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500 font-mono text-xs"
                                />
                            </div>
                        </div>
                    )}

                    {activeWorkflow === "explain_architecture" && (
                        <div className="space-y-4">
                            <div>
                                <label className="block text-xs font-semibold text-slate-300 mb-1">
                                    Subsystem, Module or Architectural Concept *
                                </label>
                                <input
                                    type="text"
                                    value={architectureTopic}
                                    onChange={(e) =>
                                        setArchitectureTopic(e.target.value)
                                    }
                                    placeholder="e.g. Ingestion Pipeline &amp; Chunking Lifecycle"
                                    required
                                    className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500"
                                />
                            </div>
                            <div>
                                <label className="block text-xs font-semibold text-slate-300 mb-1">
                                    Analysis Depth
                                </label>
                                <select
                                    value={architectureDepth}
                                    onChange={(e) =>
                                        setArchitectureDepth(
                                            e.target.value as
                                                | "standard"
                                                | "high_level"
                                                | "in_depth",
                                        )
                                    }
                                    className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
                                >
                                    <option value="high_level">
                                        High Level (Component Overview)
                                    </option>
                                    <option value="standard">
                                        Standard (Boundaries &amp; Dataflow)
                                    </option>
                                    <option value="in_depth">
                                        In-Depth (Implementation &amp;
                                        Constraints)
                                    </option>
                                </select>
                            </div>
                        </div>
                    )}

                    {activeWorkflow === "investigate_bug" && (
                        <div className="space-y-4">
                            <div>
                                <label className="block text-xs font-semibold text-slate-300 mb-1">
                                    Error Message or Stack Trace *
                                </label>
                                <textarea
                                    value={bugTrace}
                                    onChange={(e) =>
                                        setBugTrace(e.target.value)
                                    }
                                    placeholder="Paste stack trace, HTTP 500 error, or log snippet..."
                                    rows={5}
                                    required
                                    className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500 font-mono text-xs"
                                />
                            </div>
                            <div>
                                <label className="block text-xs font-semibold text-slate-300 mb-1">
                                    Observed vs Expected Behavior *
                                </label>
                                <input
                                    type="text"
                                    value={bugObserved}
                                    onChange={(e) =>
                                        setBugObserved(e.target.value)
                                    }
                                    placeholder="e.g. Expected 200 OK with session cookie, but received 403 CSRF error"
                                    required
                                    className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500"
                                />
                            </div>
                        </div>
                    )}

                    {activeWorkflow === "suggest_tests" && (
                        <div className="space-y-4">
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                                <div>
                                    <label className="block text-xs font-semibold text-slate-300 mb-1">
                                        Target File or Symbol Name *
                                    </label>
                                    <input
                                        type="text"
                                        value={testTarget}
                                        onChange={(e) =>
                                            setTestTarget(e.target.value)
                                        }
                                        placeholder="e.g. AuthService.validate_session or src/auth.py"
                                        required
                                        className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500 font-mono text-xs"
                                    />
                                </div>
                                <div>
                                    <label className="block text-xs font-semibold text-slate-300 mb-1">
                                        Test Framework
                                    </label>
                                    <input
                                        type="text"
                                        value={testFramework}
                                        onChange={(e) =>
                                            setTestFramework(e.target.value)
                                        }
                                        placeholder="pytest, jest, vitest, go test..."
                                        className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500"
                                    />
                                </div>
                            </div>
                            <div>
                                <label className="block text-xs font-semibold text-slate-300 mb-1">
                                    Inline Source Code (Optional if already
                                    indexed in repo)
                                </label>
                                <textarea
                                    value={testInlineSource}
                                    onChange={(e) =>
                                        setTestInlineSource(e.target.value)
                                    }
                                    placeholder="Optional code snippet..."
                                    rows={6}
                                    className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500 font-mono text-xs"
                                />
                            </div>
                        </div>
                    )}

                    {activeWorkflow === "review_diff" && (
                        <div className="space-y-4">
                            <div>
                                <label className="block text-xs font-semibold text-slate-300 mb-1">
                                    Commit Message or PR Title (Optional)
                                </label>
                                <input
                                    type="text"
                                    value={diffTitle}
                                    onChange={(e) =>
                                        setDiffTitle(e.target.value)
                                    }
                                    placeholder="e.g. feat(auth): add rate limiting and session rotation"
                                    className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500"
                                />
                            </div>
                            <div>
                                <label className="block text-xs font-semibold text-slate-300 mb-1">
                                    Git Diff Content (Unified diff format) *
                                </label>
                                <textarea
                                    value={diffContent}
                                    onChange={(e) =>
                                        setDiffContent(e.target.value)
                                    }
                                    placeholder="Paste git diff or patch text (e.g. diff --git a/... b/...)"
                                    rows={8}
                                    required
                                    className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500 font-mono text-xs"
                                />
                            </div>
                        </div>
                    )}

                    <div className="flex justify-end pt-2">
                        <Button
                            type="submit"
                            disabled={submitting || !selectedProjectId}
                            className="bg-indigo-600 hover:bg-indigo-500 text-white font-medium text-sm px-6 py-2"
                        >
                            {submitting
                                ? "Analyzing Workflow..."
                                : "Execute Workflow"}
                        </Button>
                    </div>
                </form>

                {/* Structured Results Display */}
                {result && (
                    <div className="space-y-6">
                        {/* Summary & Confidence Bar */}
                        <div className="p-5 bg-slate-900/50 border border-slate-800 rounded-xl space-y-4">
                            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                                <div className="flex items-center gap-2">
                                    <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                        Workflow Output
                                    </span>
                                    <Badge
                                        variant="default"
                                        className="text-[10px] bg-slate-800 text-slate-300 font-mono"
                                    >
                                        {result.workflow_type}
                                    </Badge>
                                </div>
                                <div className="flex items-center gap-2">
                                    <span className="text-xs text-slate-400">
                                        Confidence:
                                    </span>
                                    <Badge
                                        variant="default"
                                        className={`text-[10px] font-mono ${confidenceBadgeColor(result.confidence)}`}
                                    >
                                        {result.confidence.toUpperCase()}
                                    </Badge>
                                </div>
                            </div>

                            <div>
                                <h3 className="text-sm font-semibold text-white mb-1">
                                    Executive Summary
                                </h3>
                                <p className="text-sm text-slate-300 leading-relaxed">
                                    {result.summary}
                                </p>
                            </div>

                            {result.uncertainty_notes && (
                                <div className="p-3 bg-amber-950/30 border border-amber-800/40 rounded-lg text-xs text-amber-300 flex items-start gap-2">
                                    <span className="shrink-0 text-amber-400">
                                        ⚠️
                                    </span>
                                    <span>
                                        <strong>
                                            Uncertainty / Disclosures:
                                        </strong>{" "}
                                        {result.uncertainty_notes}
                                    </span>
                                </div>
                            )}
                        </div>

                        {/* Static Scanner Honest Reporting */}
                        {result.static_findings.length > 0 && (
                            <div className="p-4 bg-slate-900/40 border border-slate-800 rounded-xl space-y-3">
                                <div className="flex items-center justify-between">
                                    <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300 flex items-center gap-2">
                                        <span>🛡️</span> Static Scanner &amp;
                                        Linter Findings (
                                        {result.static_findings.length})
                                    </h3>
                                    <Badge
                                        variant="default"
                                        className="text-[10px] bg-indigo-950 text-indigo-300 border-indigo-800"
                                    >
                                        Local AST/Rule Detection
                                    </Badge>
                                </div>
                                <div className="grid grid-cols-1 gap-2">
                                    {result.static_findings.map((f, idx) => (
                                        <div
                                            key={idx}
                                            className={`p-2.5 rounded-lg border text-xs font-mono flex items-start justify-between gap-3 ${
                                                f.severity === "error"
                                                    ? "bg-rose-950/30 border-rose-800/50 text-rose-300"
                                                    : f.severity === "warning"
                                                      ? "bg-amber-950/30 border-amber-800/50 text-amber-300"
                                                      : "bg-slate-950 border-slate-800 text-slate-300"
                                            }`}
                                        >
                                            <div>
                                                <div className="font-semibold">
                                                    {f.tool_name} [
                                                    {f.rule_or_check}]
                                                </div>
                                                <div className="text-[11px] opacity-90 mt-0.5">
                                                    {f.message}
                                                </div>
                                            </div>
                                            {f.line_number && (
                                                <span className="shrink-0 bg-slate-800 px-1.5 py-0.5 rounded text-[10px]">
                                                    line {f.line_number}
                                                </span>
                                            )}
                                        </div>
                                    ))}
                                </div>
                            </div>
                        )}

                        {/* Evidence vs Hypotheses Separation */}
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                            {/* Verified Evidence */}
                            <div className="p-4 bg-slate-900/40 border border-emerald-900/40 rounded-xl space-y-3">
                                <h3 className="text-xs font-semibold uppercase tracking-wider text-emerald-400 flex items-center gap-2">
                                    <span>✓</span> Verified Evidence (
                                    {result.verified_evidence.length})
                                </h3>
                                {result.verified_evidence.length === 0 ? (
                                    <p className="text-xs text-slate-500 italic">
                                        No direct code evidence verified.
                                    </p>
                                ) : (
                                    <ul className="space-y-2 text-xs text-slate-300">
                                        {result.verified_evidence.map(
                                            (item, idx) => (
                                                <li
                                                    key={idx}
                                                    className="flex items-start gap-2"
                                                >
                                                    <span className="text-emerald-500 font-bold shrink-0">
                                                        •
                                                    </span>
                                                    <span>{item}</span>
                                                </li>
                                            ),
                                        )}
                                    </ul>
                                )}
                            </div>

                            {/* Hypotheses */}
                            <div className="p-4 bg-slate-900/40 border border-amber-900/40 rounded-xl space-y-3">
                                <h3 className="text-xs font-semibold uppercase tracking-wider text-amber-400 flex items-center gap-2">
                                    <span>?</span> Hypotheses &amp; Inferences (
                                    {result.hypotheses.length})
                                </h3>
                                {result.hypotheses.length === 0 ? (
                                    <p className="text-xs text-slate-500 italic">
                                        No speculative hypotheses proposed.
                                    </p>
                                ) : (
                                    <ul className="space-y-2 text-xs text-slate-300">
                                        {result.hypotheses.map((item, idx) => (
                                            <li
                                                key={idx}
                                                className="flex items-start gap-2"
                                            >
                                                <span className="text-amber-500 font-bold shrink-0">
                                                    •
                                                </span>
                                                <span>{item}</span>
                                            </li>
                                        ))}
                                    </ul>
                                )}
                            </div>
                        </div>

                        {/* Detailed Analysis */}
                        <div className="p-5 bg-slate-900/50 border border-slate-800 rounded-xl space-y-3">
                            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                Detailed Analysis
                            </h3>
                            <div className="text-sm text-slate-200 leading-relaxed whitespace-pre-wrap font-sans">
                                {result.detailed_analysis}
                            </div>
                        </div>

                        {/* Citations */}
                        {result.citations.length > 0 && (
                            <div className="space-y-3">
                                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                    Grounded Citations (
                                    {result.citations.length} repository files)
                                </h3>
                                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                                    {result.citations.map((cite, idx) => (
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
                                            <pre className="p-2 bg-slate-950 rounded text-[11px] font-mono text-slate-400 overflow-x-auto max-h-24">
                                                <code>{cite.code_snippet}</code>
                                            </pre>
                                        </div>
                                    ))}
                                </div>
                            </div>
                        )}
                    </div>
                )}
            </div>
        </AppShell>
    );
}
