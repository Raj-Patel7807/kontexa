"use client";

import * as React from "react";
import Link from "next/link";
import { Lock, Play, Plus, RefreshCw, Square } from "lucide-react";
import { describeIndex, isIndexActive } from "@/lib/indexing";
import { useRepositories } from "@/lib/queries";
import { useSession } from "@/lib/session";
import type { Repository } from "@/lib/types";
import { AddRepository } from "@/components/add-repository";
import { IndexBar, useIndexActions } from "@/components/indexing";
import { PageHeader } from "@/components/page-header";
import { IndexStatus } from "@/components/repository-status";
import { Button, IconButton } from "@/components/ui/button";
import { EmptyState, ErrorState, ListSkeleton } from "@/components/ui/states";

function Row({ repo }: { repo: Repository }) {
    const { can } = useSession();
    const { sync, stop } = useIndexActions(repo);
    const active = isIndexActive(repo.index_status);
    return (
        <li className="flex items-center gap-3 pr-3 hover:bg-sunken">
            <Link href={`/repositories/${repo.id}`} className="min-w-0 flex-1 px-4 py-4">
                <span className="flex items-center gap-2">
                    <span className="truncate text-[15px] font-medium">{repo.full_name}</span>
                    {repo.private && <Lock size={13} className="text-faint" aria-label="Private" />}
                </span>
                {repo.description && (
                    <span className="mt-0.5 block truncate text-muted">{repo.description}</span>
                )}
                <span className="mt-1.5 flex flex-wrap gap-x-5 text-[13px] text-muted">
                    <IndexStatus repository={repo} />
                    <span>Branch {repo.branch}</span>
                    {repo.language && <span>{repo.language}</span>}
                </span>
                {active && (
                    <IndexBar
                        fraction={describeIndex(repo.index_status, repo.index_progress).fraction}
                        className="mt-2 max-w-xs"
                    />
                )}
                {repo.index_status === "failed" && repo.index_error && (
                    <span className="mt-1.5 block text-[13px] text-bad">{repo.index_error}</span>
                )}
            </Link>
            {can("member") &&
                (active ? (
                    <IconButton
                        label={`Stop indexing ${repo.full_name}`}
                        disabled={repo.index_status === "cancelling" || stop.isPending}
                        onClick={() => stop.mutate()}
                    >
                        <Square size={13} className="fill-current" />
                    </IconButton>
                ) : (
                    <IconButton
                        label={`${repo.index_status === "cancelled" ? "Resume indexing" : "Sync"} ${repo.full_name}`}
                        disabled={sync.isPending}
                        onClick={() => sync.mutate(false)}
                    >
                        {repo.index_status === "cancelled" ? (
                            <Play size={15} />
                        ) : (
                            <RefreshCw
                                size={16}
                                className={sync.isPending ? "animate-spin" : undefined}
                            />
                        )}
                    </IconButton>
                ))}
        </li>
    );
}

export default function RepositoriesPage() {
    const { can } = useSession();
    const repositories = useRepositories();
    const [adding, setAdding] = React.useState(false);
    const add = can("member") && (
        <Button variant="primary" onClick={() => setAdding(true)}>
            <Plus size={16} /> Add repository
        </Button>
    );
    return (
        <>
            <PageHeader
                title="Repositories"
                description="Pushes are picked up automatically when the GitHub webhook is set up."
                actions={add}
            />
            {repositories.error && !repositories.data ? (
                <ErrorState error={repositories.error} onRetry={() => void repositories.refetch()} />
            ) : !repositories.data ? (
                <ListSkeleton rows={4} />
            ) : repositories.data.length === 0 ? (
                <div className="rounded-lg border bg-surface">
                    <EmptyState title="No repositories yet" action={add}>
                        Add a GitHub repository to browse, search and ask about its code.
                    </EmptyState>
                </div>
            ) : (
                <ul className="divide-y overflow-hidden rounded-lg border bg-surface">
                    {repositories.data.map((repo) => (
                        <Row key={repo.id} repo={repo} />
                    ))}
                </ul>
            )}
            <AddRepository open={adding} onClose={() => setAdding(false)} />
        </>
    );
}
