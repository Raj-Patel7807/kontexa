"use client";

import * as React from "react";
import { errorMessage } from "@/app/lib/api";
import {
    ConnectedRepository,
    DiscoveredRepository,
    linkRepositoriesApi,
    listRemoteRepositoriesApi,
} from "@/app/lib/connectors";
import { SyncJobItem, listProjectRepositoriesApi, listRepoSyncJobsApi, triggerRepoSyncApi } from "@/app/lib/sync";
import { Alert, Badge, Button, Modal, Skeleton } from "@/components/ui";

const BUSY_STATUSES = new Set(["queued", "indexing"]);
const POLL_MS = 5000;

function statusBadge(status: string) {
    const variant =
        status === "indexed" ? "success" : status === "error" ? "danger" : BUSY_STATUSES.has(status) ? "info" : "default";
    const label = status === "not_indexed" || status === "connected" ? "not synced" : status;
    return <Badge variant={variant}>{label}</Badge>;
}

function formatTime(value: string | null): string {
    return value ? new Date(value).toLocaleString() : "never";
}

function JobHistory({ workspaceId, projectId, repo }: { workspaceId: string; projectId: string; repo: ConnectedRepository }) {
    const [jobs, setJobs] = React.useState<SyncJobItem[] | null>(null);
    const [error, setError] = React.useState<string | null>(null);
    React.useEffect(() => {
        listRepoSyncJobsApi(workspaceId, projectId, repo.id)
            .then(setJobs)
            .catch((err) => setError(errorMessage(err)));
    }, [workspaceId, projectId, repo.id, repo.status]);
    if (error) return <Alert>{error}</Alert>;
    if (!jobs) return <Skeleton className="h-8 w-full" />;
    if (jobs.length === 0) return <p className="text-xs text-zinc-500">No sync jobs yet.</p>;
    return (
        <ul className="space-y-1 text-xs">
            {jobs.slice(0, 5).map((job) => (
                <li key={job.id} className="flex flex-wrap items-center gap-2 text-zinc-400">
                    {statusBadge(job.status)}
                    <span>{new Date(job.created_at).toLocaleString()}</span>
                    <span>· {job.trigger}</span>
                    {job.records_processed > 0 && <span>· {job.records_processed} files</span>}
                    {job.error_message && <span className="w-full text-rose-300">{job.error_message}</span>}
                </li>
            ))}
        </ul>
    );
}

function LinkDialog({
    onClose,
    workspaceId,
    projectId,
    onLinked,
}: {
    onClose: () => void;
    workspaceId: string;
    projectId: string;
    onLinked: (count: number) => void;
}) {
    const [remote, setRemote] = React.useState<DiscoveredRepository[] | null>(null);
    const [selected, setSelected] = React.useState<Set<string>>(new Set());
    const [error, setError] = React.useState<string | null>(null);
    const [busy, setBusy] = React.useState(false);

    React.useEffect(() => {
        listRemoteRepositoriesApi(workspaceId, "github")
            .then(setRemote)
            .catch((err) => {
                setRemote([]);
                setError(errorMessage(err));
            });
    }, [workspaceId]);

    const toggle = (id: string) =>
        setSelected((prev) => {
            const next = new Set(prev);
            if (next.has(id)) next.delete(id);
            else next.add(id);
            return next;
        });

    const link = async () => {
        if (!remote) return;
        setBusy(true);
        setError(null);
        try {
            const chosen = remote.filter((r) => selected.has(r.remote_id));
            await linkRepositoriesApi(workspaceId, "github", projectId, chosen);
            onLinked(chosen.length);
        } catch (err) {
            setError(errorMessage(err));
        } finally {
            setBusy(false);
        }
    };

    return (
        <Modal isOpen onClose={onClose} title="Link GitHub repositories" description="Linked repositories can be synced and searched in this project.">
            <div className="space-y-3">
                {remote === null && <Skeleton className="h-24 w-full" />}
                {remote && remote.length === 0 && !error && <p className="text-sm text-zinc-400">No repositories are visible to this GitHub account.</p>}
                {remote && remote.length > 0 && (
                    <fieldset className="max-h-72 space-y-1 overflow-y-auto">
                        <legend className="sr-only">Repositories</legend>
                        {remote.map((r) => {
                            const linkedHere = r.is_linked && r.linked_project_id === projectId;
                            return (
                                <label key={r.remote_id} className={`flex items-start gap-2 rounded-md p-2 text-sm ${linkedHere ? "opacity-60" : "hover:bg-zinc-800/60"}`}>
                                    <input
                                        type="checkbox"
                                        className="mt-0.5"
                                        disabled={linkedHere}
                                        checked={linkedHere || selected.has(r.remote_id)}
                                        onChange={() => toggle(r.remote_id)}
                                    />
                                    <span className="min-w-0">
                                        <span className="block truncate text-zinc-200">
                                            {r.full_name} {r.private && <span className="text-xs text-zinc-500">(private)</span>}
                                        </span>
                                        {linkedHere ? (
                                            <span className="block text-xs text-zinc-500">Already linked to this project</span>
                                        ) : (
                                            r.description && <span className="block truncate text-xs text-zinc-500">{r.description}</span>
                                        )}
                                    </span>
                                </label>
                            );
                        })}
                    </fieldset>
                )}
                {error && <Alert>{error}</Alert>}
                <div className="flex justify-end gap-2">
                    <Button variant="ghost" size="sm" onClick={onClose}>
                        Cancel
                    </Button>
                    <Button size="sm" onClick={link} isLoading={busy} disabled={selected.size === 0}>
                        Link {selected.size > 0 ? selected.size : ""}
                    </Button>
                </div>
            </div>
        </Modal>
    );
}

/** Repositories linked to the current project: status, last sync, manual sync and job history. */
export function RepositoriesPanel({
    workspaceId,
    projectId,
    projectName,
    canWrite,
}: {
    workspaceId: string;
    projectId: string;
    projectName: string;
    canWrite: boolean;
}) {
    const [repos, setRepos] = React.useState<ConnectedRepository[] | null>(null);
    const [error, setError] = React.useState<string | null>(null);
    const [notice, setNotice] = React.useState<string | null>(null);
    const [linking, setLinking] = React.useState(false);
    const [syncing, setSyncing] = React.useState<string | null>(null);
    const [expanded, setExpanded] = React.useState<string | null>(null);

    const load = React.useCallback(async () => {
        try {
            setRepos(await listProjectRepositoriesApi(workspaceId, projectId));
            setError(null);
        } catch (err) {
            setError(errorMessage(err));
            setRepos((prev) => prev ?? []);
        }
    }, [workspaceId, projectId]);

    React.useEffect(() => {
        let active = true;
        listProjectRepositoriesApi(workspaceId, projectId)
            .then((list) => active && setRepos(list))
            .catch((err) => {
                if (!active) return;
                setRepos([]);
                setError(errorMessage(err));
            });
        return () => {
            active = false;
        };
    }, [workspaceId, projectId]);

    // While a sync is queued or running, refresh until it settles.
    const busy = repos?.some((r) => BUSY_STATUSES.has(r.status)) ?? false;
    React.useEffect(() => {
        if (!busy) return;
        const timer = window.setInterval(() => void load(), POLL_MS);
        return () => window.clearInterval(timer);
    }, [busy, load]);

    const sync = async (repo: ConnectedRepository) => {
        setSyncing(repo.id);
        setNotice(null);
        try {
            await triggerRepoSyncApi(workspaceId, projectId, repo.id, false);
            setNotice(`Sync queued for ${repo.full_name}. The worker will index it shortly.`);
            await load();
        } catch (err) {
            setError(errorMessage(err));
        } finally {
            setSyncing(null);
        }
    };

    return (
        <section aria-labelledby="repos-heading" className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                    <h2 id="repos-heading" className="text-base font-semibold">
                        Repositories in {projectName}
                    </h2>
                    <p className="text-sm text-zinc-400">Synced code is indexed for search, agent tasks and pull requests.</p>
                </div>
                <Button size="sm" variant="outline" onClick={() => setLinking(true)} disabled={!canWrite} title={canWrite ? undefined : "Viewers cannot link repositories"}>
                    Link repositories
                </Button>
            </div>
            {error && <Alert onRetry={() => void load()} onDismiss={() => setError(null)}>{error}</Alert>}
            {notice && <Alert variant="success" onDismiss={() => setNotice(null)}>{notice}</Alert>}
            {repos === null ? (
                <Skeleton className="h-16 w-full" />
            ) : repos.length === 0 ? (
                <p className="rounded-lg border border-dashed border-zinc-800 p-4 text-sm text-zinc-500">No repositories linked to this project yet.</p>
            ) : (
                <ul className="divide-y divide-zinc-800 rounded-lg border border-zinc-800">
                    {repos.map((repo) => (
                        <li key={repo.id} className="space-y-2 p-3">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="min-w-0">
                                    <p className="flex items-center gap-2 truncate text-sm font-medium">
                                        {repo.full_name} {statusBadge(repo.status)}
                                    </p>
                                    <p className="text-xs text-zinc-500">
                                        Branch {repo.default_branch} · last synced {formatTime(repo.last_synced_at)}
                                    </p>
                                </div>
                                <div className="flex gap-2">
                                    <Button size="sm" variant="ghost" aria-expanded={expanded === repo.id} onClick={() => setExpanded(expanded === repo.id ? null : repo.id)}>
                                        History
                                    </Button>
                                    <Button
                                        size="sm"
                                        variant="secondary"
                                        onClick={() => void sync(repo)}
                                        isLoading={syncing === repo.id}
                                        disabled={!canWrite || BUSY_STATUSES.has(repo.status)}
                                        title={!canWrite ? "Viewers cannot start a sync" : BUSY_STATUSES.has(repo.status) ? "A sync is already in progress" : undefined}
                                    >
                                        Sync now
                                    </Button>
                                </div>
                            </div>
                            {expanded === repo.id && <JobHistory workspaceId={workspaceId} projectId={projectId} repo={repo} />}
                        </li>
                    ))}
                </ul>
            )}
            {linking && (
            <LinkDialog
                onClose={() => setLinking(false)}
                workspaceId={workspaceId}
                projectId={projectId}
                onLinked={(count) => {
                    setLinking(false);
                    setNotice(`Linked ${count} ${count === 1 ? "repository" : "repositories"}. Use “Sync now” to index them.`);
                    void load();
                }}
            />
            )}
        </section>
    );
}
