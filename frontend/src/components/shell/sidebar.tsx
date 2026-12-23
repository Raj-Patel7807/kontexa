"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import {
    FolderGit2,
    LayoutDashboard,
    ListChecks,
    LogOut,
    Menu,
    Plus,
    Search,
    Settings,
    X,
} from "lucide-react";
import { errorMessage } from "@/lib/api";
import { logout } from "@/lib/auth";
import { cx } from "@/lib/format";
import { useRepositories } from "@/lib/queries";
import { useSession } from "@/lib/session";
import { Logo } from "@/components/logo";
import { ThemeButton } from "@/components/theme";
import { CreateWorkspace } from "@/components/settings/create-workspace";
import { StatusDot } from "@/components/repository-status";
import { IconButton } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Select } from "@/components/ui/field";
import { useToast } from "@/components/ui/toast";
import { openPalette } from "./command-palette";

export const NAVIGATION = [
    { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
    { href: "/repositories", label: "Repositories", icon: FolderGit2 },
    { href: "/tasks", label: "Tasks", icon: ListChecks },
    { href: "/settings", label: "Settings", icon: Settings },
];

export function useSignOut() {
    const router = useRouter();
    const client = useQueryClient();
    const toast = useToast();
    return async () => {
        try {
            await logout();
            router.replace("/login");
            client.clear();
        } catch (error) {
            toast(errorMessage(error), "bad");
        }
    };
}

function WorkspaceSwitcher() {
    const { user, workspace, selectWorkspace } = useSession();
    const [creating, setCreating] = React.useState(false);
    return (
        <div className="flex items-center gap-1">
            <Select
                aria-label="Workspace"
                value={workspace.workspace_id}
                onChange={(event) => selectWorkspace(event.target.value)}
                className="h-8 min-w-0 px-2"
            >
                {user.workspaces.map((w) => (
                    <option key={w.workspace_id} value={w.workspace_id}>
                        {w.name}
                    </option>
                ))}
            </Select>
            <IconButton label="New workspace" onClick={() => setCreating(true)}>
                <Plus size={16} />
            </IconButton>
            <Dialog open={creating} onClose={() => setCreating(false)} title="New workspace">
                <CreateWorkspace
                    onCreated={(id) => {
                        selectWorkspace(id);
                        setCreating(false);
                    }}
                />
            </Dialog>
        </div>
    );
}

function NavContent() {
    const pathname = usePathname();
    const { user } = useSession();
    const repositories = useRepositories();
    const signOut = useSignOut();
    return (
        <>
            <div className="space-y-2 px-3">
                <WorkspaceSwitcher />
                <button
                    type="button"
                    onClick={openPalette}
                    className="flex h-8 w-full items-center gap-2 rounded-md border px-2 text-[13px] text-faint hover:border-line-strong hover:text-ink"
                >
                    <Search size={14} /> Go to
                    <kbd className="ml-auto font-sans text-xs">Ctrl K</kbd>
                </button>
            </div>
            <nav aria-label="Main" className="mt-4 space-y-0.5 px-3">
                {NAVIGATION.map(({ href, label, icon: Icon }) => {
                    const active = pathname.startsWith(href);
                    return (
                        <Link
                            key={href}
                            href={href}
                            aria-current={active ? "page" : undefined}
                            className={cx(
                                "flex h-8 items-center gap-2.5 rounded-md px-2 text-sm",
                                active
                                    ? "bg-ink font-medium text-canvas"
                                    : "text-muted hover:bg-sunken hover:text-ink",
                            )}
                        >
                            <Icon size={16} /> {label}
                        </Link>
                    );
                })}
            </nav>
            <div className="mt-6 min-h-0 flex-1 overflow-y-auto px-3">
                {repositories.data && repositories.data.length > 0 && (
                    <>
                        <h2 className="px-2 pb-1 text-[13px] text-faint">Open a repository</h2>
                        {repositories.data.map((repo) => (
                            <Link
                                key={repo.id}
                                href={`/repositories/${repo.id}`}
                                title={repo.full_name}
                                className="flex h-7 items-center gap-2.5 rounded-md px-2 text-[13px] text-muted hover:bg-sunken hover:text-ink"
                            >
                                <StatusDot status={repo.index_status} labelled />
                                <span className="truncate">{repo.full_name.split("/")[1]}</span>
                            </Link>
                        ))}
                    </>
                )}
            </div>
            <div className="flex items-center gap-1 border-t px-3 py-2.5">
                <div className="min-w-0 flex-1 pl-2">
                    <p className="truncate text-[13px] font-medium">{user.name || user.email}</p>
                    <p className="truncate text-xs text-faint">{user.email}</p>
                </div>
                <ThemeButton />
                <IconButton label="Sign out" onClick={() => void signOut()}>
                    <LogOut size={16} />
                </IconButton>
            </div>
        </>
    );
}

/** Navigation: a column on wide screens, a drawer behind a button on small ones. */
export function Sidebar() {
    const pathname = usePathname();
    const [openedAt, setOpenedAt] = React.useState<string | null>(null);
    // Going to another page closes the drawer.
    const open = openedAt === pathname;

    React.useEffect(() => {
        if (!open) return;
        const close = (event: KeyboardEvent) => event.key === "Escape" && setOpenedAt(null);
        window.addEventListener("keydown", close);
        return () => window.removeEventListener("keydown", close);
    }, [open]);

    return (
        <>
            <header className="flex h-12 shrink-0 items-center justify-between border-b bg-surface px-4 md:hidden">
                <Logo />
                <IconButton label="Open menu" onClick={() => setOpenedAt(pathname)}>
                    <Menu size={18} />
                </IconButton>
            </header>
            {open && (
                <div
                    className="fixed inset-0 z-40 bg-black/45 md:hidden"
                    onClick={() => setOpenedAt(null)}
                />
            )}
            <aside
                className={cx(
                    "w-60 shrink-0 flex-col border-r bg-surface",
                    open ? "fixed inset-y-0 left-0 z-50 flex" : "hidden md:flex",
                )}
            >
                <div className="flex h-14 items-center justify-between px-5 pr-3">
                    <Link href="/dashboard" className="rounded-sm">
                        <Logo />
                    </Link>
                    {open && (
                        <IconButton label="Close menu" onClick={() => setOpenedAt(null)}>
                            <X size={17} />
                        </IconButton>
                    )}
                </div>
                <NavContent />
            </aside>
        </>
    );
}
