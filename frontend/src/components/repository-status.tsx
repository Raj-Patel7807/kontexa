import type { IndexState, Repository } from "@/lib/types";
import { count, cx, timeAgo } from "@/lib/format";
import { describeIndex, isIndexActive } from "@/lib/indexing";

const DOT: Record<IndexState, string> = {
    ready: "bg-ok",
    failed: "bg-bad",
    indexing: "bg-accent animate-pulse",
    queued: "bg-warn",
    cancelling: "bg-warn animate-pulse",
    cancelled: "bg-faint",
};

const LABEL: Record<IndexState, string> = {
    ready: "Indexed",
    failed: "Indexing failed",
    indexing: "Indexing",
    queued: "Waiting to index",
    cancelling: "Stopping",
    cancelled: "Indexing stopped",
};

/** Index state as a dot. `labelled` adds the state in words for screen readers. */
export function StatusDot({ status, labelled = false }: { status: IndexState; labelled?: boolean }) {
    return (
        <>
            <span className={cx("h-2 w-2 shrink-0 rounded-full", DOT[status])} aria-hidden="true" />
            {labelled && <span className="sr-only">{LABEL[status]}</span>}
        </>
    );
}

/** Index state in words, with the share done while a run reports one. */
export function IndexStatus({ repository: repo }: { repository: Repository }) {
    let text: string;
    if (repo.index_status === "ready") {
        text = `${count(repo.file_count, "file")}, ${count(repo.symbol_count, "symbol")}, indexed ${repo.indexed_at ? timeAgo(repo.indexed_at) : ""}`;
    } else {
        const view = describeIndex(repo.index_status, repo.index_progress);
        const share =
            isIndexActive(repo.index_status) && view.fraction !== null
                ? ` ${Math.round(view.fraction * 100)}%`
                : "";
        text = `${view.title}${share}`;
    }
    return (
        <span className="inline-flex items-center gap-2">
            <StatusDot status={repo.index_status} />
            {text}
        </span>
    );
}
