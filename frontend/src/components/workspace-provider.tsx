"use client";

import * as React from "react";
import { usePathname, useRouter } from "next/navigation";
import { UNAUTHORIZED_EVENT, errorMessage, getCsrfToken } from "@/app/lib/api";
import { CurrentUser, getCurrentUserApi, logoutApi } from "@/app/lib/auth";
import { clearQueryCache } from "@/app/lib/query-cache";
import {
    ProjectItem,
    WorkspaceItem,
    createProjectApi,
    createWorkspaceApi,
    listProjectsApi,
    listWorkspacesApi,
} from "@/app/lib/workspaces";

const WORKSPACE_KEY = "kontexa_workspace";
const projectKey = (workspaceId: string) => `kontexa_project_${workspaceId}`;

const ROLE_RANK: Record<string, number> = { viewer: 0, member: 1, admin: 2, owner: 3 };

export interface WorkspaceContextValue {
    user: CurrentUser;
    /** Kept for API helpers that still accept an explicit token; the client also adds it. */
    csrfToken: string;
    workspaces: WorkspaceItem[];
    workspace: WorkspaceItem | null;
    selectWorkspace: (workspaceId: string) => void;
    createWorkspace: (name: string) => Promise<WorkspaceItem>;
    renameWorkspace: (workspace: WorkspaceItem) => void;
    projects: ProjectItem[];
    project: ProjectItem | null;
    projectsLoading: boolean;
    projectsError: string | null;
    selectProject: (projectId: string) => void;
    createProject: (name: string, description?: string) => Promise<ProjectItem>;
    /** True when the current user's workspace role is at least `role`. */
    hasRole: (role: "viewer" | "member" | "admin" | "owner") => boolean;
    signOut: () => Promise<void>;
    /** Reload the user, workspaces and projects (after leaving or deleting a workspace). */
    reloadSession: () => void;
}

const WorkspaceContext = React.createContext<WorkspaceContextValue | null>(null);

export function useWorkspace(): WorkspaceContextValue {
    const value = React.useContext(WorkspaceContext);
    if (!value) throw new Error("useWorkspace must be used inside WorkspaceProvider");
    return value;
}

function readStorage(key: string): string | null {
    try {
        return window.localStorage.getItem(key);
    } catch {
        return null;
    }
}

function writeStorage(key: string, value: string): void {
    try {
        window.localStorage.setItem(key, value);
    } catch {
        // Storage can be unavailable (private mode); selection then lasts for the tab only.
    }
}

type LoadState =
    | { status: "loading" }
    | { status: "error"; message: string }
    | { status: "ready"; user: CurrentUser; csrfToken: string };

export function WorkspaceProvider({
    children,
    fallback,
}: {
    children: React.ReactNode;
    fallback: (state: { error?: string; retry: () => void }) => React.ReactNode;
}) {
    const router = useRouter();
    const pathname = usePathname();
    const [state, setState] = React.useState<LoadState>({ status: "loading" });
    const [workspaces, setWorkspaces] = React.useState<WorkspaceItem[]>([]);
    const [workspaceId, setWorkspaceId] = React.useState<string | null>(null);
    /** Projects per workspace, loaded once per workspace; an entry is a list or an error. */
    const [projectCache, setProjectCache] = React.useState<
        Record<string, { list: ProjectItem[] } | { error: string }>
    >({});
    const [projectChoice, setProjectChoice] = React.useState<Record<string, string>>({});
    const [attempt, setAttempt] = React.useState(0);

    // Set once the session has ended. Mounted pages keep rendering until the redirect lands, and
    // their 401s must not clear the cache again: that would drop the error and refetch in a loop.
    const leavingRef = React.useRef(false);

    const goToLogin = React.useCallback(
        (expired: boolean) => {
            if (leavingRef.current) return;
            leavingRef.current = true;
            // Cached reads belong to the session that just ended.
            clearQueryCache();
            const params = new URLSearchParams({ next: pathname || "/chat" });
            if (expired) params.set("expired", "1");
            router.replace(`/login?${params.toString()}`);
        },
        [pathname, router],
    );

    React.useEffect(() => {
        let active = true;
        (async () => {
            let user: CurrentUser;
            try {
                user = await getCurrentUserApi();
            } catch (err) {
                if (!active) return;
                if (err instanceof Error && "status" in err && err.status === 401) {
                    goToLogin(false);
                } else {
                    setState({ status: "error", message: errorMessage(err) });
                }
                return;
            }
            try {
                const [csrfToken, list] = await Promise.all([getCsrfToken(), listWorkspacesApi()]);
                if (!active) return;
                const stored = readStorage(WORKSPACE_KEY);
                setWorkspaces(list);
                setWorkspaceId(list.find((w) => w.id === stored)?.id ?? list[0]?.id ?? null);
                setState({ status: "ready", user, csrfToken });
            } catch (err) {
                if (active) setState({ status: "error", message: errorMessage(err) });
            }
        })();
        return () => {
            active = false;
        };
        // Only re-run on explicit retry; navigation keeps the loaded session.
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [attempt]);

    React.useEffect(() => {
        const onUnauthorized = () => goToLogin(true);
        window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
        return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    }, [goToLogin]);

    const cached = workspaceId ? projectCache[workspaceId] : undefined;
    React.useEffect(() => {
        if (!workspaceId || cached) return;
        listProjectsApi(workspaceId)
            .then((list) => setProjectCache((prev) => ({ ...prev, [workspaceId]: { list } })))
            .catch((err) =>
                setProjectCache((prev) => ({
                    ...prev,
                    [workspaceId]: { error: errorMessage(err, "Failed to load projects.") },
                })),
            );
    }, [workspaceId, cached]);

    const projects = cached && "list" in cached ? cached.list : [];
    const projectsLoading = Boolean(workspaceId) && !cached;
    const projectsError = cached && "error" in cached ? cached.error : null;
    const wantedProject =
        (workspaceId && projectChoice[workspaceId]) ||
        (workspaceId ? readStorage(projectKey(workspaceId)) : null);
    const project = projects.find((p) => p.id === wantedProject) ?? projects[0] ?? null;

    const selectWorkspace = React.useCallback((id: string) => {
        writeStorage(WORKSPACE_KEY, id);
        setWorkspaceId(id);
    }, []);

    const selectProject = React.useCallback(
        (id: string) => {
            if (!workspaceId) return;
            writeStorage(projectKey(workspaceId), id);
            setProjectChoice((prev) => ({ ...prev, [workspaceId]: id }));
        },
        [workspaceId],
    );

    const createWorkspace = React.useCallback(
        async (name: string) => {
            const created = await createWorkspaceApi(name);
            // The create response has no role; the list includes the creator's role.
            const list = await listWorkspacesApi();
            setWorkspaces(list);
            selectWorkspace(created.id);
            return list.find((w) => w.id === created.id) ?? created;
        },
        [selectWorkspace],
    );

    const renameWorkspace = React.useCallback((updated: WorkspaceItem) => {
        setWorkspaces((prev) => prev.map((w) => (w.id === updated.id ? { ...w, ...updated } : w)));
    }, []);

    const createProject = React.useCallback(
        async (name: string, description?: string) => {
            if (!workspaceId) throw new Error("Select a workspace first.");
            const created = await createProjectApi(workspaceId, name, undefined, description);
            setProjectCache((prev) => {
                const entry = prev[workspaceId];
                const list = entry && "list" in entry ? entry.list : [];
                return { ...prev, [workspaceId]: { list: [created, ...list] } };
            });
            selectProject(created.id);
            return created;
        },
        [workspaceId, selectProject],
    );

    const signOut = React.useCallback(async () => {
        try {
            await logoutApi();
        } finally {
            leavingRef.current = true;
            clearQueryCache();
            router.replace("/login");
        }
    }, [router]);

    const workspace = workspaces.find((w) => w.id === workspaceId) ?? null;
    const role = workspace?.current_user_role ?? "viewer";
    const hasRole = React.useCallback(
        (required: keyof typeof ROLE_RANK) => (ROLE_RANK[role] ?? 0) >= ROLE_RANK[required],
        [role],
    );

    const reloadSession = () => {
        clearQueryCache();
        setProjectCache({});
        setState({ status: "loading" });
        setAttempt((n) => n + 1);
    };

    if (state.status !== "ready") {
        return (
            <>
                {fallback({
                    error: state.status === "error" ? state.message : undefined,
                    retry: reloadSession,
                })}
            </>
        );
    }

    const value: WorkspaceContextValue = {
        user: state.user,
        csrfToken: state.csrfToken,
        workspaces,
        workspace,
        selectWorkspace,
        createWorkspace,
        renameWorkspace,
        projects,
        project,
        projectsLoading,
        projectsError,
        selectProject,
        createProject,
        hasRole,
        signOut,
        reloadSession,
    };
    return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}
