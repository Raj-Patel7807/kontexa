"use client";

import { Check, X } from "lucide-react";
import { count, duration } from "@/lib/format";
import type { TaskExecution, TestRun, Verification } from "@/lib/types";
import { DiffView } from "@/components/diff-view";
import { InlineMarkdown } from "@/components/markdown";
import { Badge, Notice } from "@/components/ui/states";

const TEST_STATUS: Record<TestRun["status"], { label: string; tone: "ok" | "bad" | "warn" }> = {
    passed: { label: "Passed", tone: "ok" },
    failed: { label: "Failed", tone: "bad" },
    timeout: { label: "Timed out", tone: "bad" },
    error: { label: "Could not run", tone: "bad" },
    not_run: { label: "Not run", tone: "warn" },
};

function CheckRow({ ok, children }: { ok: boolean; children: React.ReactNode }) {
    return (
        <li className="flex gap-2.5">
            {ok ? (
                <Check size={16} className="mt-0.5 shrink-0 text-ok" aria-label="Met" />
            ) : (
                <X size={16} className="mt-0.5 shrink-0 text-bad" aria-label="Not met" />
            )}
            <span className="min-w-0">{children}</span>
        </li>
    );
}

function Checks({ value }: { value: Verification }) {
    return (
        <section>
            <h2 className="mb-3 font-semibold">Checks</h2>
            <ul className="space-y-2">
                <CheckRow ok={value.scope}>Only files from the approved plan were changed</CheckRow>
                <CheckRow ok={value.secrets}>No secrets in the changes</CheckRow>
                <CheckRow ok={value.syntax}>Every changed file parses</CheckRow>
                {value.criteria.map((c) => (
                    <CheckRow key={c.criterion} ok={c.met}>
                        <InlineMarkdown text={c.criterion} />
                        <span className="block text-[13px] text-muted"><InlineMarkdown text={c.explanation} /></span>
                    </CheckRow>
                ))}
            </ul>
            {value.concerns.length > 0 && (
                <div className="mt-4">
                    <Notice tone="warn">
                        <p className="font-medium">Look at this before you approve</p>
                        <ul className="mt-1 list-disc pl-5">
                            {value.concerns.map((concern, i) => (
                                <li key={i}><InlineMarkdown text={concern} /></li>
                            ))}
                        </ul>
                    </Notice>
                </div>
            )}
        </section>
    );
}

export function ExecutionView({ execution }: { execution: TaskExecution }) {
    const last = execution.test_runs.length - 1;
    // Every test run after the first one follows a repair.
    const repairs = (index: number) =>
        execution.test_runs.slice(0, index).filter((run) => run.phase === "test").length;
    return (
        <div className="space-y-9">
            {execution.verification && <Checks value={execution.verification} />}
            {execution.test_runs.length > 0 && (
                <section>
                    <h2 className="mb-3 font-semibold">Test runs</h2>
                    <ul className="space-y-2">
                        {execution.test_runs.map((run, i) => (
                            <li key={i} className="rounded-md border bg-surface">
                                <details open={i === last && run.status !== "passed"}>
                                    <summary className="flex cursor-pointer flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2">
                                        <Badge tone={TEST_STATUS[run.status].tone}>
                                            {TEST_STATUS[run.status].label}
                                        </Badge>
                                        <span className="min-w-0 truncate font-mono text-[13px]">
                                            {run.command || "No test command found"}
                                        </span>
                                        <span className="ml-auto text-[13px] text-faint">
                                            {repairs(i) > 0 && `After repair ${repairs(i)}, `}
                                            {duration(run.duration_ms)}
                                        </span>
                                    </summary>
                                    <pre className="max-h-80 overflow-auto whitespace-pre-wrap break-words border-t px-3 py-2 font-mono text-xs leading-5 text-muted">
                                        {run.output || "No output."}
                                    </pre>
                                </details>
                            </li>
                        ))}
                    </ul>
                </section>
            )}
            {execution.patch && (
                <section>
                    <h2 className="mb-3 font-semibold">
                        {count(execution.files.length, "changed file")}
                    </h2>
                    <DiffView diff={execution.patch} />
                </section>
            )}
            {execution.status === "running" && !execution.patch && (
                <p className="text-muted">The changes appear here when they are ready.</p>
            )}
        </div>
    );
}
