/**
 * Index run state as the interface shows it. Everything here reads the counts the worker
 * persisted; a fraction is only given when both sides of it are known.
 */
import type { IndexProgress, IndexStage, IndexState, Repository, WorkspaceEvent } from "./types";

/** A run is waiting, running or winding down: the repository is polled and can be stopped. */
export const isIndexActive = (state: IndexState) =>
    state === "queued" || state === "indexing" || state === "cancelling";

export const STAGES: { id: IndexStage; label: string }[] = [
    { id: "fetching", label: "Fetch" },
    { id: "scanning", label: "Scan" },
    { id: "parsing", label: "Parse" },
    { id: "storing", label: "Store" },
    { id: "building_graph", label: "Link" },
    { id: "embedding", label: "Embed" },
];

export interface ProgressView {
    title: string;
    detail: string | null;
    /** Share of the current stage that is done, or null when its size is unknown. */
    fraction: number | null;
}

const num = (value: number) => value.toLocaleString("en");

function ratio(done: number | null | undefined, total: number | null | undefined) {
    if (total === null || total === undefined || total <= 0) return null;
    return Math.min(1, Math.max(0, (done ?? 0) / total));
}

function inFuture(value: string | null | undefined, now: number) {
    return value ? new Date(value).getTime() > now : false;
}

/** Headline, detail line and bar fill for a repository's index state. */
export function describeIndex(
    state: IndexState,
    progress: IndexProgress,
    now = Date.now(),
): ProgressView {
    const p = progress;
    switch (state) {
        case "queued":
            if (inFuture(p.retry_at, now)) {
                return {
                    title: "Retrying soon",
                    detail: `The last attempt failed and runs again in ${elapsed(now, p.retry_at!)}.`,
                    fraction: null,
                };
            }
            return {
                title: p.force ? "Waiting to re-index" : "Waiting to start",
                detail: "Queued for the next free worker.",
                fraction: null,
            };
        case "cancelling":
            return {
                title: "Stopping",
                detail: "Finishing the current step. The previous index stays in place.",
                fraction: null,
            };
        case "cancelled":
            return {
                title: "Stopped",
                detail: "Resume to continue. Finished work is kept.",
                fraction: null,
            };
        case "failed":
            return { title: "Indexing failed", detail: null, fraction: null };
        case "ready":
            return { title: "Indexed", detail: null, fraction: 1 };
    }
    switch (p.stage) {
        case "fetching":
            return { title: "Fetching the repository", detail: null, fraction: null };
        case "scanning":
            return { title: "Finding files to index", detail: null, fraction: null };
        case "parsing":
            return {
                title: "Parsing code",
                detail:
                    p.files_changed != null
                        ? `${num(p.files_parsed ?? 0)} of ${num(p.files_changed)} new or changed files`
                        : null,
                fraction: ratio(p.files_parsed, p.files_changed),
            };
        case "storing":
            return { title: "Saving files and symbols", detail: null, fraction: null };
        case "building_graph":
            return { title: "Linking symbols", detail: null, fraction: null };
        case "embedding": {
            const detail =
                p.chunks_total != null
                    ? `${num(p.chunks_embedded ?? 0)} of ${num(p.chunks_total)} code sections`
                    : null;
            if (inFuture(p.waiting_until, now)) {
                return {
                    title: "Waiting for the AI provider",
                    detail: `Rate limited, continuing in ${elapsed(now, p.waiting_until!)}.${detail ? ` ${detail}.` : ""}`,
                    fraction: ratio(p.chunks_embedded, p.chunks_total),
                };
            }
            return {
                title: "Embedding code for search",
                detail,
                fraction: ratio(p.chunks_embedded, p.chunks_total),
            };
        }
        default:
            return { title: "Starting", detail: null, fraction: null };
    }
}

/** "8 s", "4 min 12 s", "2 h 5 min" between two instants given as ms or ISO strings. */
export function elapsed(from: number | string, to: number | string): string {
    const ms = new Date(to).getTime() - new Date(from).getTime();
    const s = Math.max(0, Math.round(ms / 1000));
    if (s < 60) return `${s} s`;
    const m = Math.floor(s / 60);
    if (m < 60) return `${m} min ${s % 60} s`;
    return `${Math.floor(m / 60)} h ${m % 60} min`;
}

/** Progress arrives every second during a run, so it patches the cache instead of refetching. */
export const isProgressEvent = (event: WorkspaceEvent) =>
    event.type === "repository.progress" || event.type === "repository.indexing";

/** A cached repository with a progress event applied. */
export function applyIndexEvent(repo: Repository, event: WorkspaceEvent): Repository {
    const progress = event.data.progress;
    if (!progress || typeof progress !== "object") return repo;
    // A stop request already seen wins over progress written before the worker noticed it.
    if (repo.index_status === "cancelling" || repo.index_status === "cancelled") return repo;
    return { ...repo, index_status: "indexing", index_progress: progress as IndexProgress };
}
