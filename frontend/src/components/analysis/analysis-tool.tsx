"use client";

import * as React from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { count, cx, timeAgo } from "@/lib/format";
import { useAnalyses, useAnalysis, useSend } from "@/lib/queries";
import { useSession } from "@/lib/session";
import type {
    AnalysisDetail,
    AnalysisKind,
    AnalysisRun,
    AnalysisTarget,
    BugsResult,
    ExplainResult,
    ReviewResult,
    TestsResult,
} from "@/lib/types";
import type { OpenSource } from "@/components/markdown";
import { useStudioRepository } from "@/components/studio/shell";
import { SourcePeek, type Source } from "@/components/studio/source-peek";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, Skeleton, WorkingBar } from "@/components/ui/states";
import { ChangePicker } from "./change-picker";
import { BugsView, ExplainView, ReviewView, TestsView } from "./results";
import { CodeTargetPicker } from "./target-picker";

const TOOLS: Record<
    AnalysisKind,
    { title: string; intro: string; action: string; working: string; past: string }
> = {
    explain: {
        title: "Explain code",
        intro: "Choose a file or a part of it. You get its purpose, the flow at run time, who uses it and what to watch out for, next to the code.",
        action: "Explain",
        working: "Reading the code and everything that uses it",
        past: "Explanations",
    },
    bugs: {
        title: "Bug hunter",
        intro: "Choose a file or a part of it. Code rules and the model look for real defects, and every finding points at the lines it is about.",
        action: "Find bugs",
        working: "Checking the code for defects",
        past: "Past checks",
    },
    tests: {
        title: "Test studio",
        intro: "Choose a file or a part of it. The tests follow the framework and conventions your repository already uses.",
        action: "Write tests",
        working: "Studying existing tests and writing new ones",
        past: "Generated tests",
    },
    review: {
        title: "Code review",
        intro: "Choose a pull request, a commit or a pasted diff. Findings stay private until an admin publishes them on GitHub.",
        action: "Review",
        working: "Reading the change and the code around it",
        past: "Past reviews",
    },
};

export function targetLabel({ target }: AnalysisRun): string {
    if (target.pull) return `Pull request #${target.pull}`;
    if (target.commit) return `Commit ${target.commit.slice(0, 7)}`;
    if (target.symbol) return target.symbol;
    return target.path ?? "Pasted diff";
}

function ResultView({
    run,
    repositoryId,
    onOpen,
}: {
    run: AnalysisDetail<unknown>;
    repositoryId: string;
    onOpen: OpenSource;
}) {
    const props = { repositoryId, onOpen };
    switch (run.kind) {
        case "explain":
            return <ExplainView run={run as AnalysisDetail<ExplainResult>} {...props} />;
        case "bugs":
            return <BugsView run={run as AnalysisDetail<BugsResult>} {...props} />;
        case "tests":
            return <TestsView run={run as AnalysisDetail<TestsResult>} repositoryId={repositoryId} />;
        case "review":
            return <ReviewView run={run as AnalysisDetail<ReviewResult>} {...props} />;
    }
}

/** Shared frame of the four analysis tools: target and history beside the result. */
export function AnalysisTool({ kind }: { kind: AnalysisKind }) {
    const tool = TOOLS[kind];
    const repo = useStudioRepository();
    const { can } = useSession();
    const router = useRouter();
    const params = useSearchParams();
    const runId = params.get("run");
    const [target, setTarget] = React.useState<AnalysisTarget>(() => ({
        path: params.get("path") ?? undefined,
        symbol_id: params.get("symbol") ?? undefined,
    }));
    const [source, setSource] = React.useState<Source | null>(null);
    const history = useAnalyses(repo.id, kind);
    const run = useAnalysis<unknown>(repo.id, runId);
    const show = (id: string) => {
        setSource(null);
        router.push(`/repositories/${repo.id}/${kind}?run=${id}`);
    };
    const start = useSend<AnalysisTarget, AnalysisRun>(
        (value) => [
            `/repositories/${repo.id}/analyses`,
            { method: "POST", body: { kind, target: value } },
        ],
        { invalidate: [["analyses", repo.id, kind]], onSuccess: (created) => show(created.id) },
    );
    const chosen = Object.values(target).some(Boolean);

    let result: React.ReactNode;
    if (!runId) {
        result = (
            <div className="max-w-md px-6 py-10 sm:px-10 lg:pt-[12vh]">
                <h1 className="text-2xl font-semibold tracking-tight">{tool.title}</h1>
                <p className="mt-2 text-muted">{tool.intro}</p>
            </div>
        );
    } else if (run.error && !run.data) {
        result = <ErrorState error={run.error} onRetry={() => void run.refetch()} />;
    } else if (!run.data) {
        result = <Skeleton rows={8} className="p-7" />;
    } else if (run.data.status === "failed") {
        const failed = run.data;
        result = (
            <EmptyState
                title="This did not finish"
                action={
                    can("member") && (
                        <Button busy={start.isPending} onClick={() => start.mutate(failed.target)}>
                            Run it again
                        </Button>
                    )
                }
            >
                {failed.error}
            </EmptyState>
        );
    } else if (run.data.status !== "done") {
        result = (
            <div className="mx-auto w-full max-w-sm px-6 pt-[16vh]">
                <WorkingBar label={`${tool.working}: ${targetLabel(run.data)}`} />
            </div>
        );
    } else {
        result = (
            <ResultView
                key={run.data.id}
                run={run.data}
                repositoryId={repo.id}
                onOpen={(path, from, to) => setSource({ path, start: from, end: to })}
            />
        );
    }

    return (
        <div className="flex min-h-0 flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden">
            <aside className="flex shrink-0 flex-col border-b bg-surface lg:w-72 lg:border-b-0 lg:border-r">
                {can("member") && (
                    <form
                        className="space-y-3 border-b p-4"
                        onSubmit={(event) => {
                            event.preventDefault();
                            start.mutate(target);
                        }}
                    >
                        {kind === "review" ? (
                            <ChangePicker repositoryId={repo.id} value={target} onChange={setTarget} />
                        ) : (
                            <CodeTargetPicker
                                repositoryId={repo.id}
                                value={target}
                                onChange={setTarget}
                            />
                        )}
                        <Button
                            type="submit"
                            variant="primary"
                            className="w-full"
                            disabled={!chosen}
                            busy={start.isPending}
                        >
                            {tool.action}
                        </Button>
                    </form>
                )}
                <div className="max-h-48 overflow-y-auto p-2 lg:max-h-none lg:min-h-0 lg:flex-1">
                    <h2 className="px-2 py-1 text-[13px] font-medium">{tool.past}</h2>
                    <ul>
                        {history.data?.map((item) => (
                            <li key={item.id}>
                                <button
                                    type="button"
                                    aria-current={item.id === runId || undefined}
                                    onClick={() => show(item.id)}
                                    className={cx(
                                        "w-full rounded-md px-2 py-1.5 text-left text-[13px] hover:bg-sunken",
                                        item.id === runId && "bg-sunken",
                                    )}
                                >
                                    <span className="block truncate" title={targetLabel(item)}>
                                        {targetLabel(item)}
                                    </span>
                                    <span className="text-xs text-faint">
                                        {timeAgo(item.created_at)}
                                        {item.status === "failed"
                                            ? ", failed"
                                            : item.status !== "done"
                                              ? ", running"
                                              : (kind === "bugs" || kind === "review") &&
                                                `, ${count(item.finding_count, "finding")}`}
                                    </span>
                                </button>
                            </li>
                        ))}
                        {history.data?.length === 0 && (
                            <li className="px-2 py-1 text-[13px] text-faint">Nothing yet.</li>
                        )}
                    </ul>
                </div>
            </aside>
            <div className="flex min-h-[70dvh] min-w-0 flex-1 flex-col lg:min-h-0">{result}</div>
            {source && (
                <SourcePeek repositoryId={repo.id} source={source} onClose={() => setSource(null)} />
            )}
        </div>
    );
}
