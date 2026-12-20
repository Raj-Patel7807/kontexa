"use client";

import * as React from "react";
import { errorMessage } from "@/lib/api";
import { cx, timeAgo } from "@/lib/format";
import { useGet } from "@/lib/queries";
import type { AnalysisTarget, Commit, PullRequest } from "@/lib/types";
import { Field, Textarea } from "@/components/ui/field";
import { Notice, Skeleton, Tabs } from "@/components/ui/states";

type Kind = "pull" | "commit" | "diff";

interface Option {
    key: string;
    title: string;
    detail: string;
    target: AnalysisTarget;
}

function Options({
    options,
    error,
    empty,
    selected,
    onSelect,
}: {
    options?: Option[];
    error: unknown;
    empty: string;
    selected?: string;
    onSelect: (option: Option) => void;
}) {
    if (error) return <Notice tone="bad">{errorMessage(error)}</Notice>;
    if (!options) return <Skeleton rows={4} />;
    if (options.length === 0) return <p className="text-[13px] text-muted">{empty}</p>;
    return (
        <ul className="max-h-64 overflow-y-auto rounded-md border bg-surface">
            {options.map((option) => (
                <li key={option.key}>
                    <button
                        type="button"
                        aria-pressed={option.key === selected}
                        onClick={() => onSelect(option)}
                        className={cx(
                            "block w-full border-l-2 px-2.5 py-1.5 text-left text-[13px] hover:bg-sunken",
                            option.key === selected ? "border-l-ink bg-sunken" : "border-l-transparent",
                        )}
                    >
                        <span className="block truncate">{option.title}</span>
                        <span className="block truncate text-xs text-faint">{option.detail}</span>
                    </button>
                </li>
            ))}
        </ul>
    );
}

/** Choose what to review: a pull request, a commit or a pasted diff. */
export function ChangePicker({
    repositoryId,
    value,
    onChange,
}: {
    repositoryId: string;
    value: AnalysisTarget;
    onChange: (value: AnalysisTarget) => void;
}) {
    const [kind, setKind] = React.useState<Kind>("pull");
    const base = `/repositories/${repositoryId}`;
    const pulls = useGet<PullRequest[]>(["pulls", repositoryId], kind === "pull" ? `${base}/pulls` : null);
    const commits = useGet<Commit[]>(
        ["commits", repositoryId],
        kind === "commit" ? `${base}/commits` : null,
    );
    return (
        <div className="space-y-3">
            <Tabs
                label="What to review"
                value={kind}
                onChange={(next) => {
                    setKind(next);
                    onChange({});
                }}
                tabs={[
                    { value: "pull", label: "Pull request" },
                    { value: "commit", label: "Commit" },
                    { value: "diff", label: "Diff" },
                ]}
            />
            {kind === "pull" && (
                <Options
                    error={pulls.error}
                    empty="There are no open pull requests."
                    selected={String(value.pull)}
                    onSelect={(option) => onChange(option.target)}
                    options={pulls.data?.map((pr) => ({
                        key: String(pr.number),
                        title: `#${pr.number} ${pr.title}`,
                        detail: `${pr.author ?? "unknown"}, updated ${timeAgo(pr.updated_at)}${pr.draft ? ", draft" : ""}`,
                        target: { pull: pr.number },
                    }))}
                />
            )}
            {kind === "commit" && (
                <Options
                    error={commits.error}
                    empty="There are no commits."
                    selected={value.commit}
                    onSelect={(option) => onChange(option.target)}
                    options={commits.data?.map((commit) => ({
                        key: commit.sha,
                        title: commit.message.split("\n")[0],
                        detail: `${commit.sha.slice(0, 7)} by ${commit.author ?? "unknown"}${commit.date ? `, ${timeAgo(commit.date)}` : ""}`,
                        target: { commit: commit.sha },
                    }))}
                />
            )}
            {kind === "diff" && (
                <Field label="Unified diff" hint="The output of git diff.">
                    {(props) => (
                        <Textarea
                            {...props}
                            rows={8}
                            spellCheck={false}
                            value={value.diff ?? ""}
                            onChange={(event) => onChange({ diff: event.target.value || undefined })}
                            className="font-mono text-xs"
                        />
                    )}
                </Field>
            )}
        </div>
    );
}
