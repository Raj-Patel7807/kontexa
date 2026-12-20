"use client";

import * as React from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { errorMessage } from "@/lib/api";
import { timeAgo } from "@/lib/format";
import { leaveToConnect } from "@/lib/github-connect";
import { useAIStatus, useGet, useGitHub, useSend } from "@/lib/queries";
import { useSession } from "@/lib/session";
import type { Member, Role, UsageRow } from "@/lib/types";
import { GitHubIcon } from "@/components/github-icon";
import { PageHeader } from "@/components/page-header";
import { Button, IconButton } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Field, Input, Select } from "@/components/ui/field";
import { Badge, ErrorState, Notice, Skeleton, Tabs } from "@/components/ui/states";

const ROLES: { value: Role; label: string }[] = [
    { value: "viewer", label: "Viewer: read only" },
    { value: "member", label: "Member: chat, analyse, create tasks" },
    { value: "admin", label: "Admin: approve, publish, manage" },
    { value: "owner", label: "Owner: everything" },
];

function GeneralTab() {
    const { workspace, can } = useSession();
    const client = useQueryClient();
    const router = useRouter();
    const [name, setName] = React.useState(workspace.name);
    const [deleting, setDeleting] = React.useState(false);
    const refresh = () => client.invalidateQueries({ queryKey: ["me"] });
    const rename = useSend<void>(() => ["", { method: "PATCH", body: { name: name.trim() } }], {
        success: "Workspace renamed",
        onSuccess: () => void refresh(),
    });
    const remove = useSend<void>(() => ["", { method: "DELETE" }], {
        success: "Workspace deleted",
        onSuccess: () => {
            void refresh();
            router.push("/dashboard");
        },
    });
    return (
        <div className="max-w-lg space-y-10">
            <form
                className="flex items-end gap-2"
                onSubmit={(event) => {
                    event.preventDefault();
                    rename.mutate();
                }}
            >
                <div className="flex-1">
                    <Field label="Workspace name">
                        {(props) => (
                            <Input
                                {...props}
                                value={name}
                                minLength={2}
                                maxLength={100}
                                required
                                disabled={!can("admin")}
                                onChange={(event) => setName(event.target.value)}
                            />
                        )}
                    </Field>
                </div>
                {can("admin") && (
                    <Button
                        type="submit"
                        busy={rename.isPending}
                        disabled={name.trim() === workspace.name}
                    >
                        Rename
                    </Button>
                )}
            </form>
            {can("owner") && (
                <section className="border-t pt-6">
                    <h2 className="font-semibold">Delete workspace</h2>
                    <p className="mb-4 mt-1 text-muted">
                        Removes its repositories, conversations, analyses and tasks from Kontexa. GitHub
                        is not changed.
                    </p>
                    <Button variant="danger" onClick={() => setDeleting(true)}>
                        Delete workspace
                    </Button>
                    <ConfirmDialog
                        open={deleting}
                        onClose={() => setDeleting(false)}
                        title={`Delete ${workspace.name}?`}
                        action="Delete workspace"
                        busy={remove.isPending}
                        onConfirm={() => remove.mutate()}
                    >
                        Everything in it is deleted for all members. This cannot be undone.
                    </ConfirmDialog>
                </section>
            )}
        </div>
    );
}

function MembersTab() {
    const { user, can } = useSession();
    const members = useGet<Member[]>(["members"], "/members");
    const options = { invalidate: [["members"]] };
    const [email, setEmail] = React.useState("");
    const [role, setRole] = React.useState<Role>("member");
    const [removing, setRemoving] = React.useState<Member | null>(null);
    const add = useSend<void>(
        () => ["/members", { method: "POST", body: { email: email.trim(), role } }],
        { ...options, success: "Member added", onSuccess: () => setEmail("") },
    );
    const change = useSend<{ id: string; role: string }>(
        (v) => [`/members/${v.id}`, { method: "PATCH", body: { role: v.role } }],
        { ...options, success: "Role changed" },
    );
    const remove = useSend<string>((id) => [`/members/${id}`, { method: "DELETE" }], {
        ...options,
        success: "Member removed",
        onSuccess: () => setRemoving(null),
    });
    // Only owners can hand out or take away ownership.
    const roles = ROLES.filter((r) => r.value !== "owner" || can("owner"));
    if (members.error) return <ErrorState error={members.error} />;
    if (!members.data) return <Skeleton rows={4} />;
    return (
        <div className="max-w-3xl space-y-8">
            {can("admin") && (
                <form
                    className="flex flex-wrap items-end gap-2"
                    onSubmit={(event) => {
                        event.preventDefault();
                        add.mutate();
                    }}
                >
                    <div className="min-w-52 flex-1">
                        <Field label="Add a person by email">
                            {(props) => (
                                <Input
                                    {...props}
                                    type="email"
                                    required
                                    placeholder="They need a Kontexa account"
                                    value={email}
                                    onChange={(event) => setEmail(event.target.value)}
                                />
                            )}
                        </Field>
                    </div>
                    <Select
                        aria-label="Role"
                        className="w-auto"
                        value={role}
                        onChange={(event) => setRole(event.target.value as Role)}
                    >
                        {roles.map((r) => (
                            <option key={r.value} value={r.value}>
                                {r.label}
                            </option>
                        ))}
                    </Select>
                    <Button type="submit" variant="primary" busy={add.isPending}>
                        Add
                    </Button>
                </form>
            )}
            <ul className="divide-y rounded-lg border bg-surface">
                {members.data.map((member) => {
                    const editable =
                        can("admin") &&
                        member.user_id !== user.id &&
                        (member.role !== "owner" || can("owner"));
                    return (
                        <li
                            key={member.user_id}
                            className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3"
                        >
                            <span className="min-w-0 flex-1 basis-48">
                                <span className="block truncate font-medium">
                                    {member.name || member.email}
                                    {member.user_id === user.id && " (you)"}
                                </span>
                                <span className="block truncate text-[13px] text-muted">
                                    {member.email}
                                </span>
                            </span>
                            {editable ? (
                                <>
                                    <Select
                                        aria-label={`Role of ${member.email}`}
                                        className="h-8 w-auto"
                                        value={member.role}
                                        disabled={change.isPending}
                                        onChange={(event) =>
                                            change.mutate({ id: member.user_id, role: event.target.value })
                                        }
                                    >
                                        {roles.map((r) => (
                                            <option key={r.value} value={r.value}>
                                                {r.label.split(":")[0]}
                                            </option>
                                        ))}
                                    </Select>
                                    <IconButton
                                        label={`Remove ${member.email}`}
                                        onClick={() => setRemoving(member)}
                                    >
                                        <Trash2 size={15} />
                                    </IconButton>
                                </>
                            ) : (
                                <span className="capitalize text-muted">{member.role}</span>
                            )}
                        </li>
                    );
                })}
            </ul>
            <ConfirmDialog
                open={removing !== null}
                onClose={() => setRemoving(null)}
                title="Remove this member?"
                action="Remove member"
                busy={remove.isPending}
                onConfirm={() => removing && remove.mutate(removing.user_id)}
            >
                {removing?.email} loses access to this workspace.
            </ConfirmDialog>
        </div>
    );
}

function GitHubTab() {
    const { can, workspace } = useSession();
    const github = useGitHub();
    const [confirming, setConfirming] = React.useState(false);
    const connect = useSend<void, { url: string }>(() => ["/github/authorize", { method: "POST" }], {
        onSuccess: ({ url }) => leaveToConnect(workspace.workspace_id, url),
    });
    const disconnect = useSend<void>(() => ["/github", { method: "DELETE" }], {
        invalidate: [["github"], ["available"]],
        success: "GitHub disconnected",
        onSuccess: () => setConfirming(false),
    });
    if (github.error) return <ErrorState error={github.error} />;
    if (!github.data) return <Skeleton rows={3} />;
    const { configured, connected, account, connected_at } = github.data;
    return (
        <div className="max-w-xl">
            {connected ? (
                <div className="rounded-lg border bg-surface p-5">
                    <div className="flex flex-wrap items-center gap-3">
                        <GitHubIcon size={24} />
                        <div className="min-w-0 flex-1">
                            <p className="font-medium">Connected as {account}</p>
                            {connected_at && (
                                <p className="text-[13px] text-muted">Since {timeAgo(connected_at)}</p>
                            )}
                        </div>
                        {can("admin") && (
                            <Button variant="danger" onClick={() => setConfirming(true)}>
                                Disconnect
                            </Button>
                        )}
                    </div>
                    <p className="mt-4 text-muted">
                        Everyone in this workspace works through this account. Reviews and pull
                        requests are published in its name, only after an admin approves them.
                    </p>
                </div>
            ) : (
                <>
                    <p className="mb-5 text-muted">
                        Connect an account to add private repositories, read issues and pull requests,
                        and publish reviews and pull requests you approve. The access token is stored
                        encrypted.
                    </p>
                    {!configured ? (
                        <Notice tone="warn">
                            This server has no GitHub OAuth app yet. Set GITHUB_CLIENT_ID and
                            GITHUB_CLIENT_SECRET on the server. Public repositories work without it.
                        </Notice>
                    ) : can("admin") ? (
                        <Button
                            variant="primary"
                            busy={connect.isPending || connect.isSuccess}
                            onClick={() => connect.mutate()}
                        >
                            <GitHubIcon /> Connect GitHub
                        </Button>
                    ) : (
                        <Notice>An admin of this workspace can connect GitHub.</Notice>
                    )}
                </>
            )}
            <ConfirmDialog
                open={confirming}
                onClose={() => setConfirming(false)}
                title="Disconnect GitHub?"
                action="Disconnect"
                busy={disconnect.isPending}
                onConfirm={() => disconnect.mutate()}
            >
                The token is deleted and revoked. Private repositories stop syncing and nothing can be
                published until you connect again.
            </ConfirmDialog>
        </div>
    );
}

const PURPOSES: Record<string, string> = {
    chat: "Chat",
    search: "Search",
    index: "Search index",
    analysis: "Explain, bugs, tests and reviews",
    task: "Tasks",
};

function UsageTab() {
    const status = useAIStatus();
    const [days, setDays] = React.useState(30);
    const usage = useGet<UsageRow[]>(["usage", days], "/usage", { query: { days } });
    if (usage.error) return <Notice tone="bad">{errorMessage(usage.error)}</Notice>;
    const total = usage.data?.reduce((sum, row) => sum + row.cost_usd, 0) ?? 0;
    const money = (value: number) => `$${value.toFixed(value < 1 ? 4 : 2)}`;
    return (
        <div className="space-y-6">
            {status.data && (
                <dl className="grid max-w-2xl gap-x-8 gap-y-3 sm:grid-cols-2">
                    {[
                        ["Answers", status.data.demo ? "No provider configured" : status.data.chat_model],
                        ["Search index", status.data.demo ? "Text and symbols only" : status.data.embedding_model],
                        [
                            "Tests",
                            status.data.sandbox ? "Run in a Docker sandbox" : "Not run: no sandbox configured",
                        ],
                    ].map(([label, value]) => (
                        <div key={label} className="flex gap-3">
                            <dt className="w-24 shrink-0 text-muted">{label}</dt>
                            <dd>{value}</dd>
                        </div>
                    ))}
                </dl>
            )}
            <div className="flex items-center justify-between">
                <p>
                    {usage.data && <span className="font-medium">{money(total)}</span>}{" "}
                    <span className="text-muted">estimated cost</span>
                </p>
                <Select
                    aria-label="Period"
                    className="w-auto"
                    value={days}
                    onChange={(event) => setDays(Number(event.target.value))}
                >
                    <option value={7}>Last 7 days</option>
                    <option value={30}>Last 30 days</option>
                    <option value={90}>Last 90 days</option>
                </Select>
            </div>
            {!usage.data ? (
                <Skeleton rows={4} />
            ) : usage.data.length === 0 ? (
                <p className="text-muted">No model was used in this period.</p>
            ) : (
                <div className="overflow-x-auto rounded-lg border bg-surface">
                    <table className="w-full whitespace-nowrap text-left">
                        <thead className="border-b text-[13px] text-muted">
                            <tr>
                                <th className="px-4 py-2 font-medium">Used for</th>
                                <th className="px-4 py-2 font-medium">Model</th>
                                <th className="px-4 py-2 text-right font-medium">Requests</th>
                                <th className="px-4 py-2 text-right font-medium">Tokens in</th>
                                <th className="px-4 py-2 text-right font-medium">Tokens out</th>
                                <th className="px-4 py-2 text-right font-medium">Cost</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y tabular-nums">
                            {usage.data.map((row) => (
                                <tr key={`${row.purpose}:${row.model}`}>
                                    <td className="px-4 py-2">{PURPOSES[row.purpose] ?? row.purpose}</td>
                                    <td className="px-4 py-2 text-muted">{row.model}</td>
                                    <td className="px-4 py-2 text-right">{row.requests.toLocaleString("en")}</td>
                                    <td className="px-4 py-2 text-right">
                                        {row.prompt_tokens.toLocaleString("en")}
                                    </td>
                                    <td className="px-4 py-2 text-right">
                                        {row.completion_tokens.toLocaleString("en")}
                                    </td>
                                    <td className="px-4 py-2 text-right">{money(row.cost_usd)}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}
        </div>
    );
}

const TABS = {
    general: { label: "General", view: GeneralTab },
    members: { label: "Members", view: MembersTab },
    github: { label: "GitHub", view: GitHubTab },
    usage: { label: "AI usage", view: UsageTab },
};
type Tab = keyof typeof TABS;

export function WorkspaceSettings() {
    const { workspace } = useSession();
    const router = useRouter();
    const requested = useSearchParams().get("tab") ?? "";
    const tab: Tab = requested in TABS ? (requested as Tab) : "general";
    const View = TABS[tab].view;
    return (
        <>
            <PageHeader
                title="Settings"
                description={
                    <>
                        {workspace.name} <Badge>You are {workspace.role === "admin" || workspace.role === "owner" ? "an" : "a"} {workspace.role}</Badge>
                    </>
                }
            />
            <Tabs
                label="Settings sections"
                value={tab}
                onChange={(value) => router.replace(`/settings?tab=${value}`)}
                tabs={(Object.keys(TABS) as Tab[]).map((value) => ({ value, label: TABS[value].label }))}
            />
            <div className="mt-7">
                <View key={workspace.workspace_id} />
            </div>
        </>
    );
}
