"use client";

import { useTitle } from "@/lib/use-title";

export function PageHeader({
    title,
    description,
    actions,
}: {
    title: string;
    description?: React.ReactNode;
    actions?: React.ReactNode;
}) {
    useTitle(title);
    return (
        <header className="mb-7 flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
            <div className="min-w-0">
                <h1 className="text-[1.65rem] font-semibold leading-tight tracking-tight">{title}</h1>
                {description && <p className="mt-1 text-muted">{description}</p>}
            </div>
            {actions && <div className="flex gap-2">{actions}</div>}
        </header>
    );
}
