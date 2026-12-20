"use client";

import Link from "next/link";
import { fileHref } from "@/lib/format";
import type { TaskPlan } from "@/lib/types";
import { InlineMarkdown, Markdown } from "@/components/markdown";
import { Badge, Notice } from "@/components/ui/states";

const ACTIONS = {
    modify: { label: "Change", tone: "neutral" },
    create: { label: "New", tone: "ok" },
    delete: { label: "Delete", tone: "bad" },
} as const;

function List({ title, items }: { title: string; items: string[] }) {
    if (items.length === 0) return null;
    return (
        <section>
            <h3 className="mb-1.5 font-semibold">{title}</h3>
            <ul className="list-disc space-y-1 pl-5 marker:text-faint">
                {items.map((item, i) => (
                    <li key={i}>
                        <InlineMarkdown text={item} />
                    </li>
                ))}
            </ul>
        </section>
    );
}

export function PlanView({ plan, repositoryId }: { plan: TaskPlan; repositoryId: string }) {
    const { content } = plan;
    return (
        <div className="max-w-3xl space-y-8">
            {plan.feedback && <Notice tone="warn">Changes requested: {plan.feedback}</Notice>}
            <div className="space-y-3">
                <Markdown source={content.summary} />
                <Markdown source={content.approach} />
            </div>
            <section>
                <h2 className="mb-3 font-semibold">Steps</h2>
                <ol className="divide-y rounded-lg border bg-surface">
                    {content.steps.map((step, i) => (
                        <li key={i} className="flex gap-4 p-4">
                            <span className="w-5 shrink-0 text-right tabular-nums text-faint">{i + 1}</span>
                            <div className="min-w-0 flex-1">
                                <h3 className="font-medium">{step.title}</h3>
                                <p className="mt-0.5 whitespace-pre-wrap text-muted"><InlineMarkdown text={step.description} /></p>
                                <ul className="mt-3 space-y-2">
                                    {step.files.map((file) => (
                                        <li key={file.path} className="flex items-start gap-2.5">
                                            <Badge tone={ACTIONS[file.action].tone}>
                                                {ACTIONS[file.action].label}
                                            </Badge>
                                            <span className="min-w-0 text-[13px]">
                                                {file.action === "create" ? (
                                                    <span className="break-all font-mono">{file.path}</span>
                                                ) : (
                                                    <Link
                                                        href={fileHref(repositoryId, file.path)}
                                                        className="break-all font-mono hover:underline"
                                                    >
                                                        {file.path}
                                                    </Link>
                                                )}
                                                <span className="block text-muted"><InlineMarkdown text={file.reason} /></span>
                                            </span>
                                        </li>
                                    ))}
                                </ul>
                            </div>
                        </li>
                    ))}
                </ol>
            </section>
            <List title="Done when" items={content.acceptance_criteria} />
            <section>
                <h3 className="mb-1.5 font-semibold">How it is tested</h3>
                <p className="whitespace-pre-wrap"><InlineMarkdown text={content.test_strategy} /></p>
            </section>
            <List title="Risks" items={content.risks} />
            <List title="Assumptions" items={content.assumptions} />
            <p className="text-[13px] text-faint">
                Based on commit <span className="font-mono">{plan.base_commit.slice(0, 7)}</span>. Only
                the files listed here can be changed.
            </p>
        </div>
    );
}
