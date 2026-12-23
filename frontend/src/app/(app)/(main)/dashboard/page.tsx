"use client";

import Link from "next/link";
import { count, timeAgo } from "@/lib/format";
import { useGitHub, useOverview, useRepositories, useTasks } from "@/lib/queries";
import { useSession } from "@/lib/session";
import type { Severity, WorkspaceEvent } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { IndexStatus } from "@/components/repository-status";
import { NEEDS_YOU, TaskRow } from "@/components/tasks/status";
import { ButtonLink } from "@/components/ui/button";
import { ErrorState, ListSkeleton, Skeleton } from "@/components/ui/states";

const SEVERITIES: { key: Severity; bar: string }[] = [
    { key: "critical", bar: "bg-bad" },
    { key: "high", bar: "bg-bad/60" },
    { key: "medium", bar: "bg-warn/70" },
    { key: "low", bar: "bg-line-strong" },
];

function eventHref(event: WorkspaceEvent): string | null {
    if (event.task_id) return `/tasks/${event.task_id}`;
    if (event.repository_id && event.type !== "repository.deleted") {
        return `/repositories/${event.repository_id}`;
    }
    return null;
}

function Findings({ counts }: { counts: Partial<Record<Severity, number>> }) {
    const max = Math.max(1, ...Object.values(counts));
    const total = Object.values(counts).reduce((sum, n) => sum + n, 0);
    if (total === 0) {
        return (
            <p className="text-muted">
                None. Run the bug hunter on a file, or review a pull request, to look for problems.
            </p>
        );
    }
    return (
        <ul className="space-y-2">
            {SEVERITIES.map(({ key, bar }) => (
                <li key={key} className="grid grid-cols-[4.5rem_1fr_2rem] items-center gap-3">
                    <span className="capitalize">{key}</span>
                    <span className="h-2 bg-sunken">
                        <span
                            className={`block h-full ${bar}`}
                            style={{ width: `${(100 * (counts[key] ?? 0)) / max}%` }}
                        />
                    </span>
                    <span className="text-right tabular-nums">{counts[key] ?? 0}</span>
                </li>
            ))}
        </ul>
    );
}

/** First steps, shown until a repository is connected. */
function Start({ connected }: { connected: boolean }) {
    const steps = [
        {
            title: "Connect GitHub",
            text: "Needed for private repositories, reviews on pull requests and publishing.",
            done: connected,
            href: "/settings?tab=github",
            action: "Connect GitHub",
        },
        {
            title: "Add a repository",
            text: "Kontexa clones it, parses the code and builds a search index.",
            done: false,
            href: "/repositories",
            action: "Add a repository",
        },
    ];
    return (
        <ol className="divide-y rounded-lg border bg-surface">
            {steps.map((step, i) => (
                <li key={step.title} className="flex flex-wrap items-center gap-4 p-5">
                    <span className="flex h-8 w-8 items-center justify-center rounded-full border border-line-strong tabular-nums">
                        {i + 1}
                    </span>
                    <span className="min-w-0 flex-1 basis-56">
                        <span className="block font-medium">{step.title}</span>
                        <span className="text-muted">{step.text}</span>
                    </span>
                    {step.done ? (
                        <span className="text-ok">Done</span>
                    ) : (
                        <ButtonLink href={step.href} variant={i === 1 ? "primary" : "secondary"}>
                            {step.action}
                        </ButtonLink>
                    )}
                </li>
            ))}
        </ol>
    );
}

export default function DashboardPage() {
    const { workspace } = useSession();
    const overview = useOverview();
    const repositories = useRepositories();
    const tasks = useTasks();
    const github = useGitHub();

    const failed = [overview, repositories, tasks].find((q) => q.error && !q.data);
    if (failed) return <ErrorState error={failed.error} onRetry={() => void failed.refetch()} />;
    if (!overview.data || !repositories.data || !tasks.data) {
        return (
            <div className="space-y-10">
                <Skeleton rows={2} className="max-w-lg" />
                <ListSkeleton rows={4} />
            </div>
        );
    }

    const waiting = tasks.data.filter((t) => NEEDS_YOU.includes(t.status));
    const running = tasks.data.filter((t) =>
        ["planning", "executing", "publishing"].includes(t.status),
    );
    const recent = tasks.data.filter((t) => !waiting.includes(t)).slice(0, 5);
    const { data } = overview;
    return (
        <>
            <PageHeader
                title={workspace.name}
                description={
                    data.repositories > 0 &&
                    `${count(data.repositories, "repository", "repositories")} with ${count(data.symbols, "symbol")} indexed, ${count(data.analyses_30d, "analysis", "analyses")} in the last 30 days.`
                }
                actions={
                    data.repositories > 0 && (
                        <ButtonLink href="/tasks/new" variant="primary">
                            New task
                        </ButtonLink>
                    )
                }
            />
            {data.repositories === 0 ? (
                <Start connected={github.data?.connected ?? false} />
            ) : (
                <div className="grid gap-x-10 gap-y-10 lg:grid-cols-[1fr_19rem]">
                    <div className="min-w-0 space-y-10">
                        <section>
                            <h2 className="mb-3 font-semibold">Waiting for you</h2>
                            <div className="divide-y overflow-hidden rounded-lg border bg-surface">
                                {waiting.map((task) => (
                                    <TaskRow key={task.id} task={task} />
                                ))}
                                {waiting.length === 0 && (
                                    <p className="px-4 py-5 text-muted">
                                        Nothing to approve.
                                        {running.length > 0 &&
                                            ` ${count(running.length, "task is", "tasks are")} in progress.`}
                                    </p>
                                )}
                            </div>
                        </section>
                        {recent.length > 0 && (
                            <section>
                                <h2 className="mb-3 font-semibold">Recent tasks</h2>
                                <div className="divide-y overflow-hidden rounded-lg border bg-surface">
                                    {recent.map((task) => (
                                        <TaskRow key={task.id} task={task} />
                                    ))}
                                </div>
                            </section>
                        )}
                        <section>
                            <h2 className="mb-3 font-semibold">Repositories</h2>
                            <ul className="divide-y overflow-hidden rounded-lg border bg-surface">
                                {repositories.data.map((repo) => (
                                    <li key={repo.id}>
                                        <Link
                                            href={`/repositories/${repo.id}`}
                                            className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 px-4 py-3 hover:bg-sunken"
                                        >
                                            <span className="font-medium">{repo.full_name}</span>
                                            <span className="text-[13px] text-muted">
                                                <IndexStatus repository={repo} />
                                            </span>
                                        </Link>
                                    </li>
                                ))}
                            </ul>
                        </section>
                    </div>
                    <aside className="min-w-0 space-y-10">
                        <section>
                            <h2 className="mb-3 font-semibold">Open findings</h2>
                            <Findings counts={data.open_findings} />
                        </section>
                        <section>
                            <h2 className="mb-3 font-semibold">Activity</h2>
                            <ul className="space-y-3 text-[13px]">
                                {data.recent.slice(0, 8).map((event) => {
                                    const href = eventHref(event);
                                    return (
                                        <li key={event.id}>
                                            {href ? (
                                                <Link href={href} className="hover:underline">
                                                    {event.message}
                                                </Link>
                                            ) : (
                                                event.message
                                            )}
                                            <span className="block text-faint">
                                                {timeAgo(event.created_at)}
                                            </span>
                                        </li>
                                    );
                                })}
                            </ul>
                        </section>
                    </aside>
                </div>
            )}
        </>
    );
}
