"use client";

import { useSession } from "@/lib/session";
import { PageHeader } from "@/components/page-header";
import { TaskList } from "@/components/tasks/task-list";
import { ButtonLink } from "@/components/ui/button";

export default function TasksPage() {
    const { can } = useSession();
    return (
        <>
            <PageHeader
                title="Tasks"
                description="Changes prepared for you, from plan to pull request."
                actions={
                    can("member") && (
                        <ButtonLink href="/tasks/new" variant="primary">
                            New task
                        </ButtonLink>
                    )
                }
            />
            <TaskList />
        </>
    );
}
