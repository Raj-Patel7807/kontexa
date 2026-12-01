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
    listToolsApi,
    executeToolApi,
    requestApprovalApi,
    listApprovalsApi,
    decideApprovalApi,
    ToolDefinition,
    ApprovalResponse,
    ToolExecutionResponse,
} from "../lib/tools";
import { AppShell } from "@/components/app-shell";
import { Button, Badge, Skeleton } from "@/components/ui";

export default function ToolsApprovalsPage() {
    const router = useRouter();
    const [user, setUser] = useState<UserProfile | null>(null);
    const [csrfToken, setCsrfToken] = useState<string>("");
    const [workspaces, setWorkspaces] = useState<WorkspaceItem[]>([]);
    const [selectedWorkspace, setSelectedWorkspace] =
        useState<WorkspaceItem | null>(null);
    const [projects, setProjects] = useState<ProjectItem[]>([]);
    const [selectedProjectId, setSelectedProjectId] = useState<string>("");

    const [activeTab, setActiveTab] = useState<"registry" | "approvals">(
        "registry",
    );
    const [tools, setTools] = useState<ToolDefinition[]>([]);
    const [approvals, setApprovals] = useState<ApprovalResponse[]>([]);

    // Selected tool execution modal state
    const [selectedTool, setSelectedTool] = useState<ToolDefinition | null>(
        null,
    );
    const [argsJson, setArgsJson] = useState("{}");
    const [approvalIdInput, setApprovalIdInput] = useState("");
    const [executionResult, setExecutionResult] =
        useState<ToolExecutionResponse | null>(null);

    // Request approval state
    const [approvalToolName, setApprovalToolName] = useState("");
    const [approvalSummary, setApprovalSummary] = useState("");
    const [approvalPayloadJson, setApprovalPayloadJson] = useState("{}");

    const [loading, setLoading] = useState(true);
    const [submitting, setSubmitting] = useState(false);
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
                    setProjects(pList);
                    if (pList.length > 0) {
                        setSelectedProjectId(pList[0].id);
                        const [toolList, approvalList] = await Promise.all([
                            listToolsApi(first.id, pList[0].id),
                            listApprovalsApi(first.id, pList[0].id),
                        ]);
                        if (!mounted) return;
                        setTools(toolList);
                        setApprovals(approvalList);
                        if (toolList.length > 0) {
                            setSelectedTool(toolList[0]);
                        }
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

    const loadToolsAndApprovals = async (wsId: string, prjId: string) => {
        try {
            const [toolList, approvalList] = await Promise.all([
                listToolsApi(wsId, prjId),
                listApprovalsApi(wsId, prjId),
            ]);
            setTools(toolList);
            setApprovals(approvalList);
            if (toolList.length > 0 && !selectedTool) {
                setSelectedTool(toolList[0]);
            }
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error
                    ? err.message
                    : "Failed to load tools and approvals",
            );
        }
    };

    const handleWorkspaceChange = async (ws: WorkspaceItem) => {
        setSelectedWorkspace(ws);
        try {
            const pList = await listProjectsApi(ws.id);
            setProjects(pList);
            if (pList.length > 0) {
                setSelectedProjectId(pList[0].id);
                await loadToolsAndApprovals(ws.id, pList[0].id);
            } else {
                setSelectedProjectId("");
                setTools([]);
                setApprovals([]);
            }
            setExecutionResult(null);
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error
                    ? err.message
                    : "Failed to switch workspace",
            );
        }
    };

    const handleExecuteTool = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!selectedWorkspace || !selectedProjectId || !selectedTool) return;

        setSubmitting(true);
        setErrorMsg(null);
        setSuccessMsg(null);
        try {
            let parsedArgs = {};
            try {
                parsedArgs = JSON.parse(argsJson);
            } catch {
                throw new Error("Invalid arguments JSON");
            }

            const res = await executeToolApi(
                selectedWorkspace.id,
                selectedProjectId,
                {
                    tool_name: selectedTool.name,
                    arguments: parsedArgs,
                    approval_id: approvalIdInput.trim() || undefined,
                },
                csrfToken,
            );
            setExecutionResult(res);
            if (res.status === "approval_required") {
                setErrorMsg(
                    "Tool execution blocked: Write action strictly requires prior human approval.",
                );
            } else if (res.status === "completed") {
                setSuccessMsg("Tool executed successfully.");
            }
            await loadToolsAndApprovals(
                selectedWorkspace.id,
                selectedProjectId,
            );
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error ? err.message : "Execution failed",
            );
        } finally {
            setSubmitting(false);
        }
    };

    const handleRequestApproval = async (e: React.FormEvent) => {
        e.preventDefault();
        if (
            !selectedWorkspace ||
            !selectedProjectId ||
            !approvalToolName.trim()
        )
            return;

        setSubmitting(true);
        setErrorMsg(null);
        try {
            let parsedPayload = {};
            try {
                parsedPayload = JSON.parse(approvalPayloadJson);
            } catch {
                throw new Error("Invalid action payload JSON");
            }

            await requestApprovalApi(
                selectedWorkspace.id,
                selectedProjectId,
                {
                    tool_name: approvalToolName.trim(),
                    action_summary: approvalSummary.trim(),
                    action_payload: parsedPayload,
                },
                csrfToken,
            );
            setSuccessMsg(
                "Approval request created. Waiting for administrator decision.",
            );
            setApprovalSummary("");
            setApprovalPayloadJson("{}");
            await loadToolsAndApprovals(
                selectedWorkspace.id,
                selectedProjectId,
            );
            setActiveTab("approvals");
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error
                    ? err.message
                    : "Failed to create approval request",
            );
        } finally {
            setSubmitting(false);
        }
    };

    const handleDecideApproval = async (
        approvalId: string,
        decision: "approved" | "rejected",
    ) => {
        if (!selectedWorkspace || !selectedProjectId) return;
        setSubmitting(true);
        setErrorMsg(null);
        try {
            await decideApprovalApi(
                selectedWorkspace.id,
                selectedProjectId,
                approvalId,
                {
                    decision,
                    decision_reason: `Manual decision by user ${user?.email}`,
                },
                csrfToken,
            );
            setSuccessMsg(`Approval successfully ${decision}.`);
            await loadToolsAndApprovals(
                selectedWorkspace.id,
                selectedProjectId,
            );
        } catch (err: unknown) {
            setErrorMsg(err instanceof Error ? err.message : "Decision failed");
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

    const getRiskBadge = (tier: string) => {
        switch (tier) {
            case "read_only":
                return (
                    <Badge
                        variant="default"
                        className="text-[10px] bg-slate-800 text-slate-300"
                    >
                        READ-ONLY
                    </Badge>
                );
            case "write_approval_required":
                return (
                    <Badge
                        variant="default"
                        className="text-[10px] bg-amber-950 text-amber-300 border-amber-800"
                    >
                        APPROVAL REQUIRED
                    </Badge>
                );
            case "critical":
                return (
                    <Badge
                        variant="default"
                        className="text-[10px] bg-rose-950 text-rose-300 border-rose-800"
                    >
                        CRITICAL
                    </Badge>
                );
            default:
                return (
                    <Badge
                        variant="default"
                        className="text-[10px] bg-indigo-950 text-indigo-300"
                    >
                        LOW-RISK
                    </Badge>
                );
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
                {/* Top Header */}
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-800">
                    <div>
                        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
                            <span className="p-1.5 rounded-lg bg-indigo-600/20 text-indigo-400 font-mono text-lg">
                                🛡️
                            </span>
                            Tool Registry &amp; Human Approval Policies
                        </h1>
                        <p className="text-sm text-slate-400 mt-1">
                            Typed tool schemas, read/write risk tiers, immutable
                            plan hashing, and gated human verification.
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
                                if (selectedWorkspace)
                                    loadToolsAndApprovals(
                                        selectedWorkspace.id,
                                        e.target.value,
                                    );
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
                {successMsg && (
                    <div className="p-3 text-sm bg-emerald-950/50 border border-emerald-800/80 text-emerald-300 rounded-lg flex items-center justify-between">
                        <span>{successMsg}</span>
                        <button
                            onClick={() => setSuccessMsg(null)}
                            className="text-emerald-400 hover:text-emerald-200 ml-2"
                        >
                            ✕
                        </button>
                    </div>
                )}

                {/* Tab Switcher */}
                <div className="flex border-b border-slate-800 space-x-4">
                    <button
                        onClick={() => setActiveTab("registry")}
                        className={`pb-3 text-sm font-medium transition-colors border-b-2 flex items-center gap-2 ${
                            activeTab === "registry"
                                ? "border-indigo-500 text-indigo-400"
                                : "border-transparent text-slate-400 hover:text-slate-200"
                        }`}
                    >
                        <span>Tool Registry &amp; Dispatch</span>
                        <Badge
                            variant="default"
                            className="text-[10px] bg-slate-800 text-slate-300"
                        >
                            {tools.length}
                        </Badge>
                    </button>
                    <button
                        onClick={() => setActiveTab("approvals")}
                        className={`pb-3 text-sm font-medium transition-colors border-b-2 flex items-center gap-2 ${
                            activeTab === "approvals"
                                ? "border-indigo-500 text-indigo-400"
                                : "border-transparent text-slate-400 hover:text-slate-200"
                        }`}
                    >
                        <span>Action Approvals</span>
                        <Badge
                            variant="default"
                            className="text-[10px] bg-amber-950 text-amber-300 border-amber-800"
                        >
                            {
                                approvals.filter(
                                    (a) =>
                                        a.status === "pending" && !a.is_expired,
                                ).length
                            }{" "}
                            Pending
                        </Badge>
                    </button>
                </div>

                {/* TAB 1: Tool Registry & Execution */}
                {activeTab === "registry" && (
                    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                        {/* Tool List */}
                        <div className="space-y-3">
                            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                Registered Tools
                            </h2>
                            <div className="space-y-2">
                                {tools.map((t) => (
                                    <button
                                        key={t.name}
                                        onClick={() => {
                                            setSelectedTool(t);
                                            setExecutionResult(null);
                                            setApprovalToolName(t.name);
                                        }}
                                        className={`w-full text-left p-3.5 rounded-xl border transition-all space-y-1.5 ${
                                            selectedTool?.name === t.name
                                                ? "bg-indigo-950/40 border-indigo-500/80 shadow-sm"
                                                : "bg-slate-900/40 border-slate-800 hover:border-slate-700"
                                        }`}
                                    >
                                        <div className="flex items-center justify-between">
                                            <span className="font-mono text-xs font-semibold text-white">
                                                {t.name}
                                            </span>
                                            {getRiskBadge(t.risk_tier)}
                                        </div>
                                        <p className="text-xs text-slate-400 line-clamp-2">
                                            {t.description}
                                        </p>
                                        <div className="text-[10px] font-mono text-slate-500 flex items-center gap-2">
                                            <span>
                                                timeout: {t.timeout_seconds}s
                                            </span>
                                            <span>•</span>
                                            <span>type: {t.action_type}</span>
                                        </div>
                                    </button>
                                ))}
                            </div>
                        </div>

                        {/* Tool Details & Execution Sandbox */}
                        <div className="lg:col-span-2 space-y-6">
                            {selectedTool && (
                                <div className="p-5 bg-slate-900/60 border border-slate-800 rounded-xl space-y-4">
                                    <div className="flex items-center justify-between border-b border-slate-800 pb-3">
                                        <div>
                                            <h2 className="text-base font-bold text-white font-mono">
                                                {selectedTool.name}
                                            </h2>
                                            <p className="text-xs text-slate-400 mt-0.5">
                                                {selectedTool.description}
                                            </p>
                                        </div>
                                        {getRiskBadge(selectedTool.risk_tier)}
                                    </div>

                                    {/* Schema Preview */}
                                    <div>
                                        <label className="block text-xs font-semibold text-slate-400 mb-1">
                                            JSON Parameter Schema
                                        </label>
                                        <pre className="p-2.5 bg-slate-950 rounded-lg text-[11px] font-mono text-slate-300 border border-slate-800/80 overflow-x-auto max-h-32">
                                            <code>
                                                {JSON.stringify(
                                                    selectedTool.parameters_schema,
                                                    null,
                                                    2,
                                                )}
                                            </code>
                                        </pre>
                                    </div>

                                    {/* Execution Form */}
                                    <form
                                        onSubmit={handleExecuteTool}
                                        className="space-y-4 pt-2"
                                    >
                                        <div>
                                            <label className="block text-xs font-semibold text-slate-300 mb-1">
                                                Execution Arguments (JSON
                                                Object)
                                            </label>
                                            <textarea
                                                value={argsJson}
                                                onChange={(e) =>
                                                    setArgsJson(e.target.value)
                                                }
                                                rows={4}
                                                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs text-slate-100 font-mono focus:outline-none focus:border-indigo-500"
                                            />
                                        </div>

                                        {selectedTool.requires_approval && (
                                            <div>
                                                <div className="flex items-center justify-between mb-1">
                                                    <label className="block text-xs font-semibold text-amber-400">
                                                        Approval ID (Required
                                                        for Write Actions) *
                                                    </label>
                                                    <span className="text-[10px] text-slate-400">
                                                        Must match approved plan
                                                        hash
                                                    </span>
                                                </div>
                                                <input
                                                    type="text"
                                                    value={approvalIdInput}
                                                    onChange={(e) =>
                                                        setApprovalIdInput(
                                                            e.target.value,
                                                        )
                                                    }
                                                    placeholder="e.g. 123e4567-e89b-12d3-a456-426614174000"
                                                    className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs text-slate-100 font-mono focus:outline-none focus:border-indigo-500"
                                                />
                                            </div>
                                        )}

                                        <div className="flex justify-between items-center pt-2">
                                            <div className="text-xs text-slate-500">
                                                {selectedTool.requires_approval
                                                    ? "Write action: Unapproved execution will be rejected"
                                                    : "Read-only: Safe direct execution"}
                                            </div>
                                            <Button
                                                type="submit"
                                                disabled={submitting}
                                                className="bg-indigo-600 hover:bg-indigo-500 text-white font-medium text-xs px-5 py-2"
                                            >
                                                {submitting
                                                    ? "Executing..."
                                                    : "Execute Tool"}
                                            </Button>
                                        </div>
                                    </form>

                                    {/* Execution Result */}
                                    {executionResult && (
                                        <div className="p-4 bg-slate-950 border border-slate-800 rounded-lg space-y-2 mt-4">
                                            <div className="flex items-center justify-between text-xs">
                                                <span className="font-semibold text-white">
                                                    Execution Result
                                                </span>
                                                <div className="flex items-center gap-2">
                                                    <Badge
                                                        variant="default"
                                                        className={`text-[10px] font-mono ${
                                                            executionResult.status ===
                                                            "completed"
                                                                ? "bg-emerald-950 text-emerald-300 border-emerald-800"
                                                                : executionResult.status ===
                                                                    "approval_required"
                                                                  ? "bg-amber-950 text-amber-300 border-amber-800"
                                                                  : "bg-rose-950 text-rose-300 border-rose-800"
                                                        }`}
                                                    >
                                                        {executionResult.status.toUpperCase()}
                                                    </Badge>
                                                    <span className="text-[10px] text-slate-500">
                                                        {
                                                            executionResult.execution_time_ms
                                                        }
                                                        ms
                                                    </span>
                                                </div>
                                            </div>

                                            {executionResult.plan_hash && (
                                                <div className="text-[11px] font-mono text-slate-400 break-all bg-slate-900/60 p-2 rounded">
                                                    plan_hash:{" "}
                                                    {executionResult.plan_hash}
                                                </div>
                                            )}

                                            <pre className="p-2 bg-slate-900 rounded text-xs font-mono text-slate-200 overflow-x-auto max-h-40">
                                                <code>
                                                    {executionResult.output
                                                        ? JSON.stringify(
                                                              executionResult.output,
                                                              null,
                                                              2,
                                                          )
                                                        : executionResult.error}
                                                </code>
                                            </pre>
                                        </div>
                                    )}
                                </div>
                            )}
                        </div>
                    </div>
                )}

                {/* TAB 2: Action Approvals */}
                {activeTab === "approvals" && (
                    <div className="space-y-6">
                        {/* Create Approval Request Form */}
                        <form
                            onSubmit={handleRequestApproval}
                            className="p-5 bg-slate-900/60 border border-slate-800 rounded-xl space-y-4"
                        >
                            <h2 className="text-sm font-semibold text-white">
                                Request Write Action Approval
                            </h2>
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                                <div>
                                    <label className="block text-xs font-semibold text-slate-300 mb-1">
                                        Target Tool Name *
                                    </label>
                                    <input
                                        type="text"
                                        value={approvalToolName}
                                        onChange={(e) =>
                                            setApprovalToolName(e.target.value)
                                        }
                                        placeholder="e.g. create_draft_pull_request"
                                        required
                                        className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 font-mono focus:outline-none focus:border-indigo-500"
                                    />
                                </div>
                                <div>
                                    <label className="block text-xs font-semibold text-slate-300 mb-1">
                                        Action Summary *
                                    </label>
                                    <input
                                        type="text"
                                        value={approvalSummary}
                                        onChange={(e) =>
                                            setApprovalSummary(e.target.value)
                                        }
                                        placeholder="e.g. Stage PR adding JWT auth token rotation"
                                        required
                                        className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
                                    />
                                </div>
                                <div className="md:col-span-2">
                                    <label className="block text-xs font-semibold text-slate-300 mb-1">
                                        Action Payload (Exact Arguments JSON) *
                                    </label>
                                    <textarea
                                        value={approvalPayloadJson}
                                        onChange={(e) =>
                                            setApprovalPayloadJson(
                                                e.target.value,
                                            )
                                        }
                                        rows={4}
                                        required
                                        className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs text-slate-100 font-mono focus:outline-none focus:border-indigo-500"
                                    />
                                </div>
                            </div>
                            <div className="flex justify-end">
                                <Button
                                    type="submit"
                                    disabled={submitting}
                                    className="bg-indigo-600 hover:bg-indigo-500 text-white font-medium text-xs px-5 py-2"
                                >
                                    {submitting
                                        ? "Submitting..."
                                        : "Submit for Approval"}
                                </Button>
                            </div>
                        </form>

                        {/* Approvals Table */}
                        <div className="space-y-3">
                            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                Action Approval Requests ({approvals.length})
                            </h2>

                            {approvals.length === 0 && (
                                <div className="p-8 text-center bg-slate-900/30 border border-slate-800 rounded-xl text-slate-500 text-sm">
                                    No approval records found for this project.
                                </div>
                            )}

                            <div className="space-y-3">
                                {approvals.map((app) => (
                                    <div
                                        key={app.id}
                                        className="p-4 bg-slate-900/40 border border-slate-800 rounded-xl space-y-3"
                                    >
                                        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-2">
                                            <div className="flex items-center gap-2">
                                                <span className="font-mono text-xs font-bold text-white">
                                                    {app.tool_name}
                                                </span>
                                                <span className="text-slate-500">
                                                    •
                                                </span>
                                                <span className="text-xs text-slate-300 font-medium">
                                                    {app.action_summary}
                                                </span>
                                            </div>
                                            <div className="flex items-center gap-2">
                                                <Badge
                                                    variant="default"
                                                    className={`text-[10px] font-mono ${
                                                        app.status ===
                                                        "approved"
                                                            ? "bg-emerald-950 text-emerald-300 border-emerald-800"
                                                            : app.status ===
                                                                    "pending" &&
                                                                !app.is_expired
                                                              ? "bg-amber-950 text-amber-300 border-amber-800"
                                                              : "bg-rose-950 text-rose-300 border-rose-800"
                                                    }`}
                                                >
                                                    {app.is_expired &&
                                                    app.status === "pending"
                                                        ? "EXPIRED"
                                                        : app.status.toUpperCase()}
                                                </Badge>
                                            </div>
                                        </div>

                                        <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-xs font-mono text-slate-400">
                                            <div>
                                                <span>Approval ID: </span>
                                                <span className="text-slate-200 select-all">
                                                    {app.id}
                                                </span>
                                            </div>
                                            <div className="truncate">
                                                <span>Plan Hash: </span>
                                                <span className="text-indigo-300 select-all">
                                                    {app.plan_hash}
                                                </span>
                                            </div>
                                        </div>

                                        <pre className="p-2 bg-slate-950 rounded text-[11px] font-mono text-slate-300 overflow-x-auto max-h-24">
                                            <code>
                                                {JSON.stringify(
                                                    app.action_payload,
                                                    null,
                                                    2,
                                                )}
                                            </code>
                                        </pre>

                                        {/* Decision Action Buttons */}
                                        {app.status === "pending" &&
                                            !app.is_expired && (
                                                <div className="flex justify-end gap-2 pt-2 border-t border-slate-800/60">
                                                    <Button
                                                        variant="outline"
                                                        size="sm"
                                                        onClick={() =>
                                                            handleDecideApproval(
                                                                app.id,
                                                                "rejected",
                                                            )
                                                        }
                                                        disabled={submitting}
                                                        className="text-xs text-rose-400 border-rose-800/50 hover:bg-rose-950/40"
                                                    >
                                                        Reject
                                                    </Button>
                                                    <Button
                                                        size="sm"
                                                        onClick={() =>
                                                            handleDecideApproval(
                                                                app.id,
                                                                "approved",
                                                            )
                                                        }
                                                        disabled={submitting}
                                                        className="text-xs bg-emerald-600 hover:bg-emerald-500 text-white"
                                                    >
                                                        Approve Action
                                                    </Button>
                                                </div>
                                            )}
                                    </div>
                                ))}
                            </div>
                        </div>
                    </div>
                )}
            </div>
        </AppShell>
    );
}
