import Link from "next/link";
import { timeAgo } from "@/lib/format";
import type { Task, TaskStatus } from "@/lib/types";
import { Badge } from "@/components/ui/states";

export const TASK_STATUS: Record<
    TaskStatus,
    { label: string; tone: "neutral" | "ok" | "warn" | "bad" | "accent" }
> = {
    planning: { label: "Planning", tone: "neutral" },
    plan_review: { label: "Plan needs approval", tone: "warn" },
    executing: { label: "Making changes", tone: "neutral" },
    ready: { label: "Changes need review", tone: "warn" },
    publishing: { label: "Opening pull request", tone: "neutral" },
    completed: { label: "Pull request opened", tone: "ok" },
    failed: { label: "Failed", tone: "bad" },
    cancelled: { label: "Cancelled", tone: "neutral" },
};

/** Tasks that wait for a person. */
export const NEEDS_YOU: TaskStatus[] = ["plan_review", "ready"];

export function TaskRow({ task, showRepository = true }: { task: Task; showRepository?: boolean }) {
    const status = TASK_STATUS[task.status];
    return (
        <Link
            href={`/tasks/${task.id}`}
            className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3 hover:bg-sunken"
        >
            <span className="min-w-0 flex-1 basis-60">
                <span className="block truncate font-medium">{task.title}</span>
                <span className="block truncate text-[13px] text-muted">
                    {showRepository && `${task.repository}, `}updated {timeAgo(task.updated_at)}
                </span>
            </span>
            <Badge tone={status.tone}>{status.label}</Badge>
        </Link>
    );
}
