"use client";

import * as React from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { errorMessage } from "@/lib/api";
import { cx, timeAgo } from "@/lib/format";
import { useGet, useRepositories, useSend } from "@/lib/queries";
import type { Issue, Task } from "@/lib/types";
import { PageHeader } from "@/components/page-header";
import { Button, ButtonLink } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { EmptyState, ErrorState, Notice, Skeleton, Tabs } from "@/components/ui/states";

function IssuePicker({
    repositoryId,
    value,
    onChange,
}: {
    repositoryId: string;
    value: number | null;
    onChange: (issue: number) => void;
}) {
    const issues = useGet<Issue[]>(["issues", repositoryId], `/repositories/${repositoryId}/issues`);
    if (issues.error) return <Notice tone="bad">{errorMessage(issues.error)}</Notice>;
    if (!issues.data) return <Skeleton rows={4} />;
    if (issues.data.length === 0) return <p className="text-muted">There are no open issues.</p>;
    return (
        <ul className="max-h-80 divide-y overflow-y-auto rounded-md border bg-surface">
            {issues.data.map((issue) => (
                <li key={issue.number}>
                    <button
                        type="button"
                        aria-pressed={issue.number === value}
                        onClick={() => onChange(issue.number)}
                        className={cx(
                            "block w-full border-l-2 px-3 py-2 text-left hover:bg-sunken",
                            issue.number === value ? "border-l-ink bg-sunken" : "border-l-transparent",
                        )}
                    >
                        <span className="block">{issue.title}</span>
                        <span className="text-[13px] text-faint">
                            #{issue.number} by {issue.author ?? "unknown"}, updated{" "}
                            {timeAgo(issue.updated_at)}
                        </span>
                    </button>
                </li>
            ))}
        </ul>
    );
}

export function NewTask() {
    const router = useRouter();
    const params = useSearchParams();
    const repositories = useRepositories();
    const finding = params.get("finding");
    const [repositoryId, setRepositoryId] = React.useState(params.get("repository") ?? "");
    const [source, setSource] = React.useState<"prompt" | "issue">("prompt");
    const [issue, setIssue] = React.useState<number | null>(null);
    const [title, setTitle] = React.useState(params.get("title") ?? "");
    const [description, setDescription] = React.useState(params.get("description") ?? "");

    const ready = repositories.data?.filter((r) => r.indexed_at) ?? [];
    const selected = ready.find((r) => r.id === repositoryId) ?? ready[0];
    const fromIssue = !finding && source === "issue";
    const create = useSend<void, Task>(
        () => [
            "/tasks",
            {
                method: "POST",
                body: {
                    repository_id: selected?.id,
                    title: fromIssue ? "" : title.trim(),
                    description: description.trim(),
                    finding_id: finding ?? undefined,
                    issue_number: fromIssue ? issue : undefined,
                },
            },
        ],
        {
            invalidate: [["tasks", "list"], ["overview"]],
            onSuccess: (task) => router.push(`/tasks/${task.id}`),
        },
    );

    if (repositories.error && !repositories.data) return <ErrorState error={repositories.error} />;
    if (!repositories.data) return <Skeleton rows={6} />;
    if (!selected) {
        return (
            <EmptyState
                title="Add a repository first"
                action={
                    <ButtonLink href="/repositories" variant="primary">
                        Repositories
                    </ButtonLink>
                }
            >
                A task needs a repository that has been indexed.
            </EmptyState>
        );
    }
    const valid = fromIssue ? issue !== null : finding ? true : title.trim() && description.trim();
    return (
        <div className="max-w-2xl">
            <PageHeader
                title="New task"
                description="You get a plan to approve first. No code is written before that."
            />
            <form
                className="space-y-6"
                onSubmit={(event) => {
                    event.preventDefault();
                    create.mutate();
                }}
            >
                <Field label="Repository">
                    {(props) => (
                        <Select
                            {...props}
                            value={selected.id}
                            disabled={finding !== null}
                            onChange={(event) => {
                                setRepositoryId(event.target.value);
                                setIssue(null);
                            }}
                        >
                            {ready.map((r) => (
                                <option key={r.id} value={r.id}>
                                    {r.full_name}
                                </option>
                            ))}
                        </Select>
                    )}
                </Field>
                {finding ? (
                    <Notice tone="accent">
                        The finding, its location and the suggested fix are included.
                    </Notice>
                ) : (
                    <Tabs
                        label="Start from"
                        value={source}
                        onChange={setSource}
                        tabs={[
                            { value: "prompt", label: "Describe it" },
                            { value: "issue", label: "From a GitHub issue" },
                        ]}
                    />
                )}
                {fromIssue && (
                    <IssuePicker
                        key={selected.id}
                        repositoryId={selected.id}
                        value={issue}
                        onChange={setIssue}
                    />
                )}
                {!fromIssue && !finding && (
                    <Field label="Title">
                        {(props) => (
                            <Input
                                {...props}
                                value={title}
                                maxLength={300}
                                placeholder="Retry failed webhook deliveries"
                                onChange={(event) => setTitle(event.target.value)}
                            />
                        )}
                    </Field>
                )}
                <Field
                    label={fromIssue || finding ? "Anything to add (optional)" : "What should change?"}
                    hint="Expected behaviour, limits and edge cases lead to a better plan."
                >
                    {(props) => (
                        <Textarea
                            {...props}
                            rows={fromIssue || finding ? 4 : 8}
                            value={description}
                            maxLength={20000}
                            onChange={(event) => setDescription(event.target.value)}
                        />
                    )}
                </Field>
                <Button type="submit" variant="primary" disabled={!valid} busy={create.isPending}>
                    Create plan
                </Button>
            </form>
        </div>
    );
}
