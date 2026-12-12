"use client";

import * as React from "react";
import { errorMessage } from "@/app/lib/api";
import { exportWorkspaceApi, purgeWorkspaceApi, updateWorkspaceApi } from "@/app/lib/workspaces";
import { MembersSection } from "@/components/settings/members-section";
import { Alert, Badge, Button, Card, Input, Modal, PageHeader, useToast } from "@/components/ui";
import { useWorkspace } from "@/components/workspace-provider";

function Section({
    id,
    title,
    description,
    danger = false,
    children,
}: {
    id: string;
    title: string;
    description?: string;
    danger?: boolean;
    children: React.ReactNode;
}) {
    return (
        <Card className={`p-5 md:p-6 ${danger ? "border-rose-500/20 bg-rose-500/[0.02]" : ""}`}>
            <section aria-labelledby={id} className="space-y-4">
                <div>
                    <h2 id={id} className={`text-base font-semibold ${danger ? "text-rose-200" : ""}`}>
                        {title}
                    </h2>
                    {description && <p className="mt-0.5 text-sm text-zinc-400">{description}</p>}
                </div>
                {children}
            </section>
        </Card>
    );
}

export default function SettingsPage() {
    const ws = useWorkspace();
    const notify = useToast();
    const workspace = ws.workspace;
    const isAdmin = ws.hasRole("admin");
    const isOwner = ws.hasRole("owner");
    const [name, setName] = React.useState(workspace?.name ?? "");
    const [saving, setSaving] = React.useState(false);
    const [message, setMessage] = React.useState<{ variant: "error" | "success"; text: string } | null>(null);
    const [projectName, setProjectName] = React.useState("");
    const [projectDesc, setProjectDesc] = React.useState("");
    const [creatingProject, setCreatingProject] = React.useState(false);
    const [exporting, setExporting] = React.useState(false);
    const [purgeOpen, setPurgeOpen] = React.useState(false);
    const [purgeConfirm, setPurgeConfirm] = React.useState("");
    const [purging, setPurging] = React.useState(false);

    if (!workspace) return null;

    const saveName = async (e: React.FormEvent) => {
        e.preventDefault();
        setSaving(true);
        setMessage(null);
        try {
            ws.renameWorkspace(await updateWorkspaceApi(workspace.id, { name: name.trim() }));
            notify("Workspace renamed.");
        } catch (err) {
            setMessage({ variant: "error", text: errorMessage(err) });
        } finally {
            setSaving(false);
        }
    };

    const createProject = async (e: React.FormEvent) => {
        e.preventDefault();
        setCreatingProject(true);
        setMessage(null);
        try {
            await ws.createProject(projectName.trim(), projectDesc.trim() || undefined);
            notify(`Project “${projectName.trim()}” created.`);
            setProjectName("");
            setProjectDesc("");
        } catch (err) {
            setMessage({ variant: "error", text: errorMessage(err) });
        } finally {
            setCreatingProject(false);
        }
    };

    const exportData = async () => {
        setExporting(true);
        setMessage(null);
        try {
            const data = await exportWorkspaceApi(workspace.id);
            const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
            const link = document.createElement("a");
            link.href = url;
            link.download = `kontexa-${workspace.slug}-export.json`;
            link.click();
            URL.revokeObjectURL(url);
            notify("Export downloaded.");
        } catch (err) {
            setMessage({ variant: "error", text: errorMessage(err) });
        } finally {
            setExporting(false);
        }
    };

    const purge = async () => {
        setPurging(true);
        try {
            await purgeWorkspaceApi(workspace.id);
            ws.reloadSession();
        } catch (err) {
            setMessage({ variant: "error", text: errorMessage(err) });
            setPurging(false);
            setPurgeOpen(false);
        }
    };

    return (
        <div className="mx-auto w-full max-w-3xl space-y-5 p-4 md:p-8">
            <PageHeader
                title="Settings"
                description={`Manage ${workspace.name}, its projects and members.`}
                actions={<Badge variant="info" className="capitalize">{workspace.current_user_role}</Badge>}
            />
            {message && (
                <Alert variant={message.variant} onDismiss={() => setMessage(null)}>
                    {message.text}
                </Alert>
            )}

            <Section id="ws-heading" title="Workspace">
                <form onSubmit={saveName} className="flex flex-wrap items-end gap-2">
                    <div className="min-w-0 flex-1">
                        <Input label="Name" id="ws-name" required maxLength={100} value={name} disabled={!isAdmin} onChange={(e) => setName(e.target.value)} />
                    </div>
                    <Button type="submit" size="sm" isLoading={saving} disabled={!isAdmin || !name.trim() || name.trim() === workspace.name}>
                        Save
                    </Button>
                </form>
                <p className="text-xs text-zinc-500">
                    Slug: {workspace.slug}
                    {!isAdmin && " · Only admins can rename the workspace."}
                </p>
            </Section>

            <Section id="projects-heading" title="Projects" description="Projects group documents, repositories, tasks and tools.">
                {ws.projects.length === 0 ? (
                    <p className="text-sm text-zinc-500">No projects yet.</p>
                ) : (
                    <ul className="divide-y divide-white/[0.06] overflow-hidden rounded-lg border border-white/[0.07]">
                        {ws.projects.map((p) => (
                            <li key={p.id} className="flex items-center justify-between gap-2 p-3 transition-colors hover:bg-white/[0.02]">
                                <div className="min-w-0">
                                    <p className="truncate text-sm">{p.name}</p>
                                    {p.description && <p className="truncate text-xs text-zinc-500">{p.description}</p>}
                                </div>
                                {ws.project?.id === p.id ? (
                                    <Badge variant="success">Current</Badge>
                                ) : (
                                    <Button variant="ghost" size="sm" onClick={() => ws.selectProject(p.id)}>
                                        Switch to
                                    </Button>
                                )}
                            </li>
                        ))}
                    </ul>
                )}
                {ws.hasRole("member") && (
                    <form onSubmit={createProject} className="grid gap-2 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
                        <Input label="New project" id="project-name" required maxLength={100} value={projectName} onChange={(e) => setProjectName(e.target.value)} />
                        <Input label="Description (optional)" id="project-desc" maxLength={500} value={projectDesc} onChange={(e) => setProjectDesc(e.target.value)} />
                        <Button type="submit" size="sm" isLoading={creatingProject} disabled={!projectName.trim()}>
                            Create
                        </Button>
                    </form>
                )}
            </Section>

            <Card className="p-5 md:p-6">
                <MembersSection workspaceId={workspace.id} currentUserId={ws.user.id} isAdmin={isAdmin} isOwner={isOwner} onLeft={ws.reloadSession} />
            </Card>

            <Section id="account-heading" title="Account">
                <dl className="grid grid-cols-[6rem_1fr] gap-y-1 text-sm">
                    <dt className="text-zinc-500">Name</dt>
                    <dd>{ws.user.name || "—"}</dd>
                    <dt className="text-zinc-500">Email</dt>
                    <dd className="break-all">{ws.user.email}</dd>
                </dl>
                <Button variant="outline" size="sm" onClick={() => void ws.signOut()}>
                    Sign out
                </Button>
            </Section>

            <Section id="data-heading" title="Data" description="Exports contain workspace metadata, projects, repositories and the audit log. They never include tokens or secrets.">
                <Button variant="outline" size="sm" onClick={exportData} isLoading={exporting} disabled={!isAdmin} title={isAdmin ? undefined : "Only admins can export"}>
                    Export workspace data
                </Button>
            </Section>

            <Section
                id="danger-heading"
                title="Danger zone"
                description="Deleting the workspace removes its projects and repositories, wipes connector tokens and revokes every member's access."
                danger
            >
                <Button variant="danger" size="sm" onClick={() => setPurgeOpen(true)} disabled={!isOwner} title={isOwner ? undefined : "Only owners can delete the workspace"}>
                    Delete workspace
                </Button>
            </Section>

            <Modal
                isOpen={purgeOpen}
                onClose={() => !purging && setPurgeOpen(false)}
                title="Delete this workspace?"
                description="Projects and repositories are removed, connector tokens are wiped, and members lose access. This cannot be undone from the app."
            >
                <form
                    className="space-y-4"
                    onSubmit={(e) => {
                        e.preventDefault();
                        void purge();
                    }}
                >
                    <Input label={`Type “${workspace.name}” to confirm`} id="purge-confirm" value={purgeConfirm} onChange={(e) => setPurgeConfirm(e.target.value)} autoComplete="off" />
                    <div className="flex justify-end gap-2">
                        <Button type="button" variant="ghost" size="sm" onClick={() => setPurgeOpen(false)} disabled={purging}>
                            Cancel
                        </Button>
                        <Button type="submit" variant="danger" size="sm" isLoading={purging} disabled={purgeConfirm !== workspace.name}>
                            Delete workspace
                        </Button>
                    </div>
                </form>
            </Modal>
        </div>
    );
}
