"use client";

import * as React from "react";
import { count, lineRange } from "@/lib/format";
import { useFile, useSend } from "@/lib/queries";
import { useSession } from "@/lib/session";
import type {
    AnalysisDetail,
    BugsResult,
    ExplainResult,
    Finding,
    ReviewResult,
    TestsResult,
} from "@/lib/types";
import { CodeView } from "@/components/code-view";
import { CopyButton } from "@/components/copy-button";
import { DiffView } from "@/components/diff-view";
import { InlineMarkdown, Markdown, type OpenSource } from "@/components/markdown";
import { Button, ButtonLink } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Badge, EmptyState, ErrorState, Notice, Skeleton } from "@/components/ui/states";
import { FindingCard, SeverityBadge } from "./finding-card";

type Range = [number, number];

/** Text on one side, the code it is about on the other. */
function BesideCode({
    repositoryId,
    path,
    marked,
    children,
}: {
    repositoryId: string;
    path: string;
    marked?: Range;
    children: React.ReactNode;
}) {
    const file = useFile(repositoryId, path);
    return (
        <div className="flex min-h-0 flex-1 flex-col overflow-y-auto xl:flex-row xl:overflow-hidden">
            <div className="min-w-0 p-5 sm:p-7 xl:flex-1 xl:overflow-y-auto">{children}</div>
            <div className="flex h-[70dvh] min-w-0 flex-col border-t xl:h-auto xl:w-1/2 xl:border-l xl:border-t-0">
                <p className="shrink-0 truncate border-b bg-surface px-3 py-1.5 font-mono text-[13px]">
                    {path}
                </p>
                {file.error ? (
                    <ErrorState error={file.error} />
                ) : file.data ? (
                    <CodeView
                        className="min-h-0 flex-1"
                        code={file.data.content}
                        language={file.data.language}
                        marked={marked}
                        scrollToMarked
                    />
                ) : (
                    <Skeleton rows={10} className="p-5" />
                )}
            </div>
        </div>
    );
}

function TextList({ title, items, onOpen, ordered }: {
    title: string;
    items: string[];
    onOpen?: OpenSource;
    ordered?: boolean;
}) {
    if (items.length === 0) return null;
    const List = ordered ? "ol" : "ul";
    return (
        <section>
            <h2 className="mb-2 font-semibold">{title}</h2>
            <List className={`space-y-1.5 pl-5 marker:text-faint ${ordered ? "list-decimal" : "list-disc"}`}>
                {items.map((item, i) => (
                    <li key={i}>
                        <InlineMarkdown text={item} onOpen={onOpen} />
                    </li>
                ))}
            </List>
        </section>
    );
}

export function ExplainView({ run, repositoryId, onOpen }: {
    run: AnalysisDetail<ExplainResult>;
    repositoryId: string;
    onOpen: OpenSource;
}) {
    const result = run.result!;
    const [marked, setMarked] = React.useState<Range | undefined>(
        run.target.symbol_id ? result.lines : undefined,
    );
    return (
        <BesideCode repositoryId={repositoryId} path={run.target.path!} marked={marked}>
            <div className="max-w-2xl space-y-7">
                <Markdown source={result.summary} onOpen={onOpen} />
                <TextList title="What it is responsible for" items={result.responsibilities} onOpen={onOpen} />
                <TextList title="What happens, in order" items={result.flow} onOpen={onOpen} ordered />
                {result.key_parts.length > 0 && (
                    <section>
                        <h2 className="mb-2 font-semibold">Key parts</h2>
                        <ul className="divide-y rounded-md border bg-surface">
                            {result.key_parts.map((part) => {
                                const active = marked?.[0] === part.start_line && marked[1] === part.end_line;
                                return (
                                    <li key={`${part.name}:${part.start_line}`}>
                                        <button
                                            type="button"
                                            aria-pressed={active}
                                            onClick={() => setMarked([part.start_line, part.end_line])}
                                            className="flex w-full text-left hover:bg-sunken"
                                        >
                                            <span
                                                className={`w-20 shrink-0 border-r-2 py-2.5 pr-2 text-right font-mono text-[12.5px] ${active ? "border-accent bg-accent-soft text-accent" : "text-faint"}`}
                                            >
                                                {lineRange(part.start_line, part.end_line)}
                                            </span>
                                            <span className="min-w-0 px-3 py-2.5">
                                                <span className="break-all font-mono text-[13px] font-medium">
                                                    {part.name}
                                                </span>
                                                <span className="block text-muted">
                                                    <InlineMarkdown text={part.explanation} onOpen={onOpen} />
                                                </span>
                                            </span>
                                        </button>
                                    </li>
                                );
                            })}
                        </ul>
                    </section>
                )}
                <TextList title="Depends on" items={result.dependencies} onOpen={onOpen} />
                <TextList title="Used by" items={result.used_by} onOpen={onOpen} />
                <TextList title="Watch out for" items={result.caveats} onOpen={onOpen} />
            </div>
        </BesideCode>
    );
}

function Findings({ findings, repositoryId, selected, onOpen }: {
    findings: Finding[];
    repositoryId: string;
    selected?: string;
    onOpen: (finding: Finding | null, path: string, start: number, end: number) => void;
}) {
    return (
        <div className="space-y-3">
            {findings.map((finding) => (
                <FindingCard
                    key={finding.id}
                    finding={finding}
                    repositoryId={repositoryId}
                    selected={finding.id === selected}
                    onOpen={(path, start, end) => {
                        const own = path === finding.path && start === finding.start_line;
                        onOpen(own ? finding : null, path, start, end);
                    }}
                />
            ))}
        </div>
    );
}

export function BugsView({ run, repositoryId, onOpen }: {
    run: AnalysisDetail<BugsResult>;
    repositoryId: string;
    onOpen: OpenSource;
}) {
    const [selected, setSelected] = React.useState<Finding | null>(run.findings[0] ?? null);
    const { findings } = run;
    return (
        <BesideCode
            repositoryId={repositoryId}
            path={run.target.path!}
            marked={selected ? [selected.start_line, selected.end_line] : undefined}
        >
            <div className="max-w-2xl">
                <p className="mb-4 text-muted">
                    {findings.length === 0
                        ? `No problems found in ${count(run.result!.lines_checked, "line")}. That does not prove there are none.`
                        : `${count(findings.length, "possible problem")} in ${count(run.result!.lines_checked, "line")}, most severe first.`}
                </p>
                <Findings
                    findings={findings}
                    repositoryId={repositoryId}
                    selected={selected?.id}
                    onOpen={(finding, path, start, end) =>
                        finding ? setSelected(finding) : onOpen(path, start, end)
                    }
                />
            </div>
        </BesideCode>
    );
}

export function TestsView({ run, repositoryId }: {
    run: AnalysisDetail<TestsResult>;
    repositoryId: string;
}) {
    const result = run.result!;
    const name = run.target.symbol ?? run.target.path;
    const task = new URLSearchParams({
        repository: repositoryId,
        title: `Add tests for ${name}`.slice(0, 200),
        description: `Add unit tests for ${name} in ${result.test_path}, using ${result.framework}.\n\nCover:\n${result.cases.map((c) => `- ${c.covers}`).join("\n")}`,
    });
    return (
        <div className="min-h-0 flex-1 overflow-y-auto p-5 sm:p-7">
            <div className="grid gap-8 xl:grid-cols-[1fr_20rem]">
                <div className="min-w-0">
                    {result.syntax_error && (
                        <div className="mb-3">
                            <Notice tone="warn">
                                This file does not parse yet: {result.syntax_error}
                            </Notice>
                        </div>
                    )}
                    <div className="overflow-hidden rounded-md border">
                        <div className="flex items-center gap-2 border-b bg-surface py-1 pl-3 pr-1">
                            <span className="min-w-0 flex-1 truncate font-mono text-[13px]">
                                {result.test_path}
                            </span>
                            <CopyButton text={result.code} label="Copy tests" />
                        </div>
                        <CodeView code={result.code} language={result.language} />
                    </div>
                </div>
                <div className="space-y-6">
                    <p className="text-muted">
                        {count(result.cases.length, "test")} for {result.framework}. They have not been
                        run. A task adds them to the repository and runs them in a sandbox.
                    </p>
                    <ButtonLink href={`/tasks/new?${task}`}>Add with a task</ButtonLink>
                    <section>
                        <h2 className="mb-2 font-semibold">Covered</h2>
                        <ul className="space-y-2.5">
                            {result.cases.map((item) => (
                                <li key={item.name}>
                                    <InlineMarkdown text={item.covers} />
                                    <span className="block break-all font-mono text-xs text-faint">
                                        {item.name}
                                    </span>
                                </li>
                            ))}
                        </ul>
                    </section>
                    <TextList title="Notes" items={result.notes} />
                </div>
            </div>
        </div>
    );
}

const RISK = { low: "ok", medium: "warn", high: "bad" } as const;

export function ReviewView({ run, repositoryId, onOpen }: {
    run: AnalysisDetail<ReviewResult>;
    repositoryId: string;
    onOpen: OpenSource;
}) {
    const { can } = useSession();
    const result = run.result!;
    const [confirming, setConfirming] = React.useState(false);
    const publish = useSend<void, { url: string }>(
        () => [`/repositories/${repositoryId}/analyses/${run.id}/publish`, { method: "POST" }],
        {
            invalidate: [["analyses", repositoryId]],
            success: "Review published on GitHub",
            onSuccess: () => setConfirming(false),
        },
    );
    const annotations = React.useMemo(() => {
        const map = new Map<string, Map<number, React.ReactNode>>();
        for (const finding of run.findings) {
            const lines = map.get(finding.path) ?? new Map<number, React.ReactNode>();
            lines.set(
                finding.end_line,
                <>
                    {lines.get(finding.end_line)}
                    <a
                        href={`#finding-${finding.id}`}
                        className="sticky left-0 my-1 ml-24 flex w-fit max-w-xl items-center gap-2 rounded-md border bg-surface px-2.5 py-1 font-sans text-[13px] hover:border-ink"
                    >
                        <SeverityBadge severity={finding.severity} /> {finding.title}
                    </a>
                </>,
            );
            map.set(finding.path, lines);
        }
        return map;
    }, [run.findings]);
    return (
        <div className="min-h-0 flex-1 overflow-y-auto p-5 sm:p-7">
            <div className="max-w-5xl space-y-8">
                <header>
                    <div className="flex flex-wrap items-start justify-between gap-4">
                        <h1 className="min-w-0 text-xl font-semibold">{result.title}</h1>
                        {result.published_url ? (
                            <a
                                href={result.published_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="underline underline-offset-4"
                            >
                                View the review on GitHub
                            </a>
                        ) : (
                            run.target.pull &&
                            can("admin") && (
                                <Button onClick={() => setConfirming(true)}>Publish on GitHub</Button>
                            )
                        )}
                    </div>
                    <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-muted">
                        <Badge tone={RISK[result.risk]}>
                            {{ low: "Low", medium: "Medium", high: "High" }[result.risk]} risk
                        </Badge>
                        {count(result.files.length, "file")} changed,{" "}
                        {count(run.findings.length, "finding")}
                    </p>
                    <div className="mt-4 max-w-3xl">
                        <Markdown source={result.summary} onOpen={onOpen} />
                    </div>
                    {result.omitted_files.length > 0 && (
                        <p className="mt-3 text-[13px] text-warn">
                            Too large to include in this review: {result.omitted_files.join(", ")}
                        </p>
                    )}
                </header>
                {run.findings.length > 0 && (
                    <section className="max-w-3xl">
                        <h2 className="mb-3 font-semibold">Findings</h2>
                        <div className="space-y-3">
                            {run.findings.map((finding) => (
                                <div key={finding.id} id={`finding-${finding.id}`}>
                                    <FindingCard
                                        finding={finding}
                                        repositoryId={repositoryId}
                                        onOpen={onOpen}
                                    />
                                </div>
                            ))}
                        </div>
                    </section>
                )}
                <div className="grid gap-8 sm:grid-cols-2">
                    <TextList title="Done well" items={result.strengths} onOpen={onOpen} />
                    <TextList title="Missing tests" items={result.missing_tests} onOpen={onOpen} />
                </div>
                {result.diff ? (
                    <section>
                        <h2 className="mb-3 font-semibold">Changes</h2>
                        <DiffView diff={result.diff} annotations={annotations} />
                    </section>
                ) : (
                    <EmptyState title="The diff is too large to show here" />
                )}
            </div>
            <ConfirmDialog
                open={confirming}
                onClose={() => setConfirming(false)}
                title="Publish this review?"
                action="Publish review"
                busy={publish.isPending}
                onConfirm={() => publish.mutate()}
            >
                It is posted as a comment review on pull request #{run.target.pull}, with a comment on
                each line that has an open finding. Everyone with access to the pull request sees it.
            </ConfirmDialog>
        </div>
    );
}
