"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, seg, UNAUTHORIZED_EVENT } from "./api";
import type { CurrentUser, Role, Workspace } from "./types";

const WORKSPACE_KEY = "kontexa:workspace";
const LEVEL: Record<Role, number> = { viewer: 1, member: 2, admin: 3, owner: 4 };

interface Session {
    user: CurrentUser;
    workspace: Workspace;
    selectWorkspace: (id: string) => void;
    /** Whether the user's role in this workspace is at least `role`. */
    can: (role: Role) => boolean;
    /** API path inside the current workspace. */
    path: (suffix: string) => string;
}

const SessionContext = React.createContext<Session | null>(null);

export function useSession(): Session {
    const session = React.useContext(SessionContext);
    if (!session) throw new Error("useSession needs a SessionProvider");
    return session;
}

export function useCurrentUser() {
    return useQuery({
        queryKey: ["me"],
        queryFn: () => api<CurrentUser>("/auth/me"),
        staleTime: 60_000,
        retry: false,
    });
}

function storedWorkspace(): string | null {
    return typeof window === "undefined" ? null : localStorage.getItem(WORKSPACE_KEY);
}

/** Loads the user, sends signed-out visitors to the sign-in page, and tracks the workspace. */
export function SessionProvider({
    children,
    fallback,
    failed,
    empty,
}: {
    children: React.ReactNode;
    fallback: React.ReactNode;
    failed: (error: unknown, retry: () => void) => React.ReactNode;
    empty: React.ReactNode;
}) {
    const router = useRouter();
    const client = useQueryClient();
    const me = useCurrentUser();
    const [selected, setSelected] = React.useState(storedWorkspace);

    React.useEffect(() => {
        const signIn = () => {
            client.clear();
            const here = window.location.pathname + window.location.search;
            router.replace(`/login?next=${seg(here)}`);
        };
        window.addEventListener(UNAUTHORIZED_EVENT, signIn);
        return () => window.removeEventListener(UNAUTHORIZED_EVENT, signIn);
    }, [router, client]);

    const user = me.data;
    const workspace =
        user?.workspaces.find((w) => w.workspace_id === selected) ?? user?.workspaces[0];

    const session = React.useMemo<Session | null>(() => {
        if (!user || !workspace) return null;
        return {
            user,
            workspace,
            selectWorkspace: (id) => {
                localStorage.setItem(WORKSPACE_KEY, id);
                setSelected(id);
            },
            can: (role) => LEVEL[workspace.role] >= LEVEL[role],
            path: (suffix) => `/workspaces/${workspace.workspace_id}${suffix}`,
        };
    }, [user, workspace]);

    if (me.error && (me.error as { status?: number }).status !== 401) {
        return failed(me.error, () => void me.refetch());
    }
    if (!user) return fallback;
    if (!session) return empty;
    return <SessionContext.Provider value={session}>{children}</SessionContext.Provider>;
}
