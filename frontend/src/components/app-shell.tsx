"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { errorMessage } from "@/app/lib/api";
import { prefetchPage } from "@/app/lib/queries";
import { useWorkspace } from "@/components/workspace-provider";
import { Alert, Button, Input, Modal } from "@/components/ui";

const PRIMARY_NAV = [
    { name: "Chat", href: "/chat" },
    { name: "Knowledge", href: "/knowledge" },
    { name: "Connections", href: "/connectors" },
    { name: "Settings", href: "/settings" },
];

const TOOLS_NAV = [
    { name: "Code search", href: "/code" },
    { name: "Agent tasks", href: "/tasks" },
    { name: "Pull requests", href: "/pull-requests" },
    { name: "Workflows", href: "/workflows" },
    { name: "Context graph", href: "/context-graph" },
    { name: "Tools & approvals", href: "/tools" },
];

function isActive(pathname: string, href: string): boolean {
    return pathname === href || pathname.startsWith(`${href}/`);
}

function NavLink({ href, name, pathname, onNavigate, onIntent }: {
    href: string;
    name: string;
    pathname: string;
    onNavigate: () => void;
    onIntent: (href: string) => void;
}) {
    const active = isActive(pathname, href);
    return (
        <Link
            href={href}
            onClick={onNavigate}
            onMouseEnter={() => onIntent(href)}
            onFocus={() => onIntent(href)}
            aria-current={active ? "page" : undefined}
            className={`block rounded-md px-2.5 py-1.5 text-sm transition-colors ${
                active ? "bg-zinc-800 text-white" : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-100"
            }`}
        >
            {name}
        </Link>
    );
}

function Brand() {
    return (
        <Link href="/chat" className="flex items-center gap-2 text-sm font-semibold text-white">
            <span aria-hidden="true" className="flex h-6 w-6 items-center justify-center rounded-md bg-indigo-600 font-mono text-xs">
                K
            </span>
            Kontexa
        </Link>
    );
}

/** Small "create" form used for both workspaces and projects. */
function CreateDialog({
    open,
    onClose,
    title,
    description,
    label,
    placeholder,
    onCreate,
}: {
    open: boolean;
    onClose: () => void;
    title: string;
    description: string;
    label: string;
    placeholder: string;
    onCreate: (name: string) => Promise<unknown>;
}) {
    const [name, setName] = React.useState("");
    const [busy, setBusy] = React.useState(false);
    const [error, setError] = React.useState<string | null>(null);
    const close = () => {
        setName("");
        setError(null);
        onClose();
    };
    return (
        <Modal isOpen={open} onClose={close} title={title} description={description}>
            <form
                className="space-y-4"
                onSubmit={async (e) => {
                    e.preventDefault();
                    if (!name.trim()) return;
                    setBusy(true);
                    setError(null);
                    try {
                        await onCreate(name.trim());
                        close();
                    } catch (err) {
                        setError(errorMessage(err));
                    } finally {
                        setBusy(false);
                    }
                }}
            >
                <Input label={label} required maxLength={100} placeholder={placeholder} value={name} onChange={(e) => setName(e.target.value)} />
                {error && <Alert>{error}</Alert>}
                <div className="flex justify-end gap-2">
                    <Button type="button" variant="ghost" size="sm" onClick={close}>
                        Cancel
                    </Button>
                    <Button type="submit" size="sm" isLoading={busy} disabled={!name.trim()}>
                        Create
                    </Button>
                </div>
            </form>
        </Modal>
    );
}

function subscribeOnline(onChange: () => void): () => void {
    window.addEventListener("online", onChange);
    window.addEventListener("offline", onChange);
    return () => {
        window.removeEventListener("online", onChange);
        window.removeEventListener("offline", onChange);
    };
}

const selectClass =
    "min-w-0 flex-1 rounded-md border border-zinc-800 bg-zinc-900 px-2 py-1.5 text-sm text-zinc-200 focus:border-indigo-500 focus:outline-none disabled:opacity-60";

export function AppShell({ children }: { children: React.ReactNode }) {
    const pathname = usePathname() ?? "";
    const ws = useWorkspace();
    const [drawerOpen, setDrawerOpen] = React.useState(false);
    const [toolsOpen, setToolsOpen] = React.useState(() => TOOLS_NAV.some((i) => isActive(pathname, i.href)));
    const [creating, setCreating] = React.useState<"workspace" | "project" | null>(null);
    const online = React.useSyncExternalStore(subscribeOnline, () => navigator.onLine, () => true);

    React.useEffect(() => {
        if (!drawerOpen) return;
        const onKey = (e: KeyboardEvent) => e.key === "Escape" && setDrawerOpen(false);
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [drawerOpen]);

    const closeDrawer = () => setDrawerOpen(false);
    // Start loading a page's data when the pointer or focus reaches its link.
    const warm = (href: string) => prefetchPage(href, ws.workspace?.id ?? null, ws.project?.id ?? null);
    const canCreateProject = ws.hasRole("member");

    const sidebar = (
        <div className="flex h-full flex-col">
            <div className="hidden items-center px-4 py-3.5 md:flex">
                <Brand />
            </div>

            <div className="space-y-3 border-b border-zinc-800/80 px-3 pb-3 pt-3 md:pt-0">
                <div>
                    <label htmlFor="workspace-select" className="mb-1 block text-xs text-zinc-500">
                        Workspace
                    </label>
                    <div className="flex gap-1.5">
                        <select
                            id="workspace-select"
                            className={selectClass}
                            value={ws.workspace?.id ?? ""}
                            onChange={(e) => ws.selectWorkspace(e.target.value)}
                            disabled={ws.workspaces.length === 0}
                        >
                            {ws.workspaces.length === 0 && <option value="">No workspace</option>}
                            {ws.workspaces.map((w) => (
                                <option key={w.id} value={w.id}>
                                    {w.name}
                                </option>
                            ))}
                        </select>
                        <Button variant="outline" size="sm" aria-label="Create workspace" title="Create workspace" onClick={() => setCreating("workspace")}>
                            +
                        </Button>
                    </div>
                </div>
                {ws.workspace && (
                    <div>
                        <label htmlFor="project-select" className="mb-1 block text-xs text-zinc-500">
                            Project
                        </label>
                        <div className="flex gap-1.5">
                            <select
                                id="project-select"
                                className={selectClass}
                                value={ws.project?.id ?? ""}
                                onChange={(e) => ws.selectProject(e.target.value)}
                                disabled={ws.projectsLoading || ws.projects.length === 0}
                            >
                                {ws.projectsLoading && <option value="">Loading…</option>}
                                {!ws.projectsLoading && ws.projects.length === 0 && <option value="">No projects</option>}
                                {ws.projects.map((p) => (
                                    <option key={p.id} value={p.id}>
                                        {p.name}
                                    </option>
                                ))}
                            </select>
                            <Button
                                variant="outline"
                                size="sm"
                                aria-label="Create project"
                                title={canCreateProject ? "Create project" : "Viewers cannot create projects"}
                                disabled={!canCreateProject}
                                onClick={() => setCreating("project")}
                            >
                                +
                            </Button>
                        </div>
                    </div>
                )}
            </div>

            <nav aria-label="Main" className="flex-1 space-y-4 overflow-y-auto px-2 py-3">
                <div className="space-y-0.5">
                    {PRIMARY_NAV.map((item) => (
                        <NavLink key={item.href} {...item} pathname={pathname} onNavigate={closeDrawer} onIntent={warm} />
                    ))}
                </div>
                <div>
                    <button
                        type="button"
                        aria-expanded={toolsOpen}
                        aria-controls="tools-nav"
                        onClick={() => setToolsOpen((v) => !v)}
                        className="flex w-full items-center justify-between rounded-md px-2.5 py-1.5 text-xs font-medium text-zinc-500 hover:text-zinc-300"
                    >
                        Developer tools
                        <span aria-hidden="true">{toolsOpen ? "−" : "+"}</span>
                    </button>
                    {toolsOpen && (
                        <div id="tools-nav" className="mt-0.5 space-y-0.5">
                            {TOOLS_NAV.map((item) => (
                                <NavLink key={item.href} {...item} pathname={pathname} onNavigate={closeDrawer} onIntent={warm} />
                            ))}
                        </div>
                    )}
                </div>
            </nav>

            <div className="border-t border-zinc-800/80 p-3">
                <div className="flex items-center gap-2.5">
                    <span aria-hidden="true" className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-zinc-800 text-xs font-semibold text-zinc-200">
                        {(ws.user.name?.[0] || ws.user.email[0] || "?").toUpperCase()}
                    </span>
                    <div className="min-w-0 flex-1">
                        <p className="truncate text-sm text-zinc-200">{ws.user.name || ws.user.email}</p>
                        <p className="truncate text-xs text-zinc-500">
                            {ws.workspace ? `${ws.workspace.current_user_role} · ` : ""}
                            {ws.user.email}
                        </p>
                    </div>
                </div>
                <Button variant="ghost" size="sm" className="mt-2 w-full justify-start" onClick={() => void ws.signOut()}>
                    Sign out
                </Button>
            </div>
        </div>
    );

    return (
        <div className="flex h-dvh flex-col bg-canvas text-zinc-100 md:flex-row">
            <a
                href="#main-content"
                className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded-md focus:bg-indigo-600 focus:px-3 focus:py-2 focus:text-sm focus:text-white"
            >
                Skip to main content
            </a>

            <header className="flex items-center justify-between border-b border-zinc-800 px-4 py-2.5 md:hidden">
                <Brand />
                <button
                    type="button"
                    onClick={() => setDrawerOpen(true)}
                    className="rounded-md p-1.5 text-zinc-300 hover:bg-zinc-800"
                    aria-label="Open navigation"
                    aria-expanded={drawerOpen}
                    aria-controls="mobile-nav"
                >
                    <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden="true">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h16" />
                    </svg>
                </button>
            </header>

            {drawerOpen && (
                <div className="fixed inset-0 z-40 md:hidden">
                    <div className="absolute inset-0 bg-black/60" aria-hidden="true" onClick={closeDrawer} />
                    <aside id="mobile-nav" aria-label="Navigation" className="absolute inset-y-0 left-0 w-72 max-w-[85vw] border-r border-zinc-800 bg-surface">
                        <div className="flex items-center justify-between px-4 py-3">
                            <Brand />
                            <button type="button" onClick={closeDrawer} aria-label="Close navigation" className="rounded-md p-1 text-zinc-400 hover:bg-zinc-800">
                                ✕
                            </button>
                        </div>
                        {sidebar}
                    </aside>
                </div>
            )}

            <aside aria-label="Navigation" className="hidden w-60 shrink-0 border-r border-zinc-800/80 bg-surface md:block">
                {sidebar}
            </aside>

            <main id="main-content" tabIndex={-1} className="flex min-h-0 min-w-0 flex-1 flex-col overflow-y-auto focus:outline-none">
                {!online && (
                    <div role="status" className="border-b border-amber-900/60 bg-amber-950/40 px-4 py-1.5 text-center text-xs text-amber-200">
                        You are offline. Changes will fail until the connection returns.
                    </div>
                )}
                {ws.workspaces.length === 0 ? (
                    <div className="m-auto max-w-sm p-6 text-center">
                        <h1 className="text-lg font-semibold">Create your first workspace</h1>
                        <p className="mt-1 text-sm text-zinc-400">
                            Workspaces hold your conversations, documents and connections. You can invite teammates later.
                        </p>
                        <Button className="mt-4" onClick={() => setCreating("workspace")}>
                            Create workspace
                        </Button>
                    </div>
                ) : ws.projectsLoading ? (
                    <p role="status" className="p-6 text-sm text-zinc-400">
                        Loading projects…
                    </p>
                ) : (
                    // Remount the page per workspace and project so no state leaks between them.
                    <React.Fragment key={`${ws.workspace?.id}:${ws.project?.id ?? ""}`}>{children}</React.Fragment>
                )}
            </main>

            <CreateDialog
                open={creating === "workspace"}
                onClose={() => setCreating(null)}
                title="Create workspace"
                description="A workspace is shared with the members you invite."
                label="Workspace name"
                placeholder="e.g. Platform team"
                onCreate={ws.createWorkspace}
            />
            <CreateDialog
                open={creating === "project"}
                onClose={() => setCreating(null)}
                title="Create project"
                description="Projects group documents and linked repositories."
                label="Project name"
                placeholder="e.g. Payments API"
                onCreate={(name) => ws.createProject(name)}
            />
        </div>
    );
}

/** Shown on pages that need a project when the workspace has none. */
export function NeedsProject({ what }: { what: string }) {
    const ws = useWorkspace();
    if (ws.projectsError) {
        return (
            <div className="p-6">
                <Alert>{ws.projectsError}</Alert>
            </div>
        );
    }
    return (
        <div className="m-auto max-w-sm p-6 text-center">
            <h2 className="text-base font-semibold">No project yet</h2>
            <p className="mt-1 text-sm text-zinc-400">
                {what} belong to a project. Create one with the + next to the project selector.
            </p>
        </div>
    );
}
