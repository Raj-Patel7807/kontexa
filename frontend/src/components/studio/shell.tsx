"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronLeft, GitBranch, RefreshCw, Search } from "lucide-react";
import { cx } from "@/lib/format";
import { useSend } from "@/lib/queries";
import { useSession } from "@/lib/session";
import { useTitle } from "@/lib/use-title";
import type { Repository } from "@/lib/types";
import { DemoBanner } from "@/components/shell/demo-banner";
import { openPalette } from "@/components/shell/command-palette";
import { ThemeButton } from "@/components/theme";
import { Button, IconButton } from "@/components/ui/button";
import { EmptyState, Notice, WorkingBar } from "@/components/ui/states";
import { STUDIO_TOOLS } from "./tools";

const RepositoryContext = React.createContext<Repository | null>(null);

/** The repository the studio is open on. */
export function useStudioRepository(): Repository {
    const repository = React.useContext(RepositoryContext);
    if (!repository) throw new Error("useStudioRepository needs the studio shell");
    return repository;
}

export function StudioShell({
    repository: repo,
    children,
}: {
    repository: Repository;
    children: React.ReactNode;
}) {
    const { can } = useSession();
    const pathname = usePathname();
    const base = `/repositories/${repo.id}`;
    const current = pathname.slice(base.length + 1).split("/")[0];
    const sync = useSend<void>(() => [`/repositories/${repo.id}/sync`, { method: "POST" }], {
        invalidate: [["repository", repo.id, "info"], ["repositories"]],
    });
    const busy = repo.index_status === "pending" || repo.index_status === "indexing";
    const [owner, name] = repo.full_name.split("/");
    const tool = STUDIO_TOOLS.find((t) => t.slug === current);
    useTitle(`${tool?.label ?? "Repository"}, ${repo.full_name}`);
    // Settings and tasks work without an index; everything else reads code.
    const usable = repo.indexed_at !== null || current === "settings" || current === "tasks";

    return (
        <RepositoryContext.Provider value={repo}>
            <div className="flex h-full flex-col">
                <DemoBanner />
                <header className="flex h-12 shrink-0 items-center gap-2 border-b bg-surface pl-2 pr-3">
                    <Link
                        href="/repositories"
                        aria-label="All repositories"
                        title="All repositories"
                        className="flex h-8 w-8 items-center justify-center rounded-md text-muted hover:bg-sunken hover:text-ink"
                    >
                        <ChevronLeft size={18} />
                    </Link>
                    <span className="min-w-0 truncate">
                        <span className="hidden text-muted sm:inline">{owner}/</span>
                        <span className="font-semibold">{name}</span>
                    </span>
                    <span className="ml-2 hidden min-w-0 items-center gap-1.5 text-[13px] text-muted sm:flex">
                        <GitBranch size={14} />
                        <span className="truncate">{repo.branch}</span>
                        {repo.indexed_commit && (
                            <span className="font-mono text-xs text-faint">
                                {repo.indexed_commit.slice(0, 7)}
                            </span>
                        )}
                    </span>
                    <span className="ml-auto flex items-center gap-1">
                        {can("member") && (
                            <Button
                                size="sm"
                                variant="ghost"
                                disabled={busy || sync.isPending}
                                onClick={() => sync.mutate()}
                            >
                                <RefreshCw size={14} className={busy ? "animate-spin" : undefined} />
                                {busy ? "Indexing" : "Sync"}
                            </Button>
                        )}
                        <IconButton label="Find a file or symbol (Ctrl K)" onClick={openPalette}>
                            <Search size={16} />
                        </IconButton>
                        <ThemeButton />
                    </span>
                </header>
                <div className="flex min-h-0 flex-1 flex-col-reverse md:flex-row">
                    <nav
                        aria-label="Repository tools"
                        className="flex shrink-0 justify-between gap-1 overflow-x-auto border-t bg-surface p-1.5 md:w-[49px] md:flex-col md:overflow-visible md:justify-start md:border-r md:border-t-0"
                    >
                        {STUDIO_TOOLS.map(({ slug, label, icon: Icon }) => (
                            <Link
                                key={slug}
                                href={slug ? `${base}/${slug}` : base}
                                aria-label={label}
                                aria-current={slug === current ? "page" : undefined}
                                title={label}
                                className={cx(
                                    "flex h-9 w-9 shrink-0 items-center justify-center rounded-md",
                                    slug === current
                                        ? "bg-ink text-canvas"
                                        : "text-muted hover:bg-sunken hover:text-ink",
                                    slug === "settings" && "md:mt-auto",
                                )}
                            >
                                <Icon size={18} />
                            </Link>
                        ))}
                    </nav>
                    <div className="flex min-h-0 min-w-0 flex-1 flex-col">
                        {repo.indexed_at && repo.index_status === "failed" && (
                            <div className="border-b p-2">
                                <Notice tone="bad">
                                    The last sync failed, so this shows the previous version.{" "}
                                    {repo.index_error}
                                </Notice>
                            </div>
                        )}
                        {usable ? (
                            children
                        ) : repo.index_status === "failed" ? (
                            <EmptyState
                                title="This repository could not be indexed"
                                action={
                                    can("member") && (
                                        <Button
                                            variant="primary"
                                            busy={sync.isPending}
                                            onClick={() => sync.mutate()}
                                        >
                                            Try again
                                        </Button>
                                    )
                                }
                            >
                                {repo.index_error}
                            </EmptyState>
                        ) : (
                            <div className="mx-auto w-full max-w-sm px-6 pt-[18vh]">
                                <WorkingBar label="Reading the repository: cloning, parsing the code and building the search index. This page updates by itself." />
                            </div>
                        )}
                    </div>
                </div>
            </div>
        </RepositoryContext.Provider>
    );
}
