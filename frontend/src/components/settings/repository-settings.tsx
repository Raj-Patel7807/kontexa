"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Trash2 } from "lucide-react";
import { useGet, useSend } from "@/lib/queries";
import { useSession } from "@/lib/session";
import type { Memory } from "@/lib/types";
import { IndexPanel, useIndexActions } from "@/components/indexing";
import { useStudioRepository } from "@/components/studio/shell";
import { Button, IconButton } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { Badge, ErrorState, Skeleton } from "@/components/ui/states";

function GeneralForm() {
    const repo = useStudioRepository();
    const { can } = useSession();
    const branches = useGet<string[]>(["branches", repo.id], `/repositories/${repo.id}/branches`, {
        staleTime: 60_000,
    });
    const [branch, setBranch] = React.useState(repo.branch);
    const [install, setInstall] = React.useState(repo.settings.install_command ?? "");
    const [test, setTest] = React.useState(repo.settings.test_command ?? "");
    const [autoReview, setAutoReview] = React.useState(repo.settings.auto_review);
    const save = useSend<void>(
        () => [
            `/repositories/${repo.id}`,
            {
                method: "PATCH",
                body: {
                    branch: branch === repo.branch ? undefined : branch,
                    settings: {
                        install_command: install.trim() || null,
                        test_command: test.trim() || null,
                        auto_review: autoReview,
                    },
                },
            },
        ],
        {
            invalidate: [["repository", repo.id, "info"], ["repositories"]],
            success: "Settings saved",
        },
    );
    // The saved branch stays available even if GitHub cannot be reached.
    const options = [...new Set([repo.branch, ...(branches.data ?? [])])];
    const disabled = !can("admin");
    return (
        <form
            className="space-y-5"
            onSubmit={(event) => {
                event.preventDefault();
                save.mutate();
            }}
        >
            <Field label="Branch" hint="Changing it indexes the repository again.">
                {(props) => (
                    <Select
                        {...props}
                        value={branch}
                        disabled={disabled}
                        onChange={(event) => setBranch(event.target.value)}
                    >
                        {options.map((name) => (
                            <option key={name}>{name}</option>
                        ))}
                    </Select>
                )}
            </Field>
            <Field label="Install command" hint="Runs in the sandbox before the tests. Leave empty to detect it.">
                {(props) => (
                    <Input
                        {...props}
                        value={install}
                        disabled={disabled}
                        placeholder="pip install -e .[dev]"
                        onChange={(event) => setInstall(event.target.value)}
                        className="font-mono text-[13px]"
                    />
                )}
            </Field>
            <Field label="Test command" hint="Runs without network access. Leave empty to detect it.">
                {(props) => (
                    <Input
                        {...props}
                        value={test}
                        disabled={disabled}
                        placeholder="pytest -q"
                        onChange={(event) => setTest(event.target.value)}
                        className="font-mono text-[13px]"
                    />
                )}
            </Field>
            <label className="flex items-start gap-2.5">
                <input
                    type="checkbox"
                    checked={autoReview}
                    disabled={disabled}
                    onChange={(event) => setAutoReview(event.target.checked)}
                    className="mt-1 accent-[var(--ink)]"
                />
                <span>
                    Review new pull requests automatically
                    <span className="block text-[13px] text-muted">
                        Needs the GitHub webhook. Results stay in Kontexa until an admin publishes them.
                    </span>
                </span>
            </label>
            {can("admin") ? (
                <Button type="submit" variant="primary" busy={save.isPending}>
                    Save settings
                </Button>
            ) : (
                <p className="text-[13px] text-muted">Only admins can change these settings.</p>
            )}
        </form>
    );
}

function Index() {
    const repo = useStudioRepository();
    const { can } = useSession();
    const { sync } = useIndexActions(repo);
    const running = repo.index_status === "indexing" || repo.index_status === "cancelling";
    return (
        <section>
            <h2 className="font-semibold">Index</h2>
            <p className="mb-4 mt-1 text-muted">
                The parsed copy of {repo.branch} that search, chat and analyses read.
            </p>
            <IndexPanel repository={repo} />
            {can("member") && (
                <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2">
                    <Button busy={sync.isPending} disabled={running} onClick={() => sync.mutate(true)}>
                        Re-index from scratch
                    </Button>
                    <span className="text-[13px] text-muted">
                        Parses every file and recomputes every embedding.
                    </span>
                </div>
            )}
        </section>
    );
}

const KINDS: Record<Memory["kind"], string> = { rule: "Rule", decision: "Decision", note: "Note" };

function Memories() {
    const repo = useStudioRepository();
    const { can } = useSession();
    const base = `/repositories/${repo.id}/memories`;
    const memories = useGet<Memory[]>(["memories", repo.id], base);
    const options = { invalidate: [["memories", repo.id]] };
    const [kind, setKind] = React.useState<Memory["kind"]>("rule");
    const [content, setContent] = React.useState("");
    const add = useSend<void>(
        () => [base, { method: "POST", body: { kind, content: content.trim() } }],
        { ...options, onSuccess: () => setContent("") },
    );
    const remove = useSend<string>((id) => [`${base}/${id}`, { method: "DELETE" }], options);
    return (
        <section>
            <h2 className="font-semibold">Project memory</h2>
            <p className="mb-4 mt-1 text-muted">
                Conventions and decisions that answers, reviews and plans have to respect.
            </p>
            {memories.error ? (
                <ErrorState error={memories.error} />
            ) : !memories.data ? (
                <Skeleton rows={3} />
            ) : (
                memories.data.length > 0 && (
                    <ul className="mb-4 divide-y rounded-md border bg-surface">
                        {memories.data.map((memory) => (
                            <li key={memory.id} className="flex items-start gap-3 py-2 pl-3 pr-2">
                                <Badge>{KINDS[memory.kind]}</Badge>
                                <span className="min-w-0 flex-1 whitespace-pre-wrap break-words">
                                    {memory.content}
                                </span>
                                {can("member") && (
                                    <IconButton
                                        label="Delete memory"
                                        className="h-6 w-6"
                                        disabled={remove.isPending}
                                        onClick={() => remove.mutate(memory.id)}
                                    >
                                        <Trash2 size={14} />
                                    </IconButton>
                                )}
                            </li>
                        ))}
                    </ul>
                )
            )}
            {can("member") && (
                <form
                    className="space-y-3"
                    onSubmit={(event) => {
                        event.preventDefault();
                        add.mutate();
                    }}
                >
                    <Field label="Add to memory">
                        {(props) => (
                            <Textarea
                                {...props}
                                rows={2}
                                minLength={3}
                                maxLength={2000}
                                required
                                value={content}
                                placeholder="Database access goes through repositories/, never from handlers."
                                onChange={(event) => setContent(event.target.value)}
                            />
                        )}
                    </Field>
                    <div className="flex gap-2">
                        <Select
                            aria-label="Kind"
                            className="w-auto"
                            value={kind}
                            onChange={(event) => setKind(event.target.value as Memory["kind"])}
                        >
                            {Object.entries(KINDS).map(([value, label]) => (
                                <option key={value} value={value}>
                                    {label}
                                </option>
                            ))}
                        </Select>
                        <Button type="submit" busy={add.isPending}>
                            Add
                        </Button>
                    </div>
                </form>
            )}
        </section>
    );
}

function Remove() {
    const repo = useStudioRepository();
    const router = useRouter();
    const [open, setOpen] = React.useState(false);
    const remove = useSend<void>(() => [`/repositories/${repo.id}`, { method: "DELETE" }], {
        invalidate: [["repositories"], ["overview"], ["tasks", "list"]],
        success: "Repository removed",
        onSuccess: () => router.push("/repositories"),
    });
    return (
        <section className="border-t pt-6">
            <h2 className="font-semibold">Remove repository</h2>
            <p className="mb-4 mt-1 text-muted">
                Deletes its index, conversations, analyses and tasks from Kontexa. GitHub is not changed.
            </p>
            <Button variant="danger" onClick={() => setOpen(true)}>
                Remove repository
            </Button>
            <ConfirmDialog
                open={open}
                onClose={() => setOpen(false)}
                title={`Remove ${repo.full_name}?`}
                action="Remove repository"
                busy={remove.isPending}
                onConfirm={() => remove.mutate()}
            >
                This cannot be undone. You can add the repository again later, without its history.
            </ConfirmDialog>
        </section>
    );
}

export function RepositorySettings() {
    const { can } = useSession();
    return (
        <div className="min-h-0 flex-1 overflow-y-auto">
            <div className="mx-auto max-w-2xl space-y-10 px-4 py-8 sm:px-8">
                <div>
                    <h1 className="mb-7 text-[1.65rem] font-semibold leading-tight tracking-tight">
                        Repository settings
                    </h1>
                    <GeneralForm />
                </div>
                <Index />
                <Memories />
                {can("admin") && <Remove />}
            </div>
        </div>
    );
}
