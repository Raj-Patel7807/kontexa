"use client";

import { useSession } from "@/lib/session";
import { PageHeader } from "@/components/page-header";
import { useStudioRepository } from "@/components/studio/shell";
import { TaskList } from "@/components/tasks/task-list";
import { ButtonLink } from "@/components/ui/button";

export default function RepositoryTasksPage() {
    const repo = useStudioRepository();
    const { can } = useSession();
    return (
        <div className="min-h-0 flex-1 overflow-y-auto">
            <div className="mx-auto max-w-4xl px-4 py-8 sm:px-8">
                <PageHeader
                    title="Tasks"
                    actions={
                        can("member") && (
                            <ButtonLink href={`/tasks/new?repository=${repo.id}`} variant="primary">
                                New task
                            </ButtonLink>
                        )
                    }
                />
                <TaskList repositoryId={repo.id} />
            </div>
        </div>
    );
}
