"use client";

import Link from "next/link";
import { X } from "lucide-react";
import { fileHref } from "@/lib/format";
import { useFile } from "@/lib/queries";
import { CodeView } from "@/components/code-view";
import { IconButton } from "@/components/ui/button";
import { ErrorState, Skeleton } from "@/components/ui/states";

export interface Source {
    path: string;
    start: number;
    end: number;
}

/** The file behind a citation, opened beside the answer at the cited lines. */
export function SourcePeek({
    repositoryId,
    source,
    onClose,
}: {
    repositoryId: string;
    source: Source;
    onClose: () => void;
}) {
    const file = useFile(repositoryId, source.path);
    return (
        <aside
            aria-label={`Source: ${source.path}`}
            className="fixed inset-x-0 bottom-0 z-30 flex h-[60dvh] animate-appear flex-col border-t border-line-strong bg-surface lg:static lg:h-auto lg:w-[46%] lg:shrink-0 lg:border-l lg:border-t-0"
        >
            <header className="flex h-10 shrink-0 items-center gap-3 border-b px-3">
                <Link
                    href={fileHref(repositoryId, source.path, source.start, source.end)}
                    className="min-w-0 flex-1 truncate font-mono text-[13px] hover:underline"
                    title="Open in the explorer"
                >
                    {source.path}
                </Link>
                <IconButton label="Close source" onClick={onClose}>
                    <X size={16} />
                </IconButton>
            </header>
            {file.error ? (
                <ErrorState error={file.error} />
            ) : !file.data ? (
                <Skeleton rows={10} className="p-5" />
            ) : (
                <CodeView
                    className="min-h-0 flex-1"
                    code={file.data.content}
                    language={file.data.language}
                    marked={[source.start, source.end]}
                    scrollToMarked
                />
            )}
        </aside>
    );
}
