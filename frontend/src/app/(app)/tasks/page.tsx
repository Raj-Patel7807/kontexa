"use client";

import * as React from "react";
import { useEffect, useState } from "react";
import {
    planTaskApi,
    approveAndExecuteTaskApi,
    listTasksApi,
    AgentTaskResponse,
} from "@/app/lib/tasks";
import { useWorkspace } from "@/components/workspace-provider";
import { Badge, Button, PageHeader } from "@/components/ui";

function AgentTasksPageContent() {
    const {
        csrfToken,
        workspace: selectedWorkspace,
        project,
    } = useWorkspace();
    const selectedProjectId = project?.id ?? "";

    const [tasks, setTasks] = useState<AgentTaskResponse[]>([]);
    const [selectedTask, setSelectedTask] = useState<AgentTaskResponse | null>(
        null,
    );

    // Form states
    const [taskGoal, setTaskGoal] = useState("");
    const [testCommand, setTestCommand] = useState("pytest tests/");
    const [targetFile, setTargetFile] = useState("src/auth.py");

    const [submitting, setSubmitting] = useState(false);
    const [errorMsg, setErrorMsg] = useState<string | null>(null);
    const [successMsg, setSuccessMsg] = useState<string | null>(null);

    useEffect(() => {
        if (!selectedWorkspace || !selectedProjectId) return;
        let mounted = true;
        listTasksApi(selectedWorkspace.id, selectedProjectId)
            .then((list) => {
                if (!mounted) return;
                setTasks(list);
                setSelectedTask(list[0] ?? null);
            })
            .catch((err: unknown) => {
                if (mounted) setErrorMsg(err instanceof Error ? err.message : "Failed to load tasks");
            });
        return () => {
            mounted = false;
        };
    }, [selectedWorkspace, selectedProjectId]);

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
                "Plan ready. Review the steps before you approve it.",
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
                    ? "Patch generated and syntax-checked. Review the diff below."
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
                        className="text-[10px] bg-zinc-800 text-zinc-300"
                    >
                        {status.toUpperCase()}
                    </Badge>
                );
        }
    };

    return (
        <>
            <div className="max-w-6xl mx-auto p-6 space-y-6">
                {/* Header */}
                <PageHeader
                    title="Agent tasks"
                    description="Describe a change, review the plan, then approve it. Patches are syntax-checked and never run on the server."
                />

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
                            className="p-4 bg-zinc-900/60 border border-zinc-800 rounded-xl space-y-3"
                        >
                            <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-300">
                                New task
                            </h2>
                            <div>
                                <label className="block text-xs text-zinc-400 mb-1">
                                    Goal *
                                </label>
                                <textarea
                                    value={taskGoal}
                                    onChange={(e) =>
                                        setTaskGoal(e.target.value)
                                    }
                                    placeholder="e.g. Add rate-limiting middleware to auth routes and verify with test suite"
                                    rows={3}
                                    required
                                    className="w-full bg-zinc-950 border border-zinc-800 rounded-lg px-2.5 py-1.5 text-xs text-zinc-100 focus:outline-none focus:border-indigo-500"
                                />
                            </div>
                            <div>
                                <label className="block text-xs text-zinc-400 mb-1">
                                    File to change
                                </label>
                                <input
                                    type="text"
                                    value={targetFile}
                                    onChange={(e) =>
                                        setTargetFile(e.target.value)
                                    }
                                    placeholder="src/auth.py"
                                    className="w-full bg-zinc-950 border border-zinc-800 rounded-lg px-2.5 py-1.5 text-xs text-zinc-100 font-mono focus:outline-none focus:border-indigo-500"
                                />
                            </div>
                            <div>
                                <label className="block text-xs text-zinc-400 mb-1">
                                    Suggested test command
                                </label>
                                <input
                                    type="text"
                                    value={testCommand}
                                    onChange={(e) =>
                                        setTestCommand(e.target.value)
                                    }
                                    placeholder="pytest tests/"
                                    className="w-full bg-zinc-950 border border-zinc-800 rounded-lg px-2.5 py-1.5 text-xs text-zinc-100 font-mono focus:outline-none focus:border-indigo-500"
                                />
                            </div>
                            <Button
                                type="submit"
                                disabled={submitting}
                                className="w-full bg-indigo-600 hover:bg-indigo-500 text-white font-medium text-xs py-2"
                            >
                                {submitting
                                    ? "Formulating Plan..."
                                    : "Create plan"}
                            </Button>
                        </form>

                        {/* Task History */}
                        <div className="space-y-2">
                            <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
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
                                                : "bg-zinc-900/40 border-zinc-800 hover:border-zinc-700"
                                        }`}
                                    >
                                        <div className="flex items-center justify-between">
                                            <span className="font-mono text-[11px] text-zinc-400">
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
                            <div className="p-5 bg-zinc-900/60 border border-zinc-800 rounded-xl space-y-5">
                                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-800 pb-3">
                                    <div>
                                        <span className="text-[10px] font-mono text-zinc-500">
                                            TASK {selectedTask.id}
                                        </span>
                                        <h2 className="text-base font-bold text-white mt-0.5">
                                            {selectedTask.task_goal}
                                        </h2>
                                    </div>
                                    {getStatusBadge(selectedTask.status)}
                                </div>

                                {/* Plan Hash & Safety Banner */}
                                <div className="p-3 bg-zinc-950 border border-zinc-800 rounded-lg space-y-1.5 text-xs font-mono">
                                    <div className="flex items-center justify-between">
                                        <span className="text-zinc-400">
                                            Plan hash:
                                        </span>
                                        <span className="text-indigo-400 select-all">
                                            {selectedTask.plan.plan_hash}
                                        </span>
                                    </div>
                                    <div className="flex items-center justify-between text-zinc-400">
                                        <span>Suggested tests (not run):</span>
                                        <span className="text-zinc-200">
                                            {selectedTask.plan.test_command}
                                        </span>
                                    </div>
                                    <div className="text-[11px] text-zinc-500 pt-1">
                                        {selectedTask.plan.safety_notes}
                                    </div>
                                </div>

                                {/* Planned Steps */}
                                <div className="space-y-2">
                                    <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                                        Plan ({selectedTask.plan.steps.length}{" "}
                                        steps)
                                    </h3>
                                    <div className="space-y-2">
                                        {selectedTask.plan.steps.map((st) => (
                                            <div
                                                key={st.step_number}
                                                className="p-2.5 bg-zinc-950/60 border border-zinc-800/80 rounded-lg text-xs space-y-1"
                                            >
                                                <div className="flex items-center justify-between font-semibold text-white">
                                                    <span>
                                                        {st.step_number}.{" "}
                                                        {st.title}
                                                    </span>
                                                    <span className="text-[10px] font-mono bg-zinc-800 text-zinc-400 px-1.5 py-0.5 rounded">
                                                        {st.risk_level} risk
                                                    </span>
                                                </div>
                                                <p className="text-zinc-400">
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
                                                Your approval is required
                                            </div>
                                            <div className="text-[11px] text-zinc-400">
                                                Approving this exact plan lets
                                                the agent write a patch for the
                                                planned files. Nothing runs on
                                                the server.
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
                                                ? "Generating patch…"
                                                : "Approve and generate patch"}
                                        </Button>
                                    </div>
                                )}

                                {/* Test Runs & Bounded Repairs */}
                                {selectedTask.test_runs.length > 0 && (
                                    <div className="space-y-2">
                                        <div className="flex items-center justify-between">
                                            <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                                                Syntax checks (
                                                {selectedTask.test_runs.length})
                                            </h3>
                                            <Badge
                                                variant="default"
                                                className="text-[10px] bg-zinc-800 text-zinc-300"
                                            >
                                                retries used:{" "}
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
                                                        className="p-3 bg-zinc-950 border border-zinc-800 rounded-lg text-xs font-mono space-y-1"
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
                                                        <pre className="text-[11px] text-zinc-400 overflow-x-auto max-h-24">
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
                                            <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                                                Generated Patches (
                                                {selectedTask.patches.length}{" "}
                                                files)
                                            </h3>
                                            {selectedTask.is_ready_for_pr && (
                                                <Badge
                                                    variant="default"
                                                    className="text-[10px] bg-emerald-950 text-emerald-300 border-emerald-800"
                                                >
                                                    Ready for a draft PR
                                                </Badge>
                                            )}
                                        </div>
                                        {selectedTask.patches.map((p, idx) => (
                                            <div
                                                key={idx}
                                                className="p-3 bg-zinc-950 border border-zinc-800 rounded-lg space-y-2"
                                            >
                                                <div className="text-xs font-mono font-semibold text-indigo-400">
                                                    {p.file_path}
                                                </div>
                                                <pre className="p-2 bg-zinc-900 rounded text-[11px] font-mono text-zinc-300 overflow-x-auto max-h-36">
                                                    <code>{p.patch_diff}</code>
                                                </pre>
                                            </div>
                                        ))}
                                    </div>
                                )}
                            </div>
                        ) : (
                            <div className="p-12 text-center bg-zinc-900/30 border border-zinc-800 rounded-xl text-zinc-500 text-sm">
                                Select a task, or describe a change to create
                                a plan.
                            </div>
                        )}
                    </div>
                </div>
            </div>
        </>
    );
}

/** Remount on a workspace or project switch so results from another project never linger. */
export default function AgentTasksPage() {
    const { workspace, project } = useWorkspace();
    return <AgentTasksPageContent key={`${workspace?.id}:${project?.id}`} />;
}
