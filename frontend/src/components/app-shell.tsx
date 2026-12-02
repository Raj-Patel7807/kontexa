"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { UserProfile, logoutApi } from "@/app/lib/auth";
import { WorkspaceItem } from "@/app/lib/workspaces";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

export interface AppShellProps {
    user: UserProfile;
    workspaces: WorkspaceItem[];
    currentWorkspace: WorkspaceItem | null;
    onSelectWorkspace: (workspace: WorkspaceItem) => void;
    onOpenCreateWorkspace: () => void;
    csrfToken: string;
    children: React.ReactNode;
}

export function AppShell({
    user,
    workspaces,
    currentWorkspace,
    onSelectWorkspace,
    onOpenCreateWorkspace,
    csrfToken,
    children,
}: AppShellProps) {
    const pathname = usePathname();
    const router = useRouter();
    const [mobileMenuOpen, setMobileMenuOpen] = React.useState(false);
    const [userMenuOpen, setUserMenuOpen] = React.useState(false);

    const handleLogout = async () => {
        try {
            await logoutApi(csrfToken);
            router.push("/login");
        } catch {
            router.push("/login");
        }
    };

    const navGroups = [
        {
            label: "Workspace",
            items: [
                { name: "Overview", href: "/dashboard" },
                { name: "Repositories", href: "/repositories" },
                { name: "Knowledge", href: "/knowledge" },
            ],
        },
        {
            label: "Development",
            items: [
                { name: "AI Chat", href: "/chat" },
                { name: "Code Intelligence", href: "/code" },
                { name: "Agent Tasks", href: "/tasks" },
                { name: "Pull Requests", href: "/pull-requests" },
            ],
        },
        {
            label: "Insights",
            items: [
                { name: "Workflows", href: "/workflows" },
                { name: "Context Graph", href: "/context-graph" },
                { name: "Tools & Policies", href: "/tools" },
            ],
        },
        {
            label: "Settings",
            items: [
                { name: "Integrations", href: "/connectors" },
                { name: "Settings", href: "/settings" },
            ],
        },
    ];

    return (
        <div className="min-h-screen flex flex-col md:flex-row bg-[#09090b] text-zinc-100">
            <a
                href="#main-content"
                className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:px-3 focus:py-2 focus:rounded-md focus:bg-indigo-600 focus:text-white focus:text-xs focus:font-semibold"
            >
                Skip to main content
            </a>
            {/* Mobile Top Header */}
            <div className="md:hidden flex items-center justify-between px-4 py-3 bg-zinc-950 border-b border-zinc-800">
                <Link
                    href="/dashboard"
                    className="text-sm font-semibold text-white flex items-center gap-2"
                >
                    <span className="h-6 w-6 rounded-md bg-indigo-600 flex items-center justify-center font-mono text-xs">
                        K
                    </span>
                    Kontexa
                </Link>
                <button
                    type="button"
                    onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
                    className="p-1.5 rounded-md text-zinc-400 hover:text-white hover:bg-zinc-800"
                    aria-label="Toggle navigation"
                    aria-expanded={mobileMenuOpen}
                >
                    <svg
                        className="w-5 h-5"
                        fill="none"
                        viewBox="0 0 24 24"
                        stroke="currentColor"
                    >
                        <path
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            strokeWidth={2}
                            d={
                                mobileMenuOpen
                                    ? "M6 18L18 6M6 6l12 12"
                                    : "M4 6h16M4 12h16M4 18h16"
                            }
                        />
                    </svg>
                </button>
            </div>

            {/* Sidebar Navigation */}
            <aside
                className={`${
                    mobileMenuOpen ? "flex" : "hidden"
                } md:flex flex-col w-full md:w-60 bg-zinc-950 border-r border-zinc-800/80 shrink-0 select-none z-20`}
            >
                {/* Brand Header */}
                <div className="hidden md:flex items-center gap-2.5 px-4 py-3.5 border-b border-zinc-800/80">
                    <span className="h-6 w-6 rounded-md bg-indigo-600 flex items-center justify-center font-semibold text-white font-mono text-xs">
                        K
                    </span>
                    <span className="text-sm font-semibold text-white tracking-tight">
                        Kontexa
                    </span>
                </div>

                {/* Workspace Switcher */}
                <div className="px-3 py-3 border-b border-zinc-800/60">
                    <label
                        htmlFor="workspace-select"
                        className="text-[10px] font-semibold uppercase tracking-wider text-zinc-500 mb-1.5 block"
                    >
                        Workspace
                    </label>
                    <div className="flex items-center gap-1.5">
                        <select
                            id="workspace-select"
                            value={currentWorkspace?.id || ""}
                            onChange={(e) => {
                                const found = workspaces.find(
                                    (w) => w.id === e.target.value
                                );
                                if (found) onSelectWorkspace(found);
                            }}
                            className="flex-1 min-w-0 rounded-md border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-xs text-zinc-200 focus:border-indigo-500 focus:outline-none"
                        >
                            {workspaces.map((ws) => (
                                <option key={ws.id} value={ws.id}>
                                    {ws.name}
                                </option>
                            ))}
                        </select>
                        <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            onClick={onOpenCreateWorkspace}
                            aria-label="Create workspace"
                            className="px-2 py-1 text-xs"
                        >
                            +
                        </Button>
                    </div>
                </div>

                {/* Grouped Navigation */}
                <nav
                    aria-label="Primary Navigation"
                    className="flex-1 overflow-y-auto px-2.5 py-3 space-y-5"
                >
                    {navGroups.map((group) => (
                        <div key={group.label}>
                            <div className="px-2.5 mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
                                {group.label}
                            </div>
                            <div className="space-y-0.5">
                                {group.items.map((item) => {
                                    const isActive =
                                        pathname === item.href ||
                                        pathname?.startsWith(`${item.href}/`);
                                    return (
                                        <Link
                                            key={item.href}
                                            href={item.href}
                                            aria-current={isActive ? "page" : undefined}
                                            onClick={() => setMobileMenuOpen(false)}
                                            className={`flex items-center px-2.5 py-1.5 rounded-md text-xs font-medium transition-colors ${
                                                isActive
                                                    ? "bg-zinc-800 text-white"
                                                    : "text-zinc-400 hover:text-zinc-100 hover:bg-zinc-900"
                                            }`}
                                        >
                                            {item.name}
                                        </Link>
                                    );
                                })}
                            </div>
                        </div>
                    ))}
                </nav>

                {/* User Account Footer */}
                <div className="p-3 border-t border-zinc-800/80">
                    <div className="relative">
                        <button
                            type="button"
                            onClick={() => setUserMenuOpen(!userMenuOpen)}
                            className="w-full flex items-center justify-between p-2 rounded-md hover:bg-zinc-900 transition-colors text-left"
                        >
                            <div className="flex items-center gap-2.5 overflow-hidden">
                                <div className="h-7 w-7 rounded-full bg-zinc-800 border border-zinc-700 flex items-center justify-center text-xs font-semibold text-indigo-400 shrink-0">
                                    {user.name
                                        ? user.name[0].toUpperCase()
                                        : user.email[0].toUpperCase()}
                                </div>
                                <div className="overflow-hidden">
                                    <p className="text-xs font-medium text-zinc-200 truncate">
                                        {user.name || user.email}
                                    </p>
                                    <p className="text-[10px] text-zinc-500 truncate">
                                        {user.email}
                                    </p>
                                </div>
                            </div>
                        </button>

                        {userMenuOpen && (
                            <div className="absolute bottom-full left-0 mb-1 w-full rounded-md bg-zinc-900 border border-zinc-800 p-1 shadow-xl z-30">
                                <div className="px-3 py-2 border-b border-zinc-800 text-xs">
                                    <span className="text-zinc-500 block text-[10px]">
                                        Active Role
                                    </span>
                                    <Badge variant="info" className="mt-1">
                                        {currentWorkspace?.current_user_role || "User"}
                                    </Badge>
                                </div>
                                <button
                                    type="button"
                                    onClick={handleLogout}
                                    className="w-full text-left px-3 py-2 text-xs text-rose-400 hover:bg-rose-950/40 rounded transition-colors"
                                >
                                    Sign Out
                                </button>
                            </div>
                        )}
                    </div>
                </div>
            </aside>

            {/* Main Content Pane */}
            <main
                id="main-content"
                className="flex-1 flex flex-col min-w-0 overflow-y-auto"
            >
                {children}
            </main>
        </div>
    );
}
