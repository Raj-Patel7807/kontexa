"use client";

import * as React from "react";
import { ApiError, errorMessage } from "@/app/lib/api";
import {
    CONNECTOR_WORKSPACE_KEY,
    ConnectorSummary,
    disconnectConnectorApi,
    initConnectorOAuthApi,
} from "@/app/lib/connectors";
import { queries } from "@/app/lib/queries";
import { useQuery } from "@/app/lib/use-query";
import { RepositoriesPanel } from "@/components/connections/repositories-panel";
import { Alert, Badge, Button, ConfirmDialog, GitHubIcon, LayersIcon, LockIcon, PageHeader, PlugIcon, Skeleton, useToast } from "@/components/ui";
import { useWorkspace } from "@/components/workspace-provider";

const ICONS: Record<string, React.ReactNode> = {
    github: <GitHubIcon className="h-5 w-5" />,
    linear: <LayersIcon className="h-5 w-5" />,
};

const DESCRIPTIONS: Record<string, string> = {
    github: "Index repositories, search code and open draft pull requests.",
    linear: "Bring issues into the context graph for cross-source answers.",
};

function connectError(err: unknown, name: string): string {
    if (err instanceof ApiError && err.code === "CONNECTOR_NOT_CONFIGURED") {
        return `${name} is not configured on this server. An administrator must set its OAuth client id and secret.`;
    }
    return errorMessage(err);
}

export default function ConnectionsPage() {
    const { workspace, project, hasRole } = useWorkspace();
    const notify = useToast();
    const isAdmin = hasRole("admin");
    const canWrite = hasRole("member");
    const workspaceId = workspace?.id;
    const connectorsQuery = useQuery(workspaceId ? queries.connectors(workspaceId) : null);
    const connectors = connectorsQuery.data ?? (connectorsQuery.error ? [] : null);
    const error = connectorsQuery.error ? errorMessage(connectorsQuery.error) : null;
    const [cardError, setCardError] = React.useState<{ provider: string; text: string } | null>(null);
    const [pending, setPending] = React.useState<string | null>(null);
    const [disconnecting, setDisconnecting] = React.useState<ConnectorSummary | null>(null);
    const load = connectorsQuery.refetch;

    if (!workspaceId) return null;

    const connect = async (c: ConnectorSummary) => {
        setPending(c.provider);
        setCardError(null);
        try {
            const { authorization_url } = await initConnectorOAuthApi(workspaceId, c.provider);
            sessionStorage.setItem(CONNECTOR_WORKSPACE_KEY, workspaceId);
            window.location.assign(authorization_url);
        } catch (err) {
            setCardError({ provider: c.provider, text: connectError(err, c.name) });
            setPending(null);
        }
    };

    const disconnect = async () => {
        if (!disconnecting) return;
        try {
            await disconnectConnectorApi(workspaceId, disconnecting.provider);
            await load();
            notify(`${disconnecting.name} disconnected.`);
        } catch (err) {
            setCardError({ provider: disconnecting.provider, text: errorMessage(err) });
        } finally {
            setDisconnecting(null);
        }
    };

    const github = connectors?.find((c) => c.provider === "github");

    return (
        <div className="mx-auto w-full max-w-4xl space-y-8 p-4 md:p-8">
            <PageHeader title="Connections" description={`Connect the tools ${workspace?.name ?? "your workspace"} works in.`} />
            <p className="-mt-4 flex items-center gap-2 text-xs text-zinc-500">
                <LockIcon className="h-3.5 w-3.5" />
                Tokens are stored encrypted on the server and never sent to the browser.
            </p>

            {error && <Alert onRetry={() => void load()}>{error}</Alert>}

            <section aria-label="Integrations" className="grid gap-3 sm:grid-cols-2">
                {connectors === null
                    ? [0, 1].map((i) => <Skeleton key={i} className="h-44 w-full rounded-xl" />)
                    : connectors.map((c) => (
                          <article
                              key={c.provider}
                              className="flex flex-col rounded-xl border border-white/[0.07] bg-surface/80 p-5 shadow-card transition-colors hover:border-white/15 animate-slide-up"
                          >
                              <div className="flex items-center justify-between gap-3">
                                  <div className="flex items-center gap-3">
                                      <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-white/10 bg-white/[0.04] text-zinc-100">
                                          {ICONS[c.provider] ?? <PlugIcon className="h-5 w-5" />}
                                      </span>
                                      <h2 className="text-sm font-semibold">{c.name}</h2>
                                  </div>
                                  <Badge variant={c.is_connected ? "success" : "default"}>
                                      <span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${c.is_connected ? "bg-emerald-400" : "bg-zinc-500"}`} />
                                      {c.is_connected ? "Connected" : "Not connected"}
                                  </Badge>
                              </div>
                              <p className="mt-3 flex-1 text-sm text-zinc-400">{DESCRIPTIONS[c.provider] ?? c.capabilities.join(", ")}</p>
                              {c.is_connected && (
                                  <p className="mt-2 text-xs text-zinc-500">
                                      {c.metadata.account_login ? `As ${c.metadata.account_login}` : "Connected"}
                                      {c.created_at ? ` · since ${new Date(c.created_at).toLocaleDateString()}` : ""}
                                  </p>
                              )}
                              {cardError?.provider === c.provider && (
                                  <Alert className="mt-3" onDismiss={() => setCardError(null)}>
                                      {cardError.text}
                                  </Alert>
                              )}
                              <div className="mt-4">
                                  {c.is_connected ? (
                                      <Button variant="outline" size="sm" disabled={!isAdmin} title={isAdmin ? undefined : "Only workspace admins can disconnect"} onClick={() => setDisconnecting(c)}>
                                          Disconnect
                                      </Button>
                                  ) : (
                                      <Button size="sm" isLoading={pending === c.provider} disabled={!isAdmin} title={isAdmin ? undefined : "Only workspace admins can connect integrations"} onClick={() => void connect(c)}>
                                          Connect {c.name}
                                      </Button>
                                  )}
                                  {!isAdmin && <p className="mt-1.5 text-xs text-zinc-500">Ask a workspace admin to manage this connection.</p>}
                              </div>
                          </article>
                      ))}
            </section>

            {github?.is_connected &&
                (project ? (
                    <RepositoriesPanel workspaceId={workspaceId} projectId={project.id} projectName={project.name} canWrite={canWrite} />
                ) : (
                    <p className="text-sm text-zinc-400">Create a project to link GitHub repositories.</p>
                ))}

            <ConfirmDialog
                isOpen={disconnecting !== null}
                title={`Disconnect ${disconnecting?.name ?? ""}?`}
                description="Kontexa revokes the token with the provider and removes the connection. Linked repositories and indexed content stay until you remove them; syncing stops until you reconnect."
                confirmLabel="Disconnect"
                onConfirm={disconnect}
                onClose={() => setDisconnecting(null)}
            />
        </div>
    );
}
