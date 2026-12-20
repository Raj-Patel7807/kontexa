import type { Repository } from "@/lib/types";
import { count, cx, timeAgo } from "@/lib/format";

const DOT = {
    ready: "bg-ok",
    failed: "bg-bad",
    indexing: "bg-warn animate-pulse",
    pending: "bg-warn animate-pulse",
};

export function StatusDot({ status }: { status: Repository["index_status"] }) {
    return <span className={cx("h-2 w-2 shrink-0 rounded-full", DOT[status])} aria-hidden="true" />;
}

/** Index state in words. */
export function IndexStatus({ repository: repo }: { repository: Repository }) {
    const text = {
        pending: "Waiting to be indexed",
        indexing: "Indexing now",
        failed: "Indexing failed",
        ready: `${count(repo.file_count, "file")}, ${count(repo.symbol_count, "symbol")}, indexed ${repo.indexed_at ? timeAgo(repo.indexed_at) : ""}`,
    }[repo.index_status];
    return (
        <span className="inline-flex items-center gap-2">
            <StatusDot status={repo.index_status} />
            {text}
        </span>
    );
}
