"use client";

import * as React from "react";
import { Play, RefreshCw, RotateCcw, Square } from "lucide-react";
import { count, cx } from "@/lib/format";
import { describeIndex, elapsed, isIndexActive, STAGES } from "@/lib/indexing";
import { useSend, useWorkerHealth } from "@/lib/queries";
import { useSession } from "@/lib/session";
import type { IndexProgress, Repository } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/states";

/** The current time, ticking every second while `live`. */
function useNow(live: boolean) {
    const [now, setNow] = React.useState(() => Date.now());
    React.useEffect(() => {
        if (!live) return;
        const timer = window.setInterval(() => setNow(Date.now()), 1000);
        return () => window.clearInterval(timer);
    }, [live]);
    return now;
}

/** Start, stop, resume and retry. Each answer refetches the repository. */
export function useIndexActions(repo: Repository) {
    const invalidate = [["repository", repo.id, "info"], ["repositories"]];
    const sync = useSend<boolean>(
        (force) => [
            `/repositories/${repo.id}/sync`,
            { method: "POST", query: force ? { force: true } : undefined },
        ],
        { invalidate },
    );
    const stop = useSend<void>(() => [`/repositories/${repo.id}/cancel`, { method: "POST" }], {
        invalidate,
    });
    return { sync, stop };
}

/** Fill for a known share of work, or a sweeping segment while the size is unknown. */
export function IndexBar({ fraction, className }: { fraction: number | null; className?: string }) {
    const known = fraction !== null;
    return (
        <div
            role="progressbar"
            aria-label="Indexing progress"
            aria-valuemin={known ? 0 : undefined}
            aria-valuemax={known ? 100 : undefined}
            aria-valuenow={known ? Math.round(fraction * 100) : undefined}
            className={cx("h-1 overflow-hidden rounded-full bg-line", className)}
        >
            <div
                className={cx(
                    "h-full rounded-full bg-accent",
                    known ? "transition-[width] duration-500 ease-out" : "w-1/3 animate-sweep",
                )}
                style={known ? { width: `${fraction * 100}%` } : undefined}
            />
        </div>
    );
}

/** The one action that fits the current state: Stop, Resume, Retry or Sync. */
export function IndexActions({
    repository: repo,
    size = "md",
    quiet = false,
}: {
    repository: Repository;
    size?: "sm" | "md";
    /** Ghost buttons, for toolbars. */
    quiet?: boolean;
}) {
    const { can } = useSession();
    const { sync, stop } = useIndexActions(repo);
    if (!can("member")) return null;
    const state = repo.index_status;
    if (isIndexActive(state)) {
        return (
            <Button
                size={size}
                variant={quiet ? "ghost" : "secondary"}
                busy={stop.isPending}
                disabled={state === "cancelling"}
                onClick={() => stop.mutate()}
            >
                <Square size={12} className="fill-current" />
                {state === "cancelling" ? "Stopping" : "Stop"}
            </Button>
        );
    }
    const [label, Icon] =
        state === "cancelled"
            ? (["Resume", Play] as const)
            : state === "failed"
              ? (["Retry", RotateCcw] as const)
              : (["Sync", RefreshCw] as const);
    return (
        <Button
            size={size}
            variant={quiet ? "ghost" : state === "ready" ? "secondary" : "primary"}
            busy={sync.isPending}
            onClick={() => sync.mutate(false)}
        >
            {!sync.isPending && <Icon size={14} />}
            {label}
        </Button>
    );
}

function timing(repo: Repository, now: number): string | null {
    const p = repo.index_progress;
    if (repo.index_status === "queued") {
        return p.queued_at ? `Waiting for ${elapsed(p.queued_at, now)}` : null;
    }
    if (!p.started_at) return null;
    if (isIndexActive(repo.index_status)) return `Running for ${elapsed(p.started_at, now)}`;
    if (!p.finished_at) return null;
    const verb = repo.index_status === "ready" ? "Took" : "Ran for";
    return `${verb} ${elapsed(p.started_at, p.finished_at)}`;
}

function Counts({ progress: p }: { progress: IndexProgress }) {
    const rows: [string, string][] = [];
    if (p.files_total != null) rows.push(["Files", p.files_total.toLocaleString("en")]);
    if (p.files_changed != null) {
        rows.push([
            "New or changed",
            p.files_removed
                ? `${p.files_changed.toLocaleString("en")}, ${count(p.files_removed, "removed", "removed")}`
                : p.files_changed.toLocaleString("en"),
        ]);
    }
    if (p.chunks_total != null) {
        rows.push([
            "Embedded",
            `${(p.chunks_embedded ?? 0).toLocaleString("en")} of ${p.chunks_total.toLocaleString("en")}`,
        ]);
    }
    if (p.embeddings_reused) rows.push(["Reused", count(p.embeddings_reused, "embedding")]);
    if (rows.length === 0) return null;
    return (
        <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-2 text-[13px] sm:grid-cols-4">
            {rows.map(([label, value]) => (
                <div key={label}>
                    <dt className="text-faint">{label}</dt>
                    <dd className="tabular-nums">{value}</dd>
                </div>
            ))}
        </dl>
    );
}

/** Everything known about the current or last index run, with its controls. */
export function IndexPanel({ repository: repo }: { repository: Repository }) {
    const p = repo.index_progress;
    const state = repo.index_status;
    const active = isIndexActive(state);
    const now = useNow(active);
    const view = describeIndex(state, p, now);
    const health = useWorkerHealth(state === "queued");
    const current = state === "ready" ? STAGES.length : STAGES.findIndex((s) => s.id === p.stage);
    const time = timing(repo, now);
    const notices: React.ReactNode[] = [];
    if (state === "queued" && health.data?.workers === 0) {
        notices.push(
            <Notice key="worker" tone="warn">
                No background worker is running, so indexing cannot start. It begins as soon as a
                worker is available.
            </Notice>,
        );
    }
    if (state === "queued" && p.last_error) {
        notices.push(
            <Notice key="retry" tone="warn">
                Last attempt: {p.last_error}
            </Notice>,
        );
    }
    if (state === "failed" && repo.index_error) {
        notices.push(
            <Notice key="error" tone="bad">
                {repo.index_error}
            </Notice>,
        );
    }
    if (p.files_skipped) {
        notices.push(
            <Notice key="skipped" tone="warn">
                {count(p.files_skipped, "file")} beyond the indexing limit were left out.
            </Notice>,
        );
    }
    return (
        <section aria-label="Index" className="rounded-lg border bg-surface p-5">
            <div className="flex flex-wrap items-start gap-x-4 gap-y-3">
                <div className="min-w-0 flex-1">
                    <h2 className="font-semibold" aria-live="polite">
                        {view.title}
                    </h2>
                    {view.detail && <p className="mt-0.5 text-sm text-muted">{view.detail}</p>}
                </div>
                <IndexActions repository={repo} />
            </div>
            {active && <IndexBar fraction={view.fraction} className="mt-4" />}
            {(active || state === "cancelled") && (
                <ol className="mt-4 grid grid-cols-6 gap-1 text-xs" aria-label="Stages">
                    {STAGES.map((stage, i) => (
                        <li
                            key={stage.id}
                            aria-current={i === current ? "step" : undefined}
                            className={cx(
                                "truncate border-t-2 pt-1.5",
                                i < current && "border-accent/60 text-muted",
                                i === current && "border-accent font-medium text-ink",
                                (i > current || current < 0) && "border-line text-faint",
                            )}
                        >
                            {stage.label}
                        </li>
                    ))}
                </ol>
            )}
            <Counts progress={p} />
            {time && <p className="mt-3 text-[13px] text-faint tabular-nums">{time}</p>}
            {notices.length > 0 && <div className="mt-4 space-y-2">{notices}</div>}
        </section>
    );
}

/** A one-line note above the studio while an existing index is being updated or was stopped. */
export function IndexStrip({ repository: repo }: { repository: Repository }) {
    const view = describeIndex(repo.index_status, repo.index_progress);
    const active = isIndexActive(repo.index_status);
    const percent = view.fraction === null ? null : Math.round(view.fraction * 100);
    return (
        <div className="border-b bg-surface" role="status">
            <p className="flex flex-wrap gap-x-2 px-4 py-1.5 text-[13px] text-muted">
                <span className="font-medium text-ink">
                    {view.title}
                    {active && percent !== null && ` ${percent}%`}
                </span>
                <span>
                    {active
                        ? "You can keep working with the previous index meanwhile."
                        : "This shows the previous index."}
                </span>
            </p>
            {active && <IndexBar fraction={view.fraction} className="h-0.5 rounded-none" />}
        </div>
    );
}
