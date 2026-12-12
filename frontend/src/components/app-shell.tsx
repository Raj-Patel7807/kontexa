"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { errorMessage } from "@/app/lib/api";
import { issueCommand } from "@/app/lib/commands";
import { prefetchPage } from "@/app/lib/queries";
import { CommandPalette, type PaletteItem } from "@/components/command-palette";
import { useWorkspace } from "@/components/workspace-provider";
import {
    Alert,
    BookIcon,
    Button,
    ChatIcon,
    ChevronDownIcon,
    CodeIcon,
    FolderIcon,
    GraphIcon,
    Input,
    Kbd,
    LayersIcon,
    LogOutIcon,
    MenuIcon,
    Modal,
    PlugIcon,
    PlusIcon,
    PullRequestIcon,
    SearchIcon,
    SettingsIcon,
    ShieldIcon,
    TaskIcon,
    UploadIcon,
    WorkflowIcon,
    XIcon,
} from "@/components/ui";

type NavItem = { name: string; href: string; Icon: (p: { className?: string }) => React.ReactNode };

const PRIMARY_NAV: NavItem[] = [
    { name: "Chat", href: "/chat", Icon: ChatIcon },
    { name: "Knowledge", href: "/knowledge", Icon: BookIcon },
    { name: "Connections", href: "/connectors", Icon: PlugIcon },
    { name: "Settings", href: "/settings", Icon: SettingsIcon },
];

const TOOLS_NAV: NavItem[] = [
    { name: "Code search", href: "/code", Icon: CodeIcon },
    { name: "Agent tasks", href: "/tasks", Icon: TaskIcon },
    { name: "Pull requests", href: "/pull-requests", Icon: PullRequestIcon },
    { name: "Workflows", href: "/workflows", Icon: WorkflowIcon },
    { name: "Context graph", href: "/context-graph", Icon: GraphIcon },
    { name: "Tools & approvals", href: "/tools", Icon: ShieldIcon },
];

function subscribeNothing(): () => void {
    return () => undefined;
}

/** "⌘" on Apple platforms, "Ctrl" elsewhere; resolved after hydration. */
function useModKey(): string {
    return React.useSyncExternalStore(
        subscribeNothing,
        () => (/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl"),
        () => "Ctrl",
    );
}

function isActive(pathname: string, href: string): boolean {
    return pathname === href || pathname.startsWith(`${href}/`);
}

function NavLink({ href, name, Icon, pathname, onNavigate, onIntent }: NavItem & {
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
            className={`group relative flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-sm transition-colors ${
                active ? "bg-white/[0.06] text-white" : "text-zinc-400 hover:bg-white/[0.03] hover:text-zinc-100"
            }`}
        >
            {active && <span aria-hidden="true" className="absolute inset-y-1.5 -left-2 w-0.5 rounded-full bg-indigo-400" />}
            <Icon className={`h-4 w-4 shrink-0 ${active ? "text-indigo-300" : "text-zinc-500 group-hover:text-zinc-300"}`} />
            {name}
        </Link>
    );
}

function Brand() {
    return (
        <Link href="/chat" className="flex items-center gap-2.5 text-[15px] font-semibold tracking-tight text-white">
            <span
                aria-hidden="true"
                className="flex h-7 w-7 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 font-mono text-xs shadow-glow"
            >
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
    "h-8 w-full min-w-0 appearance-none rounded-lg border border-white/[0.08] bg-white/[0.03] pl-2.5 pr-7 text-sm text-zinc-200 transition-colors hover:border-white/15 focus:border-indigo-500/80 focus:outline-none disabled:opacity-60";

/** Native select (keyboard and screen-reader friendly) with a custom chevron. */
function Switcher(props: React.SelectHTMLAttributes<HTMLSelectElement>) {
    return (
        <div className="relative min-w-0 flex-1">
            <select className={selectClass} {...props} />
            <ChevronDownIcon className="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-500" />
        </div>
    );
}

export function AppShell({ children }: { children: React.ReactNode }) {
    const pathname = usePathname() ?? "";
    const router = useRouter();
    const ws = useWorkspace();
    const modKey = useModKey();
    const [paletteOpen, setPaletteOpen] = React.useState(false);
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

    // Ctrl/⌘+K opens the command menu from anywhere in the app.
    React.useEffect(() => {
        const onKey = (e: KeyboardEvent) => {
            if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
                e.preventDefault();
                setPaletteOpen((v) => !v);
            }
        };
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, []);

    const closeDrawer = () => setDrawerOpen(false);
    // Start loading a page's data when the pointer or focus reaches its link.
    const warm = (href: string) => prefetchPage(href, ws.workspace?.id ?? null, ws.project?.id ?? null);
    const canCreateProject = ws.hasRole("member");

    const go = (href: string) => {
        warm(href);
        router.push(href);
    };
    const paletteItems: PaletteItem[] = [
        { id: "new-chat", group: "Actions", label: "New chat", icon: <PlusIcon />, keywords: "conversation ask", run: () => (pathname === "/chat" ? issueCommand("new-chat") : go("/chat")) },
        ...(ws.project && canCreateProject
            ? [
                  {
                      id: "upload",
                      group: "Actions",
                      label: "Add document",
                      icon: <UploadIcon />,
                      keywords: "upload file knowledge",
                      run: () => {
                          issueCommand("upload-document");
                          if (pathname !== "/knowledge") go("/knowledge");
                      },
                  },
              ]
            : []),
        ...(canCreateProject && ws.workspace ? [{ id: "new-project", group: "Actions", label: "Create project", icon: <FolderIcon />, run: () => setCreating("project") }] : []),
        { id: "new-workspace", group: "Actions", label: "Create workspace", icon: <LayersIcon />, run: () => setCreating("workspace") },
        ...[...PRIMARY_NAV, ...TOOLS_NAV].map(({ name, href, Icon }) => ({
            id: `nav:${href}`,
            group: "Go to",
            label: name,
            icon: <Icon className="h-4 w-4" />,
            hint: isActive(pathname, href) ? "Current" : undefined,
            run: () => go(href),
        })),
        ...ws.projects
            .filter((p) => p.id !== ws.project?.id)
            .map((p) => ({ id: `project:${p.id}`, group: "Switch project", label: p.name, icon: <FolderIcon />, keywords: "project", run: () => ws.selectProject(p.id) })),
        ...ws.workspaces
            .filter((w) => w.id !== ws.workspace?.id)
            .map((w) => ({ id: `workspace:${w.id}`, group: "Switch workspace", label: w.name, icon: <LayersIcon />, keywords: "workspace", run: () => ws.selectWorkspace(w.id) })),
        { id: "sign-out", group: "Account", label: "Sign out", icon: <LogOutIcon />, keywords: "logout", run: () => void ws.signOut() },
    ];

    const sidebar = (
        <div className="flex h-full flex-col">
            <div className="hidden items-center px-4 py-4 md:flex">
                <Brand />
            </div>

            <div className="px-3 pb-3 pt-3 md:pt-0">
                <button
                    type="button"
                    onClick={() => {
                        closeDrawer();
                        setPaletteOpen(true);
                    }}
                    className="flex h-8 w-full items-center gap-2 rounded-lg border border-white/[0.08] bg-white/[0.02] px-2.5 text-sm text-zinc-500 transition-colors hover:border-white/15 hover:text-zinc-300"
                >
                    <SearchIcon className="h-3.5 w-3.5" />
                    <span className="flex-1 text-left">Search or jump to…</span>
                    <Kbd>{modKey === "⌘" ? "⌘K" : "Ctrl K"}</Kbd>
                </button>
            </div>

            <div className="space-y-3 border-b border-white/[0.06] px-3 pb-4">
                <div>
                    <label htmlFor="workspace-select" className="mb-1.5 block text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                        Workspace
                    </label>
                    <div className="flex gap-1.5">
                        <Switcher
                            id="workspace-select"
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
                        </Switcher>
                        <Button variant="outline" size="sm" className="w-8 px-0" aria-label="Create workspace" title="Create workspace" onClick={() => setCreating("workspace")}>
                            <PlusIcon className="h-3.5 w-3.5" />
                        </Button>
                    </div>
                </div>
                {ws.workspace && (
                    <div>
                        <label htmlFor="project-select" className="mb-1.5 block text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                            Project
                        </label>
                        <div className="flex gap-1.5">
                            <Switcher
                                id="project-select"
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
                            </Switcher>
                            <Button
                                variant="outline"
                                size="sm"
                                className="w-8 px-0"
                                aria-label="Create project"
                                title={canCreateProject ? "Create project" : "Viewers cannot create projects"}
                                disabled={!canCreateProject}
                                onClick={() => setCreating("project")}
                            >
                                <PlusIcon className="h-3.5 w-3.5" />
                            </Button>
                        </div>
                    </div>
                )}
            </div>

            <nav aria-label="Main" className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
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
                        className="flex w-full items-center justify-between rounded-md px-2.5 py-1 text-[11px] font-medium uppercase tracking-wider text-zinc-500 hover:text-zinc-300"
                    >
                        Developer tools
                        <ChevronDownIcon className={`h-3.5 w-3.5 transition-transform ${toolsOpen ? "" : "-rotate-90"}`} />
                    </button>
                    {toolsOpen && (
                        <div id="tools-nav" className="mt-1 space-y-0.5 animate-fade-in">
                            {TOOLS_NAV.map((item) => (
                                <NavLink key={item.href} {...item} pathname={pathname} onNavigate={closeDrawer} onIntent={warm} />
                            ))}
                        </div>
                    )}
                </div>
            </nav>

            <div className="border-t border-white/[0.06] p-3">
                <div className="flex items-center gap-2.5 rounded-lg p-1.5">
                    <span
                        aria-hidden="true"
                        className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-zinc-600 to-zinc-800 text-xs font-semibold text-white ring-1 ring-white/10"
                    >
                        {(ws.user.name?.[0] || ws.user.email[0] || "?").toUpperCase()}
                    </span>
                    <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-medium text-zinc-200">{ws.user.name || ws.user.email}</p>
                        <p className="truncate text-xs text-zinc-500">
                            {ws.workspace ? <span className="capitalize">{ws.workspace.current_user_role} · </span> : ""}
                            {ws.user.email}
                        </p>
                    </div>
                    <button
                        type="button"
                        onClick={() => void ws.signOut()}
                        aria-label="Sign out"
                        title="Sign out"
                        className="rounded-md p-1.5 text-zinc-500 transition-colors hover:bg-white/[0.06] hover:text-zinc-200"
                    >
                        <LogOutIcon className="h-4 w-4" />
                    </button>
                </div>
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

            <header className="flex items-center justify-between border-b border-white/[0.06] bg-surface/80 px-4 py-2.5 backdrop-blur md:hidden">
                <Brand />
                <div className="flex items-center gap-1">
                <button
                    type="button"
                    onClick={() => setPaletteOpen(true)}
                    className="rounded-md p-1.5 text-zinc-300 hover:bg-white/[0.06]"
                    aria-label="Search or jump to"
                >
                    <SearchIcon className="h-5 w-5" />
                </button>
                <button
                    type="button"
                    onClick={() => setDrawerOpen(true)}
                    className="rounded-md p-1.5 text-zinc-300 hover:bg-zinc-800"
                    aria-label="Open navigation"
                    aria-expanded={drawerOpen}
                    aria-controls="mobile-nav"
                >
                    <MenuIcon className="h-5 w-5" />
                </button>
                </div>
            </header>

            {drawerOpen && (
                <div className="fixed inset-0 z-40 md:hidden">
                    <div className="absolute inset-0 bg-black/60 backdrop-blur-sm animate-fade-in" aria-hidden="true" onClick={closeDrawer} />
                    <aside
                        id="mobile-nav"
                        aria-label="Navigation"
                        className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col border-r border-white/[0.06] bg-surface shadow-pop animate-[slide-in-left_220ms_cubic-bezier(0.16,1,0.3,1)_both]"
                    >
                        <div className="flex items-center justify-between px-4 py-3">
                            <Brand />
                            <button type="button" onClick={closeDrawer} aria-label="Close navigation" className="rounded-md p-1 text-zinc-400 hover:bg-white/[0.06]">
                                <XIcon className="h-4 w-4" />
                            </button>
                        </div>
                        <div className="min-h-0 flex-1">{sidebar}</div>
                    </aside>
                </div>
            )}

            <aside aria-label="Navigation" className="hidden w-64 shrink-0 border-r border-white/[0.06] bg-surface/60 md:block">
                {sidebar}
            </aside>

            <main id="main-content" tabIndex={-1} className="flex min-h-0 min-w-0 flex-1 flex-col overflow-y-auto focus:outline-none">
                {!online && (
                    <div role="status" className="border-b border-amber-500/20 bg-amber-500/[0.08] px-4 py-1.5 text-center text-xs text-amber-200">
                        You are offline. Changes will fail until the connection returns.
                    </div>
                )}
                {ws.workspaces.length === 0 ? (
                    <div className="m-auto max-w-sm p-6 text-center animate-slide-up">
                        <span
                            aria-hidden="true"
                            className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-xl border border-indigo-500/20 bg-indigo-500/10 text-indigo-300 shadow-[0_0_32px_-6px_rgb(99_102_241/0.6)]"
                        >
                            <LayersIcon className="h-6 w-6" />
                        </span>
                        <h1 className="text-lg font-semibold">Create your first workspace</h1>
                        <p className="mt-1 text-sm text-zinc-400">
                            Workspaces hold your conversations, documents and connections. You can invite teammates later.
                        </p>
                        <Button className="mt-4" onClick={() => setCreating("workspace")}>
                            Create workspace
                        </Button>
                    </div>
                ) : ws.projectsLoading ? (
                    <div role="status" aria-label="Loading projects" className="space-y-4 p-6">
                        <div className="skeleton h-7 w-48 rounded-md" />
                        <div className="skeleton h-4 w-72 rounded-md" />
                        <div className="skeleton h-40 w-full rounded-xl" />
                    </div>
                ) : (
                    // Remount the page per workspace and project so no state leaks between them.
                    // The inner key replays a short fade whenever the page changes.
                    <React.Fragment key={`${ws.workspace?.id}:${ws.project?.id ?? ""}`}>
                        <div key={pathname} className="flex min-h-0 flex-1 flex-col animate-fade-in">
                            {children}
                        </div>
                    </React.Fragment>
                )}
            </main>

            <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} items={paletteItems} />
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
        <div className="m-auto max-w-sm p-6 text-center animate-slide-up">
            <span
                aria-hidden="true"
                className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-xl border border-indigo-500/20 bg-indigo-500/10 text-indigo-300"
            >
                <FolderIcon className="h-6 w-6" />
            </span>
            <h2 className="text-base font-semibold">No project yet</h2>
            <p className="mt-1 text-sm text-zinc-400">
                {what} belong to a project. Create one with the + next to the project selector.
            </p>
        </div>
    );
}
