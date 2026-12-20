"use client";

import * as React from "react";
import Link from "next/link";
import { Check, ChevronLeft } from "lucide-react";
import { cx, timeAgo } from "@/lib/format";
import { useSend } from "@/lib/queries";
import { useSession } from "@/lib/session";
import { useTitle } from "@/lib/use-title";
import type { TaskDetail, TaskStatus } from "@/lib/types";
import { Markdown } from "@/components/markdown";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Field, Textarea } from "@/components/ui/field";
import { Badge, Notice, Tabs, WorkingBar } from "@/components/ui/states";
import { ExecutionView } from "./execution-view";
import { PlanView } from "./plan-view";
import { TASK_STATUS } from "./status";

const STAGES = ["Plan", "Your approval", "Changes and tests", "Your review", "Pull request"];
const STAGE_OF: Partial<Record<TaskStatus, number>> = {
    planning: 0,
    plan_review: 1,
    executing: 2,
    ready: 3,
    publishing: 4,
    completed: 5,
};

/** Index of the current stage; a stopped task stays where it stopped. */
function stageOf(task: TaskDetail): number {
    const known = STAGE_OF[task.status];
    if (known !== undefined) return known;
    if (task.execution) return task.execution.status === "succeeded" ? 4 : 2;
    return task.plan ? 1 : 0;
}

function Stages({ task }: { task: TaskDetail }) {
    const current = stageOf(task);
    const stopped = task.status === "failed" || task.status === "cancelled";
    return (
        <ol className="flex gap-1 overflow-x-auto pb-1" aria-label="Progress">
            {STAGES.map((label, i) => {
                const done = i < current;
                const active = i === current;
                return (
                    <li
                        key={label}
                        aria-current={active ? "step" : undefined}
                        className={cx(
                            "min-w-28 flex-1 border-t-2 pt-2 text-[13px]",
                            active && stopped
                                ? "border-bad text-bad"
                                : done || active
                                  ? "border-ink"
                                  : "border-line-strong text-faint",
                            active && "font-medium",
                        )}
                    >
                        <span className="flex items-center gap-1.5">
                            {done ? <Check size={14} aria-label="Done" /> : <span>{i + 1}</span>}
                            {label}
                        </span>
                    </li>
                );
            })}
        </ol>
    );
}

function Actions({ task }: { task: TaskDetail }) {
    const { can } = useSession();
    const base = `/tasks/${task.id}`;
    const options = { invalidate: [["tasks"], ["overview"]] };
    const [dialog, setDialog] = React.useState<"feedback" | "publish" | "cancel" | null>(null);
    const [feedback, setFeedback] = React.useState("");
    const closing = { ...options, onSuccess: () => setDialog(null) };
    const approve = useSend<void>(
        () => [`${base}/approve-plan`, { method: "POST", body: { plan_hash: task.plan?.plan_hash } }],
        options,
    );
    const publish = useSend<void>(
        () => [
            `${base}/publish`,
            { method: "POST", body: { patch_hash: task.execution?.patch_hash } },
        ],
        closing,
    );
    const changes = useSend<void>(
        () => [`${base}/request-changes`, { method: "POST", body: { feedback: feedback.trim() } }],
        closing,
    );
    const retry = useSend<void>(() => [`${base}/retry`, { method: "POST" }], options);
    const cancel = useSend<void>(() => [`${base}/cancel`, { method: "POST" }], closing);

    if (!can("member")) return null;
    const reviewing = task.status === "plan_review" || task.status === "ready";
    const stopped = task.status === "failed" || task.status === "cancelled";
    const cancellable = ["planning", "plan_review", "executing", "ready"].includes(task.status);
    return (
        <>
            <div className="flex flex-wrap items-center gap-2">
                {task.status === "plan_review" && can("admin") && (
                    <Button variant="primary" busy={approve.isPending} onClick={() => approve.mutate()}>
                        Approve plan
                    </Button>
                )}
                {task.status === "ready" && can("admin") && (
                    <Button variant="primary" onClick={() => setDialog("publish")}>
                        Open pull request
                    </Button>
                )}
                {(reviewing || (task.status === "failed" && task.plan)) && (
                    <Button onClick={() => setDialog("feedback")}>Request changes</Button>
                )}
                {stopped && (
                    <Button variant="primary" busy={retry.isPending} onClick={() => retry.mutate()}>
                        Try again
                    </Button>
                )}
                {cancellable && (
                    <Button variant="ghost" onClick={() => setDialog("cancel")}>
                        Cancel task
                    </Button>
                )}
            </div>
            {reviewing && !can("admin") && (
                <p className="text-[13px] text-muted">
                    An admin of this workspace has to approve {task.status === "ready" ? "the changes" : "the plan"}.
                </p>
            )}
            <Dialog open={dialog === "feedback"} onClose={() => setDialog(null)} title="Request changes">
                <form
                    className="space-y-4"
                    onSubmit={(event) => {
                        event.preventDefault();
                        changes.mutate();
                    }}
                >
                    <Field label="What should be different?" hint="You get a new plan to approve.">
                        {(props) => (
                            <Textarea
                                {...props}
                                autoFocus
                                required
                                rows={5}
                                value={feedback}
                                onChange={(event) => setFeedback(event.target.value)}
                            />
                        )}
                    </Field>
                    <Button
                        type="submit"
                        variant="primary"
                        disabled={!feedback.trim()}
                        busy={changes.isPending}
                    >
                        Request changes
                    </Button>
                </form>
            </Dialog>
            <Dialog open={dialog === "publish"} onClose={() => setDialog(null)} title="Open a pull request?">
                <p className="text-muted">
                    Kontexa pushes these changes to a new branch of {task.repository} and opens a draft
                    pull request. Nothing is merged.
                </p>
                <div className="mt-5 flex justify-end gap-2">
                    <Button onClick={() => setDialog(null)}>Not yet</Button>
                    <Button variant="primary" busy={publish.isPending} onClick={() => publish.mutate()}>
                        Open pull request
                    </Button>
                </div>
            </Dialog>
            <ConfirmDialog
                open={dialog === "cancel"}
                onClose={() => setDialog(null)}
                title="Cancel this task?"
                action="Cancel task"
                busy={cancel.isPending}
                onConfirm={() => cancel.mutate()}
            >
                Work in progress is dropped. The plan stays here and you can start again from it.
            </ConfirmDialog>
        </>
    );
}

function Timeline({ task }: { task: TaskDetail }) {
    const entries = [
        ...task.timeline.map((e) => ({ key: `e${e.id}`, text: e.message, at: e.created_at, note: "" })),
        ...task.approvals.map((a, i) => ({
            key: `a${i}`,
            text: `${a.user ?? "A former member"} ${a.decision === "approved" ? (a.action === "plan" ? "approved the plan" : "approved the pull request") : "asked for changes"}`,
            at: a.created_at,
            note: a.comment ?? "",
        })),
    ].sort((a, b) => b.at.localeCompare(a.at));
    return (
        <ol className="space-y-3 border-l pl-4 text-[13px]">
            {entries.map((entry) => (
                <li key={entry.key}>
                    <span className="break-words">{entry.text}</span>
                    {entry.note && <span className="block text-muted">“{entry.note}”</span>}
                    <span className="block text-faint">{timeAgo(entry.at)}</span>
                </li>
            ))}
        </ol>
    );
}

type Tab = "changes" | "plan" | "request";

export function TaskView({ task }: { task: TaskDetail }) {
    useTitle(task.title);
    const status = TASK_STATUS[task.status];
    const busy = ["planning", "executing", "publishing"].includes(task.status);
    const [chosen, setChosen] = React.useState<Tab | null>(null);
    // During a new planning round the old changes no longer matter.
    const showChanges =
        task.execution !== null && task.status !== "planning" && task.status !== "plan_review";
    const tabs: { value: Tab; label: string }[] = [
        ...(showChanges ? [{ value: "changes" as const, label: "Changes" }] : []),
        ...(task.plan ? [{ value: "plan" as const, label: `Plan, version ${task.plan.version}` }] : []),
        { value: "request", label: "Request" },
    ];
    const tab = tabs.find((t) => t.value === chosen)?.value ?? tabs[0].value;
    const latest = task.timeline.at(-1)?.message;
    return (
        <>
            <Link
                href="/tasks"
                className="mb-4 inline-flex items-center gap-1 text-[13px] text-muted hover:text-ink"
            >
                <ChevronLeft size={15} /> All tasks
            </Link>
            <header className="space-y-4">
                <div>
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                        <h1 className="min-w-0 break-words text-[1.65rem] font-semibold leading-tight tracking-tight">
                            {task.title}
                        </h1>
                        <Badge tone={status.tone}>{status.label}</Badge>
                    </div>
                    <p className="mt-1 text-muted">
                        <Link href={`/repositories/${task.repository_id}`} className="hover:underline">
                            {task.repository}
                        </Link>
                        {task.issue_number && `, from issue #${task.issue_number}`}, created{" "}
                        {timeAgo(task.created_at)}
                    </p>
                </div>
                <Stages task={task} />
                {task.error && <Notice tone="bad">{task.error}</Notice>}
                {busy && <WorkingBar label={latest ?? "Starting"} />}
                {task.pr_url && (
                    <Notice
                        tone="ok"
                        action={
                            <a
                                href={task.pr_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="font-medium underline underline-offset-4"
                            >
                                View pull request
                            </a>
                        }
                    >
                        Draft pull request #{task.pr_number} is open from {task.branch_name}.
                    </Notice>
                )}
                <Actions task={task} />
            </header>
            <div className="mt-9 grid gap-10 lg:grid-cols-[1fr_15rem]">
                <div className="min-w-0">
                    <Tabs label="Task details" value={tab} onChange={setChosen} tabs={tabs} />
                    <div className="mt-6">
                        {tab === "changes" && task.execution && (
                            <ExecutionView execution={task.execution} />
                        )}
                        {tab === "plan" && task.plan && (
                            <PlanView plan={task.plan} repositoryId={task.repository_id} />
                        )}
                        {tab === "request" && (
                            <div className="max-w-2xl">
                                <Markdown source={task.description} />
                            </div>
                        )}
                    </div>
                </div>
                <aside>
                    <h2 className="mb-3 font-semibold">History</h2>
                    <Timeline task={task} />
                </aside>
            </div>
        </>
    );
}
