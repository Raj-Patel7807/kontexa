"use client";

import * as React from "react";
import { cx, fileName, lineRange } from "@/lib/format";
import { useSend } from "@/lib/queries";
import { useSession } from "@/lib/session";
import type { Finding, Investigation, Severity } from "@/lib/types";
import { InlineMarkdown, Markdown, type OpenSource } from "@/components/markdown";
import { Steps } from "@/components/studio/chat";
import { Button, ButtonLink } from "@/components/ui/button";
import { Badge, Notice, WorkingBar } from "@/components/ui/states";

const TONE: Record<Severity, "bad" | "warn" | "neutral"> = {
    critical: "bad",
    high: "bad",
    medium: "warn",
    low: "neutral",
};
const SOURCE = {
    static: "Matched a code rule",
    model: "Found by the model",
    both: "Found by the model and a code rule",
};
const VERDICT = {
    confirmed: { label: "Confirmed", tone: "bad" },
    refuted: { label: "Not a problem", tone: "ok" },
    inconclusive: { label: "Not certain", tone: "warn" },
} as const;

export function SeverityBadge({ severity }: { severity: Severity }) {
    return (
        <Badge tone={TONE[severity]}>
            <span className="capitalize">{severity}</span>
        </Badge>
    );
}

function InvestigationView({ value, onOpen }: { value: Investigation; onOpen: OpenSource }) {
    if (value.status === "running") {
        return <WorkingBar label="Reading related code to check this finding" />;
    }
    if (value.status === "failed") return <Notice tone="bad">{value.error}</Notice>;
    const verdict = VERDICT[value.verdict ?? "inconclusive"];
    return (
        <div className="space-y-2">
            <p className="flex items-center gap-2 font-medium">
                Investigation <Badge tone={verdict.tone}>{verdict.label}</Badge>
            </p>
            {value.summary && <Markdown source={value.summary} onOpen={onOpen} />}
            {value.root_cause && (
                <p>
                    <span className="font-medium">Cause: </span>
                    <InlineMarkdown text={value.root_cause} onOpen={onOpen} />
                </p>
            )}
            {value.evidence && value.evidence.length > 0 && (
                <ul className="list-disc space-y-1 pl-5 marker:text-faint">
                    {value.evidence.map((item, i) => (
                        <li key={i}>
                            <InlineMarkdown text={item} onOpen={onOpen} />
                        </li>
                    ))}
                </ul>
            )}
            {value.fix && (
                <div>
                    <p className="mb-1 font-medium">Recommended fix</p>
                    <Markdown source={value.fix} onOpen={onOpen} />
                </div>
            )}
            <Steps steps={value.steps ?? []} />
        </div>
    );
}

export function FindingCard({
    finding,
    repositoryId,
    selected,
    onOpen,
}: {
    finding: Finding;
    repositoryId: string;
    selected?: boolean;
    onOpen: OpenSource;
}) {
    const { can } = useSession();
    const path = `/repositories/${repositoryId}/findings/${finding.id}`;
    const invalidate = [["analyses", repositoryId], ["overview"]];
    const setStatus = useSend<Finding["status"]>(
        (status) => [path, { method: "PATCH", body: { status } }],
        { invalidate },
    );
    const investigate = useSend<void>(() => [`${path}/investigate`, { method: "POST" }], {
        invalidate,
    });
    const task = new URLSearchParams({ repository: repositoryId, finding: finding.id });
    const open = finding.status === "open";
    return (
        <article
            className={cx(
                "rounded-md border bg-surface",
                selected && "border-accent ring-1 ring-accent",
                !open && "opacity-65",
            )}
        >
            <button
                type="button"
                onClick={() => onOpen(finding.path, finding.start_line, finding.end_line)}
                className="block w-full rounded-t-md px-4 pb-2 pt-3 text-left hover:bg-sunken"
            >
                <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <SeverityBadge severity={finding.severity} />
                    <span className="font-mono text-[12.5px] text-accent">
                        {fileName(finding.path)}:{lineRange(finding.start_line, finding.end_line)}
                    </span>
                    {!open && <Badge>{finding.status === "resolved" ? "Resolved" : "Dismissed"}</Badge>}
                </span>
                <span className="mt-1.5 block font-medium">
                    <InlineMarkdown text={finding.title} />
                </span>
            </button>
            <div className="space-y-3 px-4 pb-3 text-sm">
                <Markdown source={finding.description} onOpen={onOpen} />
                {finding.suggestion && (
                    <details>
                        <summary className="w-fit cursor-pointer font-medium">How to fix it</summary>
                        <div className="mt-2">
                            <Markdown source={finding.suggestion} onOpen={onOpen} />
                        </div>
                    </details>
                )}
                <p className="text-[13px] text-faint">
                    {SOURCE[finding.source]}, {Math.round(finding.confidence * 100)}% confident
                </p>
                {finding.investigation && (
                    <div className="border-t pt-3">
                        <InvestigationView value={finding.investigation} onOpen={onOpen} />
                    </div>
                )}
                {can("member") && (
                    <div className="flex flex-wrap gap-1.5 border-t pt-3">
                        {open ? (
                            <>
                                {finding.investigation?.status !== "running" && (
                                    <Button
                                        size="sm"
                                        busy={investigate.isPending}
                                        onClick={() => investigate.mutate()}
                                    >
                                        {finding.investigation ? "Investigate again" : "Investigate"}
                                    </Button>
                                )}
                                <ButtonLink size="sm" href={`/tasks/new?${task}`}>
                                    Fix with a task
                                </ButtonLink>
                                <Button
                                    size="sm"
                                    variant="ghost"
                                    disabled={setStatus.isPending}
                                    onClick={() => setStatus.mutate("resolved")}
                                >
                                    Mark resolved
                                </Button>
                                <Button
                                    size="sm"
                                    variant="ghost"
                                    disabled={setStatus.isPending}
                                    onClick={() => setStatus.mutate("dismissed")}
                                >
                                    Dismiss
                                </Button>
                            </>
                        ) : (
                            <Button
                                size="sm"
                                disabled={setStatus.isPending}
                                onClick={() => setStatus.mutate("open")}
                            >
                                Reopen
                            </Button>
                        )}
                    </div>
                )}
            </div>
        </article>
    );
}
