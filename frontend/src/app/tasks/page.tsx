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
    planTaskApi,
    approveAndExecuteTaskApi,
    listTasksApi,
    AgentTaskResponse,
} from "../lib/tasks";
import { AppShell } from "@/components/app-shell";
import { Button, Badge, Skeleton } from "@/components/ui";

export default function AgentTasksPage() {
    const router = useRouter();
    const [user, setUser] = useState<UserProfile | null>(null);
    const [csrfToken, setCsrfToken] = useState<string>("");
    const [workspaces, setWorkspaces] = useState<WorkspaceItem[]>([]);
    const [selectedWorkspace, setSelectedWorkspace] =
        useState<WorkspaceItem | null>(null);
    const [projects, setProjects] = useState<ProjectItem[]>([]);
    const [selectedProjectId, setSelectedProjectId] = useState<string>("");

    const [tasks, setTasks] = useState<AgentTaskResponse[]>([]);
    const [selectedTask, setSelectedTask] = useState<AgentTaskResponse | null>(
        null,
    );

    // Form states
    const [taskGoal, setTaskGoal] = useState("");
    const [testCommand, setTestCommand] = useState("pytest tests/");
    const [targetFile, setTargetFile] = useState("src/auth.py");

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
                        const taskList = await listTasksApi(
                            first.id,
                            pList[0].id,
                        );
                        if (!mounted) return;
                        setTasks(taskList);
                        if (taskList.length > 0) {
                            setSelectedTask(taskList[0]);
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

    const loadTasks = async (wsId: string, prjId: string) => {
        try {
            const taskList = await listTasksApi(wsId, prjId);
            setTasks(taskList);
            if (taskList.length > 0 && !selectedTask) {
                setSelectedTask(taskList[0]);
            }
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error ? err.message : "Failed to load tasks",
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
                await loadTasks(ws.id, pList[0].id);
            } else {
                setSelectedProjectId("");
                setTasks([]);
                setSelectedTask(null);
            }
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error
                    ? err.message
                    : "Failed to switch workspace",
            );
        }
    };

    const handlePlanTask = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!selectedWorkspace || !selectedProjectId || !taskGoal.trim())
            return;

        setSubmitting(true);
        setErrorMsg(null);
        setSuccessMsg(null);
        try {
            const created = await planTaskApi(
                selectedWorkspace.id,
                selectedProjectId,
                {
                    task_goal: taskGoal.trim(),
                    test_command: testCommand.trim(),
                    relevant_files: targetFile.trim()
                        ? [targetFile.trim()]
                        : [],
                },
                csrfToken,
            );
            setSelectedTask(created);
            setSuccessMsg(
                "Task plan formulated. Review execution steps and plan hash before approval.",
            );
            await loadTasks(selectedWorkspace.id, selectedProjectId);
        } catch (err: unknown) {
            setErrorMsg(err instanceof Error ? err.message : "Planning failed");
        } finally {
            setSubmitting(false);
        }
    };

    const handleApproveAndExecute = async (task: AgentTaskResponse) => {
        if (!selectedWorkspace || !selectedProjectId) return;

        setSubmitting(true);
        setErrorMsg(null);
        setSuccessMsg(null);
        try {
            const executed = await approveAndExecuteTaskApi(
                selectedWorkspace.id,
                selectedProjectId,
                task.id,
                {
                    plan_hash: task.plan.plan_hash,
                    max_repair_attempts: 2,
                },
                csrfToken,
            );
            setSelectedTask(executed);
            setSuccessMsg(
                executed.status === "completed"
                    ? "Task completed successfully in isolated sandbox. Verified patches produced."
                    : `Task finished with status: ${executed.status}`,
            );
            await loadTasks(selectedWorkspace.id, selectedProjectId);
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error ? err.message : "Execution failed",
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

    const getStatusBadge = (status: string) => {
        switch (status) {
            case "completed":
                return (
                    <Badge
                        variant="default"
                        className="text-[10px] bg-emerald-950 text-emerald-300 border-emerald-800"
                    >
                        COMPLETED
                    </Badge>
                );
            case "planned":
                return (
                    <Badge
                        variant="default"
                        className="text-[10px] bg-indigo-950 text-indigo-300 border-indigo-800"
                    >
                        PLANNED (REVIEW)
                    </Badge>
                );
            case "executing":
            case "repairing":
            case "verifying":
                return (
                    <Badge
                        variant="default"
                        className="text-[10px] bg-amber-950 text-amber-300 border-amber-800 animate-pulse"
                    >
                        {status.toUpperCase()}
                    </Badge>
                );
            case "failed":
                return (
                    <Badge
                        variant="default"
                        className="text-[10px] bg-rose-950 text-rose-300 border-rose-800"
                    >
                        FAILED CLOSED
                    </Badge>
                );
            default:
                return (
                    <Badge
                        variant="default"
                        className="text-[10px] bg-slate-800 text-slate-300"
                    >
                        {status.toUpperCase()}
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
                {/* Header */}
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-800">
                    <div>
                        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
                            <span className="p-1.5 rounded-lg bg-indigo-600/20 text-indigo-400 font-mono text-lg">
                                🤖
                            </span>
                            Agent Tasks &amp; Isolated Execution
                        </h1>
                        <p className="text-sm text-slate-400 mt-1">
                            Gated development tasks: structured planning,
                            immutable hash approvals, sandboxed test
                            verification, and repair loops.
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
                                    loadTasks(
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

                <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                    {/* Left Column: Formulate Task & Task List */}
                    <div className="space-y-6">
                        <form
                            onSubmit={handlePlanTask}
                            className="p-4 bg-slate-900/60 border border-slate-800 rounded-xl space-y-3"
                        >
                            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                                Plan New Development Task
                            </h2>
                            <div>
                                <label className="block text-xs text-slate-400 mb-1">
                                    Task Goal *
                                </label>
                                <textarea
                                    value={taskGoal}
                                    onChange={(e) =>
                                        setTaskGoal(e.target.value)
                                    }
                                    placeholder="e.g. Add rate-limiting middleware to auth routes and verify with test suite"
                                    rows={3}
                                    required
                                    className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
                                />
                            </div>
                            <div>
                                <label className="block text-xs text-slate-400 mb-1">
                                    Target File
                                </label>
                                <input
                                    type="text"
                                    value={targetFile}
                                    onChange={(e) =>
                                        setTargetFile(e.target.value)
                                    }
                                    placeholder="src/auth.py"
                                    className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs text-slate-100 font-mono focus:outline-none focus:border-indigo-500"
                                />
                            </div>
                            <div>
                                <label className="block text-xs text-slate-400 mb-1">
                                    Test Command
                                </label>
                                <input
                                    type="text"
                                    value={testCommand}
                                    onChange={(e) =>
                                        setTestCommand(e.target.value)
                                    }
                                    placeholder="pytest tests/"
                                    className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs text-slate-100 font-mono focus:outline-none focus:border-indigo-500"
                                />
                            </div>
                            <Button
                                type="submit"
                                disabled={submitting}
                                className="w-full bg-indigo-600 hover:bg-indigo-500 text-white font-medium text-xs py-2"
                            >
                                {submitting
                                    ? "Formulating Plan..."
                                    : "Formulate Plan"}
                            </Button>
                        </form>

                        {/* Task History */}
                        <div className="space-y-2">
                            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                Tasks ({tasks.length})
                            </h3>
                            <div className="space-y-2">
                                {tasks.map((t) => (
                                    <button
                                        key={t.id}
                                        onClick={() => setSelectedTask(t)}
                                        className={`w-full text-left p-3 rounded-xl border transition-all space-y-1.5 ${
                                            selectedTask?.id === t.id
                                                ? "bg-indigo-950/40 border-indigo-500/80 shadow-sm"
                                                : "bg-slate-900/40 border-slate-800 hover:border-slate-700"
                                        }`}
                                    >
                                        <div className="flex items-center justify-between">
                                            <span className="font-mono text-[11px] text-slate-400">
                                                {t.id.slice(0, 8)}
                                            </span>
                                            {getStatusBadge(t.status)}
                                        </div>
                                        <div className="text-xs text-white font-medium line-clamp-2">
                                            {t.task_goal}
                                        </div>
                                    </button>
                                ))}
                            </div>
                        </div>
                    </div>

                    {/* Right Column: Active Task Details, Plan, and Sandboxed Verification */}
                    <div className="lg:col-span-2 space-y-6">
                        {selectedTask ? (
                            <div className="p-5 bg-slate-900/60 border border-slate-800 rounded-xl space-y-5">
                                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                                    <div>
                                        <span className="text-[10px] font-mono text-slate-500">
                                            TASK {selectedTask.id}
                                        </span>
                                        <h2 className="text-base font-bold text-white mt-0.5">
                                            {selectedTask.task_goal}
                                        </h2>
                                    </div>
                                    {getStatusBadge(selectedTask.status)}
                                </div>

                                {/* Plan Hash & Safety Banner */}
                                <div className="p-3 bg-slate-950 border border-slate-800 rounded-lg space-y-1.5 text-xs font-mono">
                                    <div className="flex items-center justify-between">
                                        <span className="text-slate-400">
                                            Immutable Plan Hash:
                                        </span>
                                        <span className="text-indigo-400 select-all">
                                            {selectedTask.plan.plan_hash}
                                        </span>
                                    </div>
                                    <div className="flex items-center justify-between text-slate-400">
                                        <span>Test Command:</span>
                                        <span className="text-slate-200">
                                            {selectedTask.plan.test_command}
                                        </span>
                                    </div>
                                    <div className="text-[11px] text-slate-500 pt-1">
                                        🛡️ {selectedTask.plan.safety_notes}
                                    </div>
                                </div>

                                {/* Planned Steps */}
                                <div className="space-y-2">
                                    <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                        Structured Execution Plan (
                                        {selectedTask.plan.steps.length} steps)
                                    </h3>
                                    <div className="space-y-2">
                                        {selectedTask.plan.steps.map((st) => (
                                            <div
                                                key={st.step_number}
                                                className="p-2.5 bg-slate-950/60 border border-slate-800/80 rounded-lg text-xs space-y-1"
                                            >
                                                <div className="flex items-center justify-between font-semibold text-white">
                                                    <span>
                                                        {st.step_number}.{" "}
                                                        {st.title}
                                                    </span>
                                                    <span className="text-[10px] font-mono bg-slate-800 text-slate-400 px-1.5 py-0.5 rounded">
                                                        {st.risk_level} risk
                                                    </span>
                                                </div>
                                                <p className="text-slate-400">
                                                    {st.description}
                                                </p>
                                            </div>
                                        ))}
                                    </div>
                                </div>

                                {/* Action Gating: Approve & Execute Button */}
                                {selectedTask.status === "planned" && (
                                    <div className="p-4 bg-indigo-950/20 border border-indigo-800/40 rounded-xl flex items-center justify-between">
                                        <div>
                                            <div className="text-xs font-semibold text-white">
                                                Human Verification Gate
                                            </div>
                                            <div className="text-[11px] text-slate-400">
                                                Approve immutable plan hash to
                                                authorize execution in isolated
                                                runner.
                                            </div>
                                        </div>
                                        <Button
                                            onClick={() =>
                                                handleApproveAndExecute(
                                                    selectedTask,
                                                )
                                            }
                                            disabled={submitting}
                                            className="bg-emerald-600 hover:bg-emerald-500 text-white font-medium text-xs px-5 py-2"
                                        >
                                            {submitting
                                                ? "Executing Sandbox..."
                                                : "Approve & Execute Task"}
                                        </Button>
                                    </div>
                                )}

                                {/* Test Runs & Bounded Repairs */}
                                {selectedTask.test_runs.length > 0 && (
                                    <div className="space-y-2">
                                        <div className="flex items-center justify-between">
                                            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                                Sandbox Test Outcomes &amp;
                                                Repair Attempts (
                                                {selectedTask.test_runs.length})
                                            </h3>
                                            <Badge
                                                variant="default"
                                                className="text-[10px] bg-slate-800 text-slate-300"
                                            >
                                                repairs used:{" "}
                                                {
                                                    selectedTask.repair_attempts_used
                                                }
                                            </Badge>
                                        </div>
                                        <div className="space-y-2">
                                            {selectedTask.test_runs.map(
                                                (tr, idx) => (
                                                    <div
                                                        key={idx}
                                                        className="p-3 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono space-y-1"
                                                    >
                                                        <div className="flex items-center justify-between">
                                                            <span className="text-indigo-300">
                                                                Attempt #
                                                                {
                                                                    tr.attempt_number
                                                                }
                                                                : {tr.command}
                                                            </span>
                                                            <span
                                                                className={`text-[10px] font-bold px-1.5 py-0.5 rounded ${
                                                                    tr.passed
                                                                        ? "bg-emerald-950 text-emerald-300"
                                                                        : "bg-rose-950 text-rose-300"
                                                                }`}
                                                            >
                                                                {tr.passed
                                                                    ? "PASSED"
                                                                    : `EXIT ${tr.exit_code}`}
                                                            </span>
                                                        </div>
                                                        <pre className="text-[11px] text-slate-400 overflow-x-auto max-h-24">
                                                            <code>
                                                                {tr.stdout ||
                                                                    tr.stderr}
                                                            </code>
                                                        </pre>
                                                    </div>
                                                ),
                                            )}
                                        </div>
                                    </div>
                                )}

                                {/* Generated Verified Patches */}
                                {selectedTask.patches.length > 0 && (
                                    <div className="space-y-3">
                                        <div className="flex items-center justify-between">
                                            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                                                Generated Patches (
                                                {selectedTask.patches.length}{" "}
                                                files)
                                            </h3>
                                            {selectedTask.is_ready_for_pr && (
                                                <Badge
                                                    variant="default"
                                                    className="text-[10px] bg-emerald-950 text-emerald-300 border-emerald-800"
                                                >
                                                    Verified &amp; Ready for PR
                                                </Badge>
                                            )}
                                        </div>
                                        {selectedTask.patches.map((p, idx) => (
                                            <div
                                                key={idx}
                                                className="p-3 bg-slate-950 border border-slate-800 rounded-lg space-y-2"
                                            >
                                                <div className="text-xs font-mono font-semibold text-indigo-400">
                                                    {p.file_path}
                                                </div>
                                                <pre className="p-2 bg-slate-900 rounded text-[11px] font-mono text-slate-300 overflow-x-auto max-h-36">
                                                    <code>{p.patch_diff}</code>
                                                </pre>
                                            </div>
                                        ))}
                                    </div>
                                )}
                            </div>
                        ) : (
                            <div className="p-12 text-center bg-slate-900/30 border border-slate-800 rounded-xl text-slate-500 text-sm">
                                Select a task or formulate a new development
                                plan above.
                            </div>
                        )}
                    </div>
                </div>
            </div>
        </AppShell>
    );
}
