"use client";

import { useEffect } from "react";
import {
    useMutation,
    useQuery,
    useQueryClient,
    type QueryClient,
    type QueryKey,
} from "@tanstack/react-query";
import { useToast } from "@/components/ui/toast";
import { api, API_BASE, errorMessage, toApiError, type RequestOptions } from "./api";
import { applyIndexEvent, isIndexActive, isProgressEvent } from "./indexing";
import { useSession } from "./session";
import type {
    AIStatus,
    AnalysisDetail,
    AnalysisKind,
    AnalysisSummary,
    Conversation,
    GitHubConnection,
    Overview,
    Repository,
    SourceFile,
    FileEntry,
    SymbolDetail,
    SymbolHit,
    Task,
    TaskDetail,
    WorkerHealth,
    WorkspaceEvent,
} from "./types";

/** Events normally trigger refreshes; polling covers a lost event stream. */
const BUSY_POLL_MS = 5000;

/** A GET request inside the workspace. `null` as the path disables it. */
export function useGet<T>(
    key: QueryKey,
    path: string | null,
    options: {
        query?: RequestOptions["query"];
        poll?: (data: T) => boolean;
        staleTime?: number;
    } = {},
) {
    const session = useSession();
    return useQuery<T>({
        queryKey: [session.workspace.workspace_id, ...key],
        queryFn: ({ signal }) =>
            api<T>(session.path(path ?? ""), { query: options.query, signal }),
        enabled: path !== null,
        staleTime: options.staleTime ?? 10_000,
        refetchInterval: ({ state }) =>
            state.data && options.poll?.(state.data) ? BUSY_POLL_MS : false,
    });
}

/** A mutation inside the workspace that refreshes `invalidate` and reports failures. */
export function useSend<Variables = void, Result = unknown>(
    request: (variables: Variables) => [path: string, options: RequestOptions],
    {
        invalidate = [],
        success,
        onSuccess,
    }: {
        invalidate?: QueryKey[];
        success?: string;
        onSuccess?: (result: Result, variables: Variables) => void;
    } = {},
) {
    const session = useSession();
    const client = useQueryClient();
    const toast = useToast();
    return useMutation<Result, unknown, Variables>({
        mutationFn: (variables) => {
            const [path, options] = request(variables);
            return api<Result>(session.path(path), options);
        },
        onSuccess: async (result, variables) => {
            if (success) toast(success);
            onSuccess?.(result, variables);
            await Promise.all(
                invalidate.map((key) =>
                    client.invalidateQueries({
                        queryKey: [session.workspace.workspace_id, ...key],
                    }),
                ),
            );
        },
        onError: (error) => toast(errorMessage(error), "bad"),
    });
}

const isIndexing = (repo: Repository) => isIndexActive(repo.index_status);

export const useRepositories = () =>
    useGet<Repository[]>(["repositories"], "/repositories", { poll: (r) => r.some(isIndexing) });

export const useRepository = (id: string) =>
    useGet<Repository>(["repository", id, "info"], `/repositories/${id}`, { poll: isIndexing });

export const useFiles = (id: string) =>
    useGet<FileEntry[]>(["repository", id, "files"], `/repositories/${id}/files`, {
        staleTime: 300_000,
    });

export const useFile = (id: string, path: string | null) =>
    useGet<SourceFile>(
        ["repository", id, "file", path],
        path ? `/repositories/${id}/file` : null,
        { query: { path }, staleTime: 300_000 },
    );

export const useSymbols = (id: string, query: string, enabled = true) =>
    useGet<SymbolHit[]>(
        ["repository", id, "symbols", query],
        enabled ? `/repositories/${id}/symbols` : null,
        { query: { q: query }, staleTime: 300_000 },
    );

export const useSymbol = (id: string, symbolId: string | null) =>
    useGet<SymbolDetail>(
        ["repository", id, "symbol", symbolId],
        symbolId ? `/repositories/${id}/symbols/${symbolId}` : null,
        { staleTime: 300_000 },
    );

export const useConversations = (id: string, enabled: boolean) =>
    useGet<Conversation[]>(
        ["conversations", id],
        enabled ? `/repositories/${id}/conversations` : null,
    );

const isRunning = (run: { status: string }) => run.status === "queued" || run.status === "running";

export const useAnalyses = (id: string, kind: AnalysisKind) =>
    useGet<AnalysisSummary[]>(["analyses", id, kind], `/repositories/${id}/analyses`, {
        query: { kind },
        poll: (runs) => runs.some(isRunning),
    });

export const useAnalysis = <Result,>(id: string, runId: string | null) =>
    useGet<AnalysisDetail<Result>>(
        ["analyses", id, "run", runId],
        runId ? `/repositories/${id}/analyses/${runId}` : null,
        {
            poll: (run) =>
                isRunning(run) || run.findings.some((f) => f.investigation?.status === "running"),
        },
    );

const BUSY_TASKS = new Set(["planning", "executing", "publishing"]);

export const useTasks = (repositoryId?: string) =>
    useGet<Task[]>(["tasks", "list", repositoryId ?? "all"], "/tasks", {
        query: { repository_id: repositoryId },
        poll: (tasks) => tasks.some((t) => BUSY_TASKS.has(t.status)),
    });

export const useTask = (id: string) =>
    useGet<TaskDetail>(["tasks", "detail", id], `/tasks/${id}`, {
        poll: (task) => BUSY_TASKS.has(task.status),
    });

export const useOverview = () => useGet<Overview>(["overview"], "/overview");
export const useGitHub = () => useGet<GitHubConnection>(["github"], "/github");

export function useAIStatus() {
    return useQuery({
        queryKey: ["ai-status"],
        queryFn: () => api<AIStatus>("/ai/status"),
        staleTime: Infinity,
    });
}

/** Whether any worker process is claiming jobs. Checked while a repository waits in the queue. */
export function useWorkerHealth(enabled: boolean) {
    return useQuery({
        queryKey: ["worker-health"],
        queryFn: async ({ signal }) => {
            const res = await fetch(`${API_BASE}/worker/health`, { signal });
            if (!res.ok) throw await toApiError(res, "Worker status is unavailable");
            return (await res.json()) as WorkerHealth;
        },
        enabled,
        refetchInterval: enabled ? 15_000 : false,
    });
}

/** Write a progress event into every cached copy of its repository. */
function patchRepository(client: QueryClient, workspace: string, event: WorkspaceEvent) {
    const id = event.repository_id;
    if (!id) return;
    client.setQueryData<Repository>([workspace, "repository", id, "info"], (repo) =>
        repo ? applyIndexEvent(repo, event) : repo,
    );
    client.setQueryData<Repository[]>([workspace, "repositories"], (list) =>
        list?.map((repo) => (repo.id === id ? applyIndexEvent(repo, event) : repo)),
    );
}

/** Refresh exactly the data an event is about. */
function applyEvent(client: QueryClient, workspace: string, event: WorkspaceEvent) {
    const refresh = (...key: QueryKey) =>
        void client.invalidateQueries({ queryKey: [workspace, ...key] });
    if (event.type.startsWith("repository.")) {
        if (isProgressEvent(event)) return patchRepository(client, workspace, event);
        refresh("repositories");
        // Code is only re-read when an index run has finished.
        if (event.type === "repository.indexed") refresh("repository", event.repository_id);
        else refresh("repository", event.repository_id, "info");
    } else if (event.type.startsWith("task.")) {
        refresh("tasks", "detail", event.task_id);
        if (event.type === "task.status") refresh("tasks", "list");
    } else {
        refresh("analyses", event.repository_id);
    }
    if (event.type !== "task.progress") refresh("overview");
}

/** Keep cached data current while the app is open. The browser reconnects by itself. */
export function useWorkspaceEvents() {
    const client = useQueryClient();
    const workspace = useSession().workspace.workspace_id;
    useEffect(() => {
        const source = new EventSource(`${API_BASE}/api/v1/workspaces/${workspace}/events`, {
            withCredentials: true,
        });
        source.addEventListener("update", (message) => {
            applyEvent(client, workspace, JSON.parse(message.data) as WorkspaceEvent);
        });
        return () => source.close();
    }, [client, workspace]);
}
