"use client";

import * as React from "react";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { getCurrentUserApi, getCsrfTokenApi, UserProfile } from "../lib/auth";
import { listWorkspacesApi, WorkspaceItem } from "../lib/workspaces";
import {
    listConnectorsApi,
    initConnectorOAuthApi,
    disconnectConnectorApi,
    listRemoteRepositoriesApi,
    linkRepositoriesApi,
    ConnectorSummary,
    DiscoveredRepository,
} from "../lib/connectors";
import { AppShell } from "@/components/app-shell";
import { Button, Badge, Skeleton, Modal } from "@/components/ui";

export default function ConnectorsPage() {
    const router = useRouter();
    const [user, setUser] = useState<UserProfile | null>(null);
    const [csrfToken, setCsrfToken] = useState<string>("");
    const [workspaces, setWorkspaces] = useState<WorkspaceItem[]>([]);
    const [selectedWorkspace, setSelectedWorkspace] =
        useState<WorkspaceItem | null>(null);

    const [connectors, setConnectors] = useState<ConnectorSummary[]>([]);
    const [loading, setLoading] = useState(true);
    const [actionLoading, setActionLoading] = useState(false);
    const [errorMsg, setErrorMsg] = useState<string | null>(null);
    const [successMsg, setSuccessMsg] = useState<string | null>(null);

    // Repo selection modal state
    const [isRepoModalOpen, setIsRepoModalOpen] = useState(false);
    const [remoteRepos, setRemoteRepos] = useState<DiscoveredRepository[]>([]);
    const [selectedRepoIds, setSelectedRepoIds] = useState<Set<string>>(
        new Set(),
    );
    const [reposLoading, setReposLoading] = useState(false);

    // Load user & workspaces
    useEffect(() => {
        let mounted = true;
        async function init() {
            try {
                const currentUser = await getCurrentUserApi();
                if (!currentUser) {
                    router.replace("/login");
                    return;
                }
                if (!mounted) return;
                setUser(currentUser);

                const [tokenRes, wsList] = await Promise.all([
                    getCsrfTokenApi(),
                    listWorkspacesApi(),
                ]);
                if (!mounted) return;
                setCsrfToken(tokenRes.csrf_token);
                setWorkspaces(wsList);
                if (wsList.length > 0) {
                    setSelectedWorkspace(wsList[0]);
                }
            } catch (err) {
                console.error("Init error:", err);
            } finally {
                if (mounted) setLoading(false);
            }
        }
        init();
        return () => {
            mounted = false;
        };
    }, [router]);

    // Load connectors for active workspace
    useEffect(() => {
        if (!selectedWorkspace) return;
        const wsId = selectedWorkspace.id;

        let mounted = true;
        async function fetchConnectors() {
            try {
                const list = await listConnectorsApi(wsId);
                if (mounted) setConnectors(list);
            } catch (err: unknown) {
                if (mounted)
                    setErrorMsg(
                        err instanceof Error
                            ? err.message
                            : "Failed to load connectors.",
                    );
            }
        }
        fetchConnectors();
        return () => {
            mounted = false;
        };
    }, [selectedWorkspace]);

    const handleConnect = async (provider: string) => {
        if (!selectedWorkspace) return;
        setActionLoading(true);
        setErrorMsg(null);
        try {
            const res = await initConnectorOAuthApi(
                selectedWorkspace.id,
                provider,
                csrfToken,
            );
            // In dev/mock mode or real redirect
            if (res.authorization_url.startsWith("http")) {
                window.location.assign(res.authorization_url);
            }
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error
                    ? err.message
                    : "OAuth initialization failed.",
            );
            setActionLoading(false);
        }
    };

    const handleDisconnect = async (provider: string) => {
        if (!selectedWorkspace) return;
        if (
            !confirm(
                `Are you sure you want to disconnect ${provider}? Tokens will be revoked.`,
            )
        )
            return;

        setActionLoading(true);
        setErrorMsg(null);
        try {
            await disconnectConnectorApi(
                selectedWorkspace.id,
                provider,
                csrfToken,
            );
            setSuccessMsg(`Successfully disconnected ${provider}.`);
            const updated = await listConnectorsApi(selectedWorkspace.id);
            setConnectors(updated);
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error ? err.message : "Failed to disconnect.",
            );
        } finally {
            setActionLoading(false);
        }
    };

    const handleOpenRepos = async (provider: string) => {
        if (!selectedWorkspace) return;
        setIsRepoModalOpen(true);
        setReposLoading(true);
        setErrorMsg(null);
        try {
            const repos = await listRemoteRepositoriesApi(
                selectedWorkspace.id,
                provider,
            );
            setRemoteRepos(repos);
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error
                    ? err.message
                    : "Failed to load repositories.",
            );
        } finally {
            setReposLoading(false);
        }
    };

    const toggleRepoSelection = (remoteId: string) => {
        const next = new Set(selectedRepoIds);
        if (next.has(remoteId)) {
            next.delete(remoteId);
        } else {
            next.add(remoteId);
        }
        setSelectedRepoIds(next);
    };

    const handleLinkSelected = async () => {
        if (!selectedWorkspace || selectedRepoIds.size === 0) return;
        setActionLoading(true);
        try {
            const toLink = remoteRepos.filter((r) =>
                selectedRepoIds.has(r.remote_id),
            );
            await linkRepositoriesApi(
                selectedWorkspace.id,
                "github",
                selectedWorkspace.id,
                toLink,
                csrfToken,
            );
            setSuccessMsg(`Linked ${toLink.length} repositories to project.`);
            setIsRepoModalOpen(false);
            setSelectedRepoIds(new Set());
        } catch (err: unknown) {
            setErrorMsg(
                err instanceof Error
                    ? err.message
                    : "Failed to link repositories.",
            );
        } finally {
            setActionLoading(false);
        }
    };

    if (loading || !user) {
        return (
            <div className="flex min-h-screen items-center justify-center bg-gray-50 dark:bg-gray-900">
                <Skeleton className="h-12 w-48" />
            </div>
        );
    }

    return (
        <AppShell
            user={user}
            workspaces={workspaces}
            currentWorkspace={selectedWorkspace}
            onSelectWorkspace={(ws) => setSelectedWorkspace(ws)}
            csrfToken={csrfToken}
            onOpenCreateWorkspace={() => {}}
        >
            <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6 lg:px-8">
                <div className="mb-6">
                    <h1 className="text-2xl font-bold tracking-tight text-gray-900 dark:text-white">
                        Connectors & Integrations
                    </h1>
                    <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
                        Connect engineering services with minimal scopes,
                        AES-GCM encrypted tokens, and automated audit logging.
                    </p>
                </div>

                {errorMsg && (
                    <div className="mb-6 rounded-md bg-red-50 p-4 text-sm text-red-700 dark:bg-red-900/30 dark:text-red-400">
                        {errorMsg}
                    </div>
                )}

                {successMsg && (
                    <div className="mb-6 rounded-md bg-green-50 p-4 text-sm text-green-700 dark:bg-green-900/30 dark:text-green-400">
                        {successMsg}
                    </div>
                )}

                <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
                    {connectors.map((c) => (
                        <div
                            key={c.provider}
                            className="flex flex-col justify-between rounded-xl border border-gray-200 bg-white p-6 shadow-sm dark:border-gray-800 dark:bg-gray-800"
                        >
                            <div>
                                <div className="flex items-center justify-between mb-4">
                                    <h3 className="text-lg font-semibold text-gray-900 dark:text-white">
                                        {c.name}
                                    </h3>
                                    {c.is_connected ? (
                                        <Badge variant="success">
                                            Connected
                                        </Badge>
                                    ) : (
                                        <Badge variant="default">
                                            Not Connected
                                        </Badge>
                                    )}
                                </div>

                                <p className="text-xs text-gray-500 dark:text-gray-400 mb-4">
                                    {c.provider === "github"
                                        ? "Read repositories, codebases, commits, and pull requests via safe OAuth or GitHub App."
                                        : "External productivity connector."}
                                </p>

                                <div className="mb-4">
                                    <span className="text-xs font-medium text-gray-700 dark:text-gray-300">
                                        Capabilities:
                                    </span>
                                    <div className="mt-1 flex flex-wrap gap-1.5">
                                        {c.capabilities.map((cap) => (
                                            <span
                                                key={cap}
                                                className="rounded bg-gray-100 px-2 py-0.5 font-mono text-[10px] text-gray-600 dark:bg-gray-700 dark:text-gray-300"
                                            >
                                                {cap}
                                            </span>
                                        ))}
                                    </div>
                                </div>
                            </div>

                            <div className="border-t border-gray-100 pt-4 dark:border-gray-700 flex items-center justify-between">
                                {c.is_connected ? (
                                    <div className="flex items-center gap-2">
                                        <Button
                                            size="sm"
                                            variant="secondary"
                                            onClick={() =>
                                                handleOpenRepos(c.provider)
                                            }
                                        >
                                            Repositories
                                        </Button>
                                        <Button
                                            size="sm"
                                            variant="danger"
                                            disabled={actionLoading}
                                            onClick={() =>
                                                handleDisconnect(c.provider)
                                            }
                                        >
                                            Disconnect
                                        </Button>
                                    </div>
                                ) : (
                                    <Button
                                        size="sm"
                                        variant="primary"
                                        disabled={actionLoading}
                                        onClick={() =>
                                            handleConnect(c.provider)
                                        }
                                    >
                                        Connect {c.name}
                                    </Button>
                                )}
                            </div>
                        </div>
                    ))}
                </div>

                {/* Repository selection modal */}
                <Modal
                    isOpen={isRepoModalOpen}
                    onClose={() => setIsRepoModalOpen(false)}
                    title="Select Repositories to Link"
                >
                    <div className="space-y-4">
                        <p className="text-xs text-gray-500 dark:text-gray-400">
                            Select discovered repositories to link with your
                            active project for automated code intelligence and
                            indexing.
                        </p>

                        {reposLoading ? (
                            <div className="py-8 text-center text-sm text-gray-500">
                                Loading remote repositories...
                            </div>
                        ) : remoteRepos.length === 0 ? (
                            <div className="py-8 text-center text-sm text-gray-500">
                                No repositories found.
                            </div>
                        ) : (
                            <div className="max-h-60 overflow-y-auto space-y-2 border border-gray-100 dark:border-gray-700 rounded-lg p-2">
                                {remoteRepos.map((r) => (
                                    <label
                                        key={r.remote_id}
                                        className="flex items-center justify-between p-2 rounded hover:bg-gray-50 dark:hover:bg-gray-700 cursor-pointer"
                                    >
                                        <div className="flex items-center gap-2">
                                            <input
                                                type="checkbox"
                                                checked={selectedRepoIds.has(
                                                    r.remote_id,
                                                )}
                                                onChange={() =>
                                                    toggleRepoSelection(
                                                        r.remote_id,
                                                    )
                                                }
                                                className="rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
                                            />
                                            <span className="text-sm font-medium text-gray-800 dark:text-gray-200">
                                                {r.full_name}
                                            </span>
                                        </div>
                                        {r.private && (
                                            <Badge variant="default">
                                                Private
                                            </Badge>
                                        )}
                                    </label>
                                ))}
                            </div>
                        )}

                        <div className="flex justify-end gap-2 pt-4 border-t border-gray-100 dark:border-gray-700">
                            <Button
                                size="sm"
                                variant="secondary"
                                onClick={() => setIsRepoModalOpen(false)}
                            >
                                Cancel
                            </Button>
                            <Button
                                size="sm"
                                variant="primary"
                                disabled={
                                    actionLoading || selectedRepoIds.size === 0
                                }
                                onClick={handleLinkSelected}
                            >
                                Link Selected ({selectedRepoIds.size})
                            </Button>
                        </div>
                    </div>
                </Modal>
            </div>
        </AppShell>
    );
}
