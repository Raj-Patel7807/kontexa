"use client";

import * as React from "react";
import { useTasks } from "@/lib/queries";
import { useSession } from "@/lib/session";
import type { Task } from "@/lib/types";
import { ButtonLink } from "@/components/ui/button";
import { EmptyState, ErrorState, ListSkeleton, Tabs } from "@/components/ui/states";
import { NEEDS_YOU, TaskRow } from "./status";

type Filter = "all" | "waiting" | "active" | "finished";

const FILTERS: Record<Filter, (task: Task) => boolean> = {
    all: () => true,
    waiting: (t) => NEEDS_YOU.includes(t.status),
    active: (t) => ["planning", "executing", "publishing"].includes(t.status),
    finished: (t) => ["completed", "failed", "cancelled"].includes(t.status),
};
const LABELS: Record<Filter, string> = {
    all: "All",
    waiting: "Waiting for you",
    active: "In progress",
    finished: "Finished",
};

export function TaskList({ repositoryId }: { repositoryId?: string }) {
    const { can } = useSession();
    const tasks = useTasks(repositoryId);
    const [filter, setFilter] = React.useState<Filter>("all");
    if (tasks.error && !tasks.data) {
        return <ErrorState error={tasks.error} onRetry={() => void tasks.refetch()} />;
    }
    if (!tasks.data) return <ListSkeleton rows={5} />;
    if (tasks.data.length === 0) {
        return (
            <div className="rounded-lg border bg-surface">
                <EmptyState
                    title="No tasks yet"
                    action={
                        can("member") && (
                            <ButtonLink
                                variant="primary"
                                href={`/tasks/new${repositoryId ? `?repository=${repositoryId}` : ""}`}
                            >
                                New task
                            </ButtonLink>
                        )
                    }
                >
                    Describe a change. You approve the plan before any code is written, and the
                    result before a pull request is opened.
                </EmptyState>
            </div>
        );
    }
    const shown = tasks.data.filter(FILTERS[filter]);
    return (
        <>
            <Tabs
                label="Filter tasks"
                value={filter}
                onChange={setFilter}
                tabs={(Object.keys(FILTERS) as Filter[]).map((value) => ({
                    value,
                    label: `${LABELS[value]} ${tasks.data.filter(FILTERS[value]).length}`,
                }))}
            />
            <div className="mt-4 divide-y overflow-hidden rounded-lg border bg-surface">
                {shown.map((task) => (
                    <TaskRow key={task.id} task={task} showRepository={!repositoryId} />
                ))}
                {shown.length === 0 && <p className="px-4 py-6 text-muted">No tasks here.</p>}
            </div>
        </>
    );
}
