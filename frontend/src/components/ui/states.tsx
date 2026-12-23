import * as React from "react";
import { TriangleAlert } from "lucide-react";
import { describeError } from "@/lib/errors";
import { cx } from "@/lib/format";
import { Button } from "./button";

/** Placeholder lines while content loads. */
export function Skeleton({ rows = 4, className }: { rows?: number; className?: string }) {
    return (
        <div className={cx("space-y-3", className)} role="status" aria-label="Loading">
            {Array.from({ length: rows }, (_, i) => (
                <div
                    key={i}
                    className="h-4 animate-shimmer rounded-sm bg-sunken"
                    style={{ width: `${[92, 70, 84, 58][i % 4]}%` }}
                />
            ))}
        </div>
    );
}

/** Placeholder for a bordered list: a title line and a detail line per row. */
export function ListSkeleton({ rows = 4, className }: { rows?: number; className?: string }) {
    return (
        <div
            role="status"
            aria-label="Loading"
            className={cx("divide-y overflow-hidden rounded-lg border bg-surface", className)}
        >
            {Array.from({ length: rows }, (_, i) => (
                <div key={i} className="space-y-2.5 px-4 py-4">
                    <div
                        className="h-3.5 animate-shimmer rounded-sm bg-sunken"
                        style={{ width: `${[38, 52, 30, 45][i % 4]}%` }}
                    />
                    <div
                        className="h-3 animate-shimmer rounded-sm bg-sunken"
                        style={{ width: `${[64, 48, 70, 56][i % 4]}%` }}
                    />
                </div>
            ))}
        </div>
    );
}

/** A moving bar for work whose length is unknown. */
export function WorkingBar({ label }: { label: string }) {
    return (
        <div role="status">
            <div className="h-0.5 overflow-hidden bg-line">
                <div className="h-full w-1/3 animate-sweep bg-ink" />
            </div>
            <p className="mt-2 text-sm text-muted">{label}</p>
        </div>
    );
}

export function EmptyState({
    title,
    children,
    action,
}: {
    title: string;
    children?: React.ReactNode;
    action?: React.ReactNode;
}) {
    return (
        <div className="mx-auto flex max-w-sm flex-col items-center px-4 py-14 text-center">
            <h2 className="font-semibold">{title}</h2>
            {children && <div className="mt-1.5 text-sm text-muted">{children}</div>}
            {action && <div className="mt-5">{action}</div>}
        </div>
    );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
    const { title, message, hint, requestId } = describeError(error, "This could not be loaded");
    return (
        <div role="alert" className="mx-auto max-w-md px-4 py-12 text-center">
            <TriangleAlert size={20} className="mx-auto text-bad" />
            <h2 className="mt-3 font-semibold">{title}</h2>
            <p className="mt-1.5 text-sm text-muted">{message}</p>
            {hint && <p className="mt-1 text-sm text-muted">{hint}</p>}
            {requestId && (
                <p className="mt-2 text-xs text-faint">Request {requestId}</p>
            )}
            {onRetry && (
                <Button className="mt-5" onClick={onRetry}>
                    Try again
                </Button>
            )}
        </div>
    );
}

type Tone = "neutral" | "ok" | "warn" | "bad" | "accent";
const NOTICE: Record<Tone, string> = {
    neutral: "border-l-line-strong",
    ok: "border-l-ok",
    warn: "border-l-warn",
    bad: "border-l-bad",
    accent: "border-l-accent",
};

/** Inline message about the content below it. */
export function Notice({
    tone = "neutral",
    children,
    action,
}: {
    tone?: Tone;
    children: React.ReactNode;
    action?: React.ReactNode;
}) {
    return (
        <div
            role={tone === "bad" ? "alert" : undefined}
            className={cx(
                "flex flex-wrap items-center gap-x-4 gap-y-2 rounded-md border border-l-4 bg-surface px-3.5 py-2.5 text-sm",
                NOTICE[tone],
            )}
        >
            <div className="min-w-0 flex-1 break-words">{children}</div>
            {action}
        </div>
    );
}

const BADGE: Record<Tone, string> = {
    neutral: "bg-sunken text-muted",
    ok: "bg-ok-soft text-ok",
    warn: "bg-warn-soft text-warn",
    bad: "bg-bad-soft text-bad",
    accent: "bg-accent-soft text-accent",
};

export function Badge({ tone = "neutral", children }: { tone?: Tone; children: React.ReactNode }) {
    return (
        <span
            className={cx(
                "inline-flex shrink-0 items-center rounded-sm px-1.5 py-px text-xs font-medium",
                BADGE[tone],
            )}
        >
            {children}
        </span>
    );
}

/** Underlined tabs. The caller renders the panel. */
export function Tabs<T extends string>({
    value,
    onChange,
    tabs,
    label,
}: {
    value: T;
    onChange: (value: T) => void;
    tabs: { value: T; label: React.ReactNode }[];
    label: string;
}) {
    return (
        <div role="tablist" aria-label={label} className="flex gap-5 overflow-x-auto overflow-y-hidden border-b">
            {tabs.map((tab) => (
                <button
                    key={tab.value}
                    type="button"
                    role="tab"
                    aria-selected={tab.value === value}
                    onClick={() => onChange(tab.value)}
                    className={cx(
                        "-mb-px whitespace-nowrap border-b-2 pb-2 text-sm",
                        tab.value === value
                            ? "border-ink font-medium text-ink"
                            : "border-transparent text-muted hover:text-ink",
                    )}
                >
                    {tab.label}
                </button>
            ))}
        </div>
    );
}
