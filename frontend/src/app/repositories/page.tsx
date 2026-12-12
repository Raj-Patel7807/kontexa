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
    listRemoteRepositoriesApi,
    DiscoveredRepository,
} from "../lib/connectors";
import {
    triggerRepoSyncApi,
    listRepoSyncJobsApi,
    SyncJobItem,
} from "../lib/sync";
import { AppShell } from "@/components/app-shell";
import { Button, Badge, Skeleton } from "@/components/ui";

export default function RepositoriesSyncPage() {
    const router = useRouter();
    const [user, setUser] = useState<UserProfile | null>(null);
    const [csrfToken, setCsrfToken] = useState<string>("");
    const [workspaces, setWorkspaces] = useState<WorkspaceItem[]>([]);
    const [selectedWorkspace, setSelectedWorkspace] =
        useState<WorkspaceItem | null>(null);
    const [projects, setProjects] = useState<ProjectItem[]>([]);
    const [selectedProjectId, setSelectedProjectId] = useState<string>("");

    const [repos, setRepos] = useState<DiscoveredRepository[]>([]);
    const [selectedRepo, setSelectedRepo] =
        useState<DiscoveredRepository | null>(null);
    const [syncJobs, setSyncJobs] = useState<SyncJobItem[]>([]);

    const [loading, setLoading] = useState(true);
    const [syncing, setSyncing] = useState(false);
    const [errorMsg, setErrorMsg] = useState<string | null>(null);
    const [successMsg, setSuccessMsg] = useState<string | null>(null);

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
                    setSelectedWorkspace(wsList[0]);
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

    // Load projects & repositories
    useEffect(() => {
        if (!selectedWorkspace) return;
        const wsId = selectedWorkspace.id;

        let mounted = true;
        async function loadData() {
            try {
                const pList = await listProjectsApi(wsId);
                if (!mounted) return;
                setProjects(pList);
                if (pList.length > 0) {
                    setSelectedProjectId(pList[0].id);
                }

                const repoList = await listRemoteRepositoriesApi(
                    wsId,
                    "github",
                ).catch(() => []);
                if (!mounted) return;
                setRepos(repoList);
                if (repoList.length > 0) {
                    setSelectedRepo(repoList[0]);
                }
            } catch (err: unknown) {
                console.error("Data load error:", err);
            }
        }
        loadData();
        return () => {
            mounted = false;
        };
    }, [selectedWorkspace]);

    // Load historical sync jobs when selected repo changes
    useEffect(() => {
        if (!selectedWorkspace || !selectedProjectId || !selectedRepo) return;
        const wsId = selectedWorkspace.id;
        const pId = selectedProjectId;
        const rId = selectedRepo.remote_id;

        let mounted = true;
        async function loadJobs() {
            try {
                const jobs = await listRepoSyncJobsApi(wsId, pId, rId).catch(
                    () => [],
                );
                if (mounted) setSyncJobs(jobs);
            } catch (err) {
                console.error("Jobs error:", err);
            }
        }
        loadJobs();
        return () => {
            mounted = false;
        };
    }, [selectedWorkspace, selectedProjectId, selectedRepo]);

    const handleTriggerSync = async (forceReindex: boolean) => {
        if (!selectedWorkspace || !selectedProjectId || !selectedRepo) return;
        setSyncing(true);
        setErrorMsg(null);
        setSuccessMsg(null);

        try {
            const job = await triggerRepoSyncApi(
                selectedWorkspace.id,
                selectedProjectId,
                selectedRepo.remote_id,
                forceReindex,
                csrfToken,
            );
            setSuccessMsg(
                job.status === "pending"
                    ? "Sync queued. The worker will index the repository; progress appears below."
                    : `Sync job ${job.status}.`,
            );
            // Refresh jobs list
            const updated = await listRepoSyncJobsApi(
                selectedWorkspace.id,
                selectedProjectId,
                selectedRepo.remote_id,
            );
            setSyncJobs(updated);
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error ? err.message : "Sync execution failed.",
            );
        } finally {
            setSyncing(false);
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
            onSelectWorkspace={(ws) => setSelectedWorkspace(ws)}
            csrfToken={csrfToken}
            onOpenCreateWorkspace={() => {}}
        >
            <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6 lg:px-8">
                <div className="mb-6 flex flex-col justify-between gap-4 md:flex-row md:items-center">
                    <div>
                        <h1 className="text-2xl font-bold tracking-tight text-gray-900 dark:text-white">
                            Repository Indexing & Incremental Sync
                        </h1>
                        <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
                            Trigger Git file tree synchronization, monitor
                            background sync jobs, and inspect commit provenance.
                        </p>
                    </div>

                    {/* Project selector */}
                    <div className="flex items-center gap-2">
                        <label
                            htmlFor="p-select"
                            className="text-sm font-medium text-gray-700 dark:text-gray-300"
                        >
                            Project:
                        </label>
                        <select
                            id="p-select"
                            value={selectedProjectId}
                            onChange={(e) =>
                                setSelectedProjectId(e.target.value)
                            }
                            className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-sm text-gray-900 shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500 dark:border-gray-700 dark:bg-gray-800 dark:text-white"
                        >
                            {projects.map((p) => (
                                <option key={p.id} value={p.id}>
                                    {p.name}
                                </option>
                            ))}
                        </select>
                    </div>
                </div>

                {errorMsg && (
                    <div className="mb-6 rounded-md bg-red-50 p-4 text-sm text-red-700 dark:bg-red-900/30 dark:text-red-400">
                        {errorMsg}
                    </div>
                )}

                {successMsg && (
                    <div className="mb-6 rounded-md bg-green-50 p-4 text-sm text-green-700 dark:bg-green-900/30 dark:text-green-400">
                        {successMsg}
                    </div>
                )}

                {/* Repositories grid */}
                <div className="grid grid-cols-1 gap-6 md:grid-cols-3">
                    {/* Left: Repos list */}
                    <div className="space-y-3 md:col-span-1">
                        <h3 className="text-sm font-semibold uppercase tracking-wider text-gray-500 dark:text-gray-400">
                            Tracked Repositories
                        </h3>
                        {repos.length === 0 ? (
                            <div className="rounded-lg border border-dashed border-gray-300 p-6 text-center text-sm text-gray-500">
                                No repositories linked.
                            </div>
                        ) : (
                            repos.map((r) => (
                                <button
                                    key={r.remote_id}
                                    onClick={() => setSelectedRepo(r)}
                                    className={`w-full text-left rounded-lg border p-4 transition-all ${
                                        selectedRepo?.remote_id === r.remote_id
                                            ? "border-indigo-600 bg-indigo-50/40 dark:border-indigo-500 dark:bg-indigo-950/20"
                                            : "border-gray-200 bg-white hover:border-gray-300 dark:border-gray-800 dark:bg-gray-800"
                                    }`}
                                >
                                    <div className="flex items-center justify-between">
                                        <span className="font-semibold text-gray-900 dark:text-white truncate">
                                            {r.name}
                                        </span>
                                        <Badge variant="default">
                                            {r.default_branch}
                                        </Badge>
                                    </div>
                                    <p className="mt-1 text-xs text-gray-500 dark:text-gray-400 truncate">
                                        {r.full_name}
                                    </p>
                                </button>
                            ))
                        )}
                    </div>

                    {/* Right: Sync details & actions */}
                    <div className="space-y-6 md:col-span-2">
                        {selectedRepo ? (
                            <div className="rounded-xl border border-gray-200 bg-white p-6 shadow-sm dark:border-gray-800 dark:bg-gray-800">
                                <div className="flex items-center justify-between border-b border-gray-100 pb-4 dark:border-gray-700">
                                    <div>
                                        <h2 className="text-lg font-bold text-gray-900 dark:text-white">
                                            {selectedRepo.full_name}
                                        </h2>
                                        <p className="text-xs text-gray-500 dark:text-gray-400">
                                            Default branch:{" "}
                                            {selectedRepo.default_branch} •
                                            Clone URL:{" "}
                                            {selectedRepo.clone_url || "N/A"}
                                        </p>
                                    </div>
                                    <div className="flex items-center gap-2">
                                        <Button
                                            size="sm"
                                            variant="secondary"
                                            disabled={syncing}
                                            onClick={() =>
                                                handleTriggerSync(false)
                                            }
                                        >
                                            {syncing
                                                ? "Syncing..."
                                                : "Incremental Sync"}
                                        </Button>
                                        <Button
                                            size="sm"
                                            variant="primary"
                                            disabled={syncing}
                                            onClick={() =>
                                                handleTriggerSync(true)
                                            }
                                        >
                                            Full Re-index
                                        </Button>
                                    </div>
                                </div>

                                {/* Historical jobs */}
                                <div className="mt-6">
                                    <h3 className="mb-3 text-sm font-semibold text-gray-900 dark:text-white">
                                        Sync Execution History
                                    </h3>
                                    {syncJobs.length === 0 ? (
                                        <div className="py-8 text-center text-xs text-gray-400">
                                            Zero synchronization jobs recorded
                                            for this repository yet.
                                        </div>
                                    ) : (
                                        <div className="space-y-2">
                                            {syncJobs.map((job) => (
                                                <div
                                                    key={job.id}
                                                    className="flex items-center justify-between rounded-lg border border-gray-100 bg-gray-50 p-3 text-xs dark:border-gray-700 dark:bg-gray-900/50"
                                                >
                                                    <div>
                                                        <div className="flex items-center gap-2">
                                                            <Badge
                                                                variant={
                                                                    job.status ===
                                                                    "completed"
                                                                        ? "success"
                                                                        : job.status ===
                                                                            "failed"
                                                                          ? "danger"
                                                                          : "warning"
                                                                }
                                                            >
                                                                {job.status}
                                                            </Badge>
                                                            <span className="font-mono text-gray-700 dark:text-gray-300">
                                                                {
                                                                    job.records_processed
                                                                }{" "}
                                                                files processed
                                                            </span>
                                                        </div>
                                                        <span className="text-[10px] text-gray-400 mt-0.5 block">
                                                            Started:{" "}
                                                            {job.started_at
                                                                ? new Date(
                                                                      job.started_at,
                                                                  ).toLocaleString()
                                                                : "N/A"}
                                                        </span>
                                                    </div>
                                                    <span className="font-mono text-[10px] text-gray-400">
                                                        {job.trigger}
                                                    </span>
                                                </div>
                                            ))}
                                        </div>
                                    )}
                                </div>
                            </div>
                        ) : (
                            <div className="rounded-xl border border-dashed border-gray-200 p-12 text-center text-sm text-gray-500">
                                Select a repository to view synchronization
                                controls and job status.
                            </div>
                        )}
                    </div>
                </div>
            </div>
        </AppShell>
    );
}
