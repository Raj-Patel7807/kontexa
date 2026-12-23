"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Lock } from "lucide-react";
import { errorMessage } from "@/lib/api";
import { timeAgo } from "@/lib/format";
import { useGet, useGitHub, useSend } from "@/lib/queries";
import type { AvailableRepository, Repository } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input } from "@/components/ui/field";
import { ListSkeleton, Notice } from "@/components/ui/states";

/** "https://github.com/owner/name.git" and "owner/name" both become "owner/name". */
export function repositoryName(value: string): string {
    return value
        .trim()
        .replace(/^(https?:\/\/)?(www\.)?github\.com\//i, "")
        .replace(/\.git$|\/$/g, "")
        .split("/")
        .slice(0, 2)
        .join("/");
}

function Available({
    filter,
    busy,
    onPick,
}: {
    filter: string;
    busy: string | null;
    onPick: (name: string) => void;
}) {
    const [page, setPage] = React.useState(1);
    const available = useGet<AvailableRepository[]>(
        ["available", page],
        "/repositories/available",
        { query: { page }, staleTime: 60_000 },
    );
    if (available.error) return <Notice tone="bad">{errorMessage(available.error)}</Notice>;
    if (!available.data) return <ListSkeleton rows={5} className="rounded-md bg-transparent" />;
    const shown = available.data.filter((r) =>
        r.full_name.toLowerCase().includes(filter.toLowerCase()),
    );
    return (
        <>
            <ul className="max-h-80 divide-y overflow-y-auto rounded-md border">
                {shown.map((repo) => (
                    <li key={repo.full_name} className="flex items-center gap-3 px-3 py-2">
                        <span className="min-w-0 flex-1">
                            <span className="flex items-center gap-1.5">
                                <span className="truncate font-medium">{repo.full_name}</span>
                                {repo.private && <Lock size={12} aria-label="Private" />}
                            </span>
                            {repo.pushed_at && (
                                <span className="text-[13px] text-muted">
                                    Updated {timeAgo(repo.pushed_at)}
                                </span>
                            )}
                        </span>
                        <Button
                            size="sm"
                            disabled={repo.connected || busy !== null}
                            busy={busy === repo.full_name}
                            onClick={() => onPick(repo.full_name)}
                        >
                            {repo.connected ? "Added" : "Add"}
                        </Button>
                    </li>
                ))}
                {shown.length === 0 && (
                    <li className="px-3 py-5 text-center text-muted">
                        No repository on this page matches.
                    </li>
                )}
            </ul>
            <div className="mt-3 flex justify-between">
                <Button size="sm" disabled={page === 1} onClick={() => setPage(page - 1)}>
                    Newer
                </Button>
                <Button
                    size="sm"
                    disabled={available.data.length === 0}
                    onClick={() => setPage(page + 1)}
                >
                    Older
                </Button>
            </div>
        </>
    );
}

export function AddRepository({ open, onClose }: { open: boolean; onClose: () => void }) {
    const router = useRouter();
    const github = useGitHub();
    const [text, setText] = React.useState("");
    const connect = useSend<string, Repository>(
        (full_name) => ["/repositories", { method: "POST", body: { full_name } }],
        {
            invalidate: [["repositories"], ["overview"], ["available"]],
            onSuccess: (repo) => {
                onClose();
                router.push(`/repositories/${repo.id}`);
            },
        },
    );
    const name = repositoryName(text);
    const busy = connect.isPending ? connect.variables : null;
    return (
        <Dialog open={open} onClose={onClose} title="Add a repository" wide>
            <form
                className="flex items-end gap-2"
                onSubmit={(event) => {
                    event.preventDefault();
                    connect.mutate(name);
                }}
            >
                <div className="min-w-0 flex-1">
                    <Field label="Repository name or GitHub URL">
                        {(props) => (
                            <Input
                                {...props}
                                autoFocus
                                placeholder="owner/repository"
                                value={text}
                                onChange={(event) => setText(event.target.value)}
                            />
                        )}
                    </Field>
                </div>
                <Button
                    type="submit"
                    variant="primary"
                    disabled={!/^[\w.-]+\/[\w.-]+$/.test(name) || busy !== null}
                    busy={busy === name && busy !== ""}
                >
                    Add
                </Button>
            </form>
            <div className="mt-5">
                {github.data?.connected ? (
                    <Available filter={name} busy={busy} onPick={(n) => connect.mutate(n)} />
                ) : (
                    <p className="text-muted">
                        Any public repository works.{" "}
                        <Link
                            href="/settings?tab=github"
                            className="text-ink underline underline-offset-4"
                        >
                            Connect GitHub
                        </Link>{" "}
                        to choose from your own, including private ones.
                    </p>
                )}
            </div>
        </Dialog>
    );
}
