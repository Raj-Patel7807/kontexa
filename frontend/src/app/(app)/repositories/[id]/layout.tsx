"use client";

import { useParams } from "next/navigation";
import { useRepository } from "@/lib/queries";
import { StudioShell } from "@/components/studio/shell";
import { ButtonLink } from "@/components/ui/button";
import { ErrorState, Skeleton } from "@/components/ui/states";

export default function StudioLayout({ children }: { children: React.ReactNode }) {
    const { id } = useParams<{ id: string }>();
    const repository = useRepository(id);
    if (repository.error && !repository.data) {
        return (
            <main className="pt-[12vh] text-center">
                <ErrorState error={repository.error} onRetry={() => void repository.refetch()} />
                <ButtonLink href="/repositories">All repositories</ButtonLink>
            </main>
        );
    }
    if (!repository.data) return <Skeleton rows={6} className="p-8" />;
    return <StudioShell repository={repository.data}>{children}</StudioShell>;
}
