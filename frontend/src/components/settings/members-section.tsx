"use client";

import * as React from "react";
import { errorMessage } from "@/app/lib/api";
import {
    WorkspaceMember,
    addMemberApi,
    removeMemberApi,
    updateMemberRoleApi,
} from "@/app/lib/workspaces";
import { queries } from "@/app/lib/queries";
import { useQuery } from "@/app/lib/use-query";
import { Alert, Button, ConfirmDialog, Skeleton } from "@/components/ui";

const ROLES = ["viewer", "member", "admin", "owner"] as const;
const ROLE_HELP = "Viewers read; members chat, add documents and run tools; admins manage members and connections; owners can delete the workspace.";

const fieldClass =
    "h-9 rounded-lg border border-white/[0.08] bg-zinc-900/70 px-2.5 text-sm transition-colors hover:border-white/15 focus:border-indigo-500/80 focus:outline-none";

export function MembersSection({
    workspaceId,
    currentUserId,
    isAdmin,
    isOwner,
    onLeft,
}: {
    workspaceId: string;
    currentUserId: string;
    isAdmin: boolean;
    isOwner: boolean;
    onLeft: () => void;
}) {
    const membersQuery = useQuery(queries.members(workspaceId));
    const members = membersQuery.data ?? (membersQuery.error ? [] : null);
    const [error, setError] = React.useState<string | null>(null);
    const loadError = membersQuery.error ? errorMessage(membersQuery.error) : null;
    const [email, setEmail] = React.useState("");
    const [role, setRole] = React.useState("member");
    const [adding, setAdding] = React.useState(false);
    const [removing, setRemoving] = React.useState<WorkspaceMember | null>(null);

    const { refetch } = membersQuery;
    const load = React.useCallback(async () => {
        await refetch();
    }, [refetch]);

    const assignable = ROLES.filter((r) => r !== "owner" || isOwner);

    const add = async (e: React.FormEvent) => {
        e.preventDefault();
        setAdding(true);
        setError(null);
        try {
            await addMemberApi(workspaceId, email.trim(), role);
            setEmail("");
            await load();
        } catch (err) {
            setError(errorMessage(err));
        } finally {
            setAdding(false);
        }
    };

    const changeRole = async (member: WorkspaceMember, next: string) => {
        setError(null);
        try {
            await updateMemberRoleApi(workspaceId, member.user_id, next);
            await load();
        } catch (err) {
            setError(errorMessage(err));
        }
    };

    const remove = async () => {
        if (!removing) return;
        try {
            await removeMemberApi(workspaceId, removing.user_id);
            if (removing.user_id === currentUserId) {
                onLeft();
                return;
            }
            await load();
        } catch (err) {
            setError(errorMessage(err));
        } finally {
            setRemoving(null);
        }
    };

    return (
        <section aria-labelledby="members-heading" className="space-y-3">
            <div>
                <h2 id="members-heading" className="text-base font-semibold">
                    Members
                </h2>
                <p className="text-sm text-zinc-400">{ROLE_HELP}</p>
            </div>
            {loadError && <Alert onRetry={() => void load()}>{loadError}</Alert>}
            {error && <Alert onDismiss={() => setError(null)}>{error}</Alert>}
            {members === null ? (
                <Skeleton className="h-20 w-full" />
            ) : (
                <ul className="divide-y divide-white/[0.06] overflow-hidden rounded-lg border border-white/[0.07]">
                    {members.map((m) => {
                        const isSelf = m.user_id === currentUserId;
                        const editable = isAdmin && !isSelf && (m.role !== "owner" || isOwner);
                        return (
                            <li key={m.user_id} className="flex flex-wrap items-center justify-between gap-2 p-3 transition-colors hover:bg-white/[0.02]">
                                <div className="flex min-w-0 items-center gap-3">
                                    <span
                                        aria-hidden="true"
                                        className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-zinc-600 to-zinc-800 text-xs font-semibold text-white ring-1 ring-white/10"
                                    >
                                        {(m.name?.[0] || m.email[0] || "?").toUpperCase()}
                                    </span>
                                    <div className="min-w-0">
                                    <p className="truncate text-sm">
                                        {m.name || m.email} {isSelf && <span className="text-xs text-zinc-500">(you)</span>}
                                    </p>
                                    <p className="truncate text-xs text-zinc-500">{m.email}</p>
                                    </div>
                                </div>
                                <div className="flex items-center gap-2">
                                    <label className="sr-only" htmlFor={`role-${m.user_id}`}>
                                        Role for {m.email}
                                    </label>
                                    <select
                                        id={`role-${m.user_id}`}
                                        className={fieldClass}
                                        value={m.role}
                                        disabled={!editable}
                                        onChange={(e) => void changeRole(m, e.target.value)}
                                    >
                                        {(editable ? assignable : ROLES).map((r) => (
                                            <option key={r} value={r}>
                                                {r}
                                            </option>
                                        ))}
                                    </select>
                                    {(editable || isSelf) && (
                                        <Button variant="ghost" size="sm" onClick={() => setRemoving(m)}>
                                            {isSelf ? "Leave" : "Remove"}
                                        </Button>
                                    )}
                                </div>
                            </li>
                        );
                    })}
                </ul>
            )}
            {isAdmin ? (
                <form onSubmit={add} className="flex flex-wrap items-end gap-2">
                    <div className="min-w-0 flex-1">
                        <label htmlFor="member-email" className="mb-1 block text-xs text-zinc-400">
                            Add an existing Kontexa user by email
                        </label>
                        <input id="member-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className={`${fieldClass} w-full`} />
                    </div>
                    <div>
                        <label htmlFor="member-role" className="mb-1 block text-xs text-zinc-400">
                            Role
                        </label>
                        <select id="member-role" className={fieldClass} value={role} onChange={(e) => setRole(e.target.value)}>
                            {assignable.map((r) => (
                                <option key={r} value={r}>
                                    {r}
                                </option>
                            ))}
                        </select>
                    </div>
                    <Button type="submit" size="sm" isLoading={adding} disabled={!email.trim()}>
                        Add
                    </Button>
                </form>
            ) : (
                <p className="text-xs text-zinc-500">Only admins can add members or change roles.</p>
            )}
            <ConfirmDialog
                isOpen={removing !== null}
                title={removing?.user_id === currentUserId ? "Leave this workspace?" : `Remove ${removing?.email}?`}
                description={
                    removing?.user_id === currentUserId
                        ? "You will lose access until an admin adds you again."
                        : "They will lose access to this workspace immediately."
                }
                confirmLabel={removing?.user_id === currentUserId ? "Leave" : "Remove"}
                onConfirm={remove}
                onClose={() => setRemoving(null)}
            />
        </section>
    );
}
