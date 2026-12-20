"use client";

import * as React from "react";
import Link from "next/link";
import { Lock, Plus, RefreshCw } from "lucide-react";
import { useRepositories, useSend } from "@/lib/queries";
import { useSession } from "@/lib/session";
import type { Repository } from "@/lib/types";
import { AddRepository } from "@/components/add-repository";
import { PageHeader } from "@/components/page-header";
import { IndexStatus } from "@/components/repository-status";
import { Button, IconButton } from "@/components/ui/button";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/states";

function Row({ repo }: { repo: Repository }) {
    const { can } = useSession();
    const sync = useSend<void>(() => [`/repositories/${repo.id}/sync`, { method: "POST" }], {
        invalidate: [["repositories"]],
        success: "Sync started",
    });
    const busy = repo.index_status === "pending" || repo.index_status === "indexing";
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
                {repo.index_error && (
                    <span className="mt-1.5 block text-[13px] text-bad">{repo.index_error}</span>
                )}
            </Link>
            {can("member") && (
                <IconButton
                    label={`Sync ${repo.full_name}`}
                    disabled={busy || sync.isPending}
                    onClick={() => sync.mutate()}
                >
                    <RefreshCw size={16} className={busy ? "animate-spin" : undefined} />
                </IconButton>
            )}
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
                <Skeleton rows={6} />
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
