"use client";

import { useParams } from "next/navigation";
import { useTask } from "@/lib/queries";
import { TaskView } from "@/components/tasks/task-view";
import { ErrorState, Skeleton } from "@/components/ui/states";

export default function TaskPage() {
    const { id } = useParams<{ id: string }>();
    const task = useTask(id);
    if (task.error && !task.data) {
        return <ErrorState error={task.error} onRetry={() => void task.refetch()} />;
    }
    if (!task.data) return <Skeleton rows={8} />;
    return <TaskView key={id} task={task.data} />;
}
