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
import { listTasksApi, AgentTaskResponse } from "../lib/tasks";
import {
    listRemoteRepositoriesApi,
    DiscoveredRepository,
} from "../lib/connectors";
import {
    getPRReviewSummaryApi,
    createDraftPRApi,
    DraftPRReviewSummary,
    DraftPRResponse,
} from "../lib/pull_requests";
import { AppShell } from "@/components/app-shell";
import { Button, Badge, Skeleton } from "@/components/ui";

export default function PullRequestsPage() {
    const router = useRouter();
    const [user, setUser] = useState<UserProfile | null>(null);
    const [csrfToken, setCsrfToken] = useState<string>("");
    const [workspaces, setWorkspaces] = useState<WorkspaceItem[]>([]);
    const [selectedWorkspace, setSelectedWorkspace] =
        useState<WorkspaceItem | null>(null);
    const [projects, setProjects] = useState<ProjectItem[]>([]);
    const [selectedProjectId, setSelectedProjectId] = useState<string>("");

    const [tasks, setTasks] = useState<AgentTaskResponse[]>([]);
    const [selectedTaskId, setSelectedTaskId] = useState<string>("");
    const [repos, setRepos] = useState<DiscoveredRepository[]>([]);
    const [selectedRepoId, setSelectedRepoId] = useState<string>("");

    const [reviewSummary, setReviewSummary] =
        useState<DraftPRReviewSummary | null>(null);
    const [prTitle, setPrTitle] = useState("");
    const [prBody, setPrBody] = useState("");
    const [proposedBranch, setProposedBranch] = useState("");
    const [baseBranch, setBaseBranch] = useState("");

    const [createdPR, setCreatedPR] = useState<DraftPRResponse | null>(null);
    const [loading, setLoading] = useState(true);
    const [loadingSummary, setLoadingSummary] = useState(false);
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
                    const [pList, rList] = await Promise.all([
                        listProjectsApi(first.id),
                        listRemoteRepositoriesApi(first.id, "github").catch(
                            () => [],
                        ),
                    ]);
                    if (!mounted) return;
                    setProjects(pList);
                    setRepos(rList);
                    if (rList.length > 0) {
                        setSelectedRepoId(rList[0].remote_id);
                    }
                    if (pList.length > 0) {
                        setSelectedProjectId(pList[0].id);
                        const taskList = await listTasksApi(
                            first.id,
                            pList[0].id,
                        );
                        if (!mounted) return;
                        const completed = taskList.filter(
                            (t) => t.status === "completed",
                        );
                        setTasks(completed);
                        if (completed.length > 0) {
                            setSelectedTaskId(completed[0].id);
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

    const handleWorkspaceChange = async (ws: WorkspaceItem) => {
        setSelectedWorkspace(ws);
        try {
            const [pList, rList] = await Promise.all([
                listProjectsApi(ws.id),
                listRemoteRepositoriesApi(ws.id, "github").catch(() => []),
            ]);
            setProjects(pList);
            setRepos(rList);
            setSelectedRepoId(rList.length > 0 ? rList[0].remote_id : "");
            if (pList.length > 0) {
                setSelectedProjectId(pList[0].id);
                const taskList = await listTasksApi(ws.id, pList[0].id);
                const completed = taskList.filter(
                    (t) => t.status === "completed",
                );
                setTasks(completed);
                setSelectedTaskId(completed.length > 0 ? completed[0].id : "");
            } else {
                setSelectedProjectId("");
                setTasks([]);
                setSelectedTaskId("");
            }
            setReviewSummary(null);
            setCreatedPR(null);
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error
                    ? err.message
                    : "Failed to switch workspace",
            );
        }
    };

    const handleFetchReview = async () => {
        if (
            !selectedWorkspace ||
            !selectedProjectId ||
            !selectedTaskId ||
            !selectedRepoId
        ) {
            setErrorMsg(
                "Please select a workspace, project, repository, and task.",
            );
            return;
        }
        setLoadingSummary(true);
        setErrorMsg(null);
        setCreatedPR(null);
        try {
            const summary = await getPRReviewSummaryApi(
                selectedWorkspace.id,
                selectedProjectId,
                selectedTaskId,
                selectedRepoId,
            );
            setReviewSummary(summary);
            setPrTitle(
                `fix: implement changes for ${summary.task_goal.slice(0, 40)}`,
            );
            setPrBody(
                `## Kontexa Automated Task Resolution\n\n` +
                    `**Task Goal**: ${summary.task_goal}\n\n` +
                    `### Verification\n- Tests: ${summary.test_runs_passed ? "PASSED" : "FAILED"}\n` +
                    `- Changes verified in isolated environment.\n\n` +
                    `> [!NOTE]\n> Created as a Draft PR. Human review and explicit merge required.`,
            );
            setProposedBranch(summary.proposed_branch);
            setBaseBranch(summary.base_branch);
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error
                    ? err.message
                    : "Failed to fetch PR review summary",
            );
        } finally {
            setLoadingSummary(false);
        }
    };

    const handleCreateDraftPR = async (e: React.FormEvent) => {
        e.preventDefault();
        if (
            !selectedWorkspace ||
            !selectedProjectId ||
            !selectedTaskId ||
            !selectedRepoId
        )
            return;

        const taskObj = tasks.find((t) => t.id === selectedTaskId);
        if (!taskObj || !taskObj.plan) {
            setErrorMsg("Task plan is missing or invalid.");
            return;
        }

        setSubmitting(true);
        setErrorMsg(null);
        setSuccessMsg(null);

        try {
            const res = await createDraftPRApi(
                selectedWorkspace.id,
                selectedProjectId,
                {
                    task_id: selectedTaskId,
                    repository_id: selectedRepoId,
                    title: prTitle,
                    body: prBody,
                    proposed_branch: proposedBranch,
                    base_branch: baseBranch || undefined,
                    plan_hash: taskObj.plan.plan_hash,
                },
                csrfToken,
            );
            setCreatedPR(res);
            setSuccessMsg(
                `Draft Pull Request #${res.pr_number} successfully opened on GitHub.`,
            );
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error
                    ? err.message
                    : "Failed to create draft PR",
            );
        } finally {
            setSubmitting(false);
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
            <div className="p-6 max-w-6xl mx-auto space-y-6">
                <div>
                    <h1 className="text-2xl font-bold tracking-tight text-white">
                        GitHub Pull Request Review
                    </h1>
                    <p className="text-sm text-slate-400 mt-1">
                        Gated review and draft PR creation for verified agent
                        task patches. Automatic merging is strictly prohibited.
                    </p>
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

                {loading ? (
                    <div className="space-y-4">
                        <Skeleton className="h-10 w-full bg-slate-800" />
                        <Skeleton className="h-64 w-full bg-slate-800" />
                    </div>
                ) : (
                    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                        {/* Selection Form */}
                        <div className="lg:col-span-1 space-y-4 bg-slate-900 border border-slate-800 rounded-xl p-5">
                            <h2 className="text-base font-semibold text-white">
                                Select Verified Task
                            </h2>

                            <div>
                                <label className="text-xs font-medium text-slate-400 block mb-1">
                                    Project
                                </label>
                                <select
                                    className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-200"
                                    value={selectedProjectId}
                                    onChange={(e) =>
                                        setSelectedProjectId(e.target.value)
                                    }
                                >
                                    {projects.map((p) => (
                                        <option key={p.id} value={p.id}>
                                            {p.name}
                                        </option>
                                    ))}
                                </select>
                            </div>

                            <div>
                                <label className="text-xs font-medium text-slate-400 block mb-1">
                                    Target Repository
                                </label>
                                <select
                                    className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-200"
                                    value={selectedRepoId}
                                    onChange={(e) =>
                                        setSelectedRepoId(e.target.value)
                                    }
                                >
                                    {repos.length === 0 ? (
                                        <option value="">
                                            No connected repositories
                                        </option>
                                    ) : (
                                        repos.map((r) => (
                                            <option
                                                key={r.remote_id}
                                                value={r.remote_id}
                                            >
                                                {r.full_name} (
                                                {r.default_branch})
                                            </option>
                                        ))
                                    )}
                                </select>
                            </div>

                            <div>
                                <label className="text-xs font-medium text-slate-400 block mb-1">
                                    Completed Task
                                </label>
                                <select
                                    className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-200"
                                    value={selectedTaskId}
                                    onChange={(e) =>
                                        setSelectedTaskId(e.target.value)
                                    }
                                >
                                    {tasks.length === 0 ? (
                                        <option value="">
                                            No completed verified tasks
                                        </option>
                                    ) : (
                                        tasks.map((t) => (
                                            <option key={t.id} value={t.id}>
                                                {t.id.slice(0, 8)} -{" "}
                                                {t.task_goal.slice(0, 30)}...
                                            </option>
                                        ))
                                    )}
                                </select>
                            </div>

                            <Button
                                className="w-full mt-2"
                                variant="outline"
                                onClick={handleFetchReview}
                                disabled={
                                    loadingSummary ||
                                    !selectedTaskId ||
                                    !selectedRepoId
                                }
                            >
                                {loadingSummary
                                    ? "Generating Review..."
                                    : "Review Changes & Diff"}
                            </Button>
                        </div>

                        {/* Review and Approval Panel */}
                        <div className="lg:col-span-2 space-y-4">
                            {reviewSummary ? (
                                <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
                                    <div className="flex items-center justify-between border-b border-slate-800 pb-3">
                                        <div>
                                            <h2 className="text-base font-semibold text-white">
                                                Pre-Flight Review
                                            </h2>
                                            <p className="text-xs text-slate-400 mt-0.5">
                                                {
                                                    reviewSummary.repository_full_name
                                                }
                                            </p>
                                        </div>
                                        <div className="flex items-center gap-2">
                                            <Badge
                                                variant={
                                                    reviewSummary.test_runs_passed
                                                        ? "default"
                                                        : "danger"
                                                }
                                                className={
                                                    reviewSummary.test_runs_passed
                                                        ? "bg-emerald-950 text-emerald-400 border border-emerald-800"
                                                        : "bg-red-950 text-red-400 border border-red-800"
                                                }
                                            >
                                                {reviewSummary.test_runs_passed
                                                    ? "Tests Passed"
                                                    : "Tests Failed"}
                                            </Badge>
                                            <Badge
                                                variant="outline"
                                                className="text-amber-400 border-amber-800/80"
                                            >
                                                Draft PR Only
                                            </Badge>
                                        </div>
                                    </div>

                                    <div className="grid grid-cols-2 gap-4 text-xs">
                                        <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80">
                                            <span className="text-slate-400 block mb-1">
                                                Base Branch
                                            </span>
                                            <span className="font-mono text-slate-200">
                                                {reviewSummary.base_branch}
                                            </span>
                                        </div>
                                        <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80">
                                            <span className="text-slate-400 block mb-1">
                                                Proposed Branch
                                            </span>
                                            <span className="font-mono text-indigo-400">
                                                {reviewSummary.proposed_branch}
                                            </span>
                                        </div>
                                    </div>

                                    {/* Changed Files */}
                                    <div>
                                        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
                                            Changed Files (
                                            {reviewSummary.changed_files.length}
                                            )
                                        </h3>
                                        <div className="flex flex-wrap gap-2">
                                            {reviewSummary.changed_files.map(
                                                (f, i) => (
                                                    <span
                                                        key={i}
                                                        className="px-2.5 py-1 rounded bg-slate-950 border border-slate-800 font-mono text-xs text-slate-300"
                                                    >
                                                        {f}
                                                    </span>
                                                ),
                                            )}
                                        </div>
                                    </div>

                                    {/* Unified Diff */}
                                    <div>
                                        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
                                            Unified Diff
                                        </h3>
                                        <div className="bg-slate-950 border border-slate-800/80 rounded-lg p-3 overflow-x-auto max-h-64 font-mono text-xs text-slate-300 whitespace-pre">
                                            {reviewSummary.unified_diff ||
                                                "No diff available."}
                                        </div>
                                    </div>

                                    {/* Form to submit draft PR */}
                                    <form
                                        onSubmit={handleCreateDraftPR}
                                        className="space-y-4 pt-2 border-t border-slate-800"
                                    >
                                        <div>
                                            <label className="text-xs font-medium text-slate-400 block mb-1">
                                                PR Title
                                            </label>
                                            <input
                                                type="text"
                                                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-200 font-mono"
                                                value={prTitle}
                                                onChange={(e) =>
                                                    setPrTitle(e.target.value)
                                                }
                                                required
                                            />
                                        </div>
                                        <div>
                                            <label className="text-xs font-medium text-slate-400 block mb-1">
                                                PR Body
                                            </label>
                                            <textarea
                                                rows={4}
                                                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-200 font-mono"
                                                value={prBody}
                                                onChange={(e) =>
                                                    setPrBody(e.target.value)
                                                }
                                                required
                                            />
                                        </div>

                                        <div className="p-3 rounded-lg bg-amber-950/20 border border-amber-800/40 text-xs text-amber-200">
                                            <strong>Policy Check</strong>:
                                            Submitting opens a gated Draft Pull
                                            Request on GitHub. Automatic merging
                                            is strictly disabled. An immutable
                                            audit record will be registered.
                                        </div>

                                        <Button
                                            type="submit"
                                            disabled={submitting}
                                            className="w-full bg-indigo-600 hover:bg-indigo-500 text-white"
                                        >
                                            {submitting
                                                ? "Opening Draft PR..."
                                                : "Confirm Approval & Open Draft PR"}
                                        </Button>
                                    </form>
                                </div>
                            ) : (
                                <div className="bg-slate-900 border border-slate-800 rounded-xl p-10 text-center text-slate-400">
                                    <p className="text-sm">
                                        Select a task and repository, then click
                                        Review Changes & Diff to inspect the
                                        patch.
                                    </p>
                                </div>
                            )}

                            {/* Created PR Confirmation */}
                            {createdPR && (
                                <div className="bg-emerald-950/20 border border-emerald-800/80 rounded-xl p-5 space-y-3">
                                    <div className="flex items-center justify-between">
                                        <h3 className="text-sm font-semibold text-emerald-400">
                                            Draft PR #{createdPR.pr_number}{" "}
                                            Created Successfully
                                        </h3>
                                        <Badge
                                            variant="outline"
                                            className="text-emerald-400 border-emerald-800"
                                        >
                                            {createdPR.state}
                                        </Badge>
                                    </div>
                                    <p className="text-xs text-slate-300">
                                        Pull request has been created in draft
                                        status on repository{" "}
                                        <strong>
                                            {createdPR.repository_full_name}
                                        </strong>
                                        .
                                    </p>
                                    <div className="flex items-center gap-3">
                                        <a
                                            href={createdPR.html_url}
                                            target="_blank"
                                            rel="noopener noreferrer"
                                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white transition-colors"
                                        >
                                            View on GitHub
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
                                        {createdPR.audit_id && (
                                            <span className="text-xs text-slate-400 font-mono">
                                                Audit Log ID:{" "}
                                                {createdPR.audit_id}
                                            </span>
                                        )}
                                    </div>
                                </div>
                            )}
                        </div>
                    </div>
                )}
            </div>
        </AppShell>
    );
}
