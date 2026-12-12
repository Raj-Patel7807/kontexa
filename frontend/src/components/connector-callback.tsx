"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { ApiError } from "@/app/lib/api";
import { getCsrfTokenApi } from "@/app/lib/auth";
import { CONNECTOR_WORKSPACE_KEY, completeConnectorOAuthApi } from "@/app/lib/connectors";
import { describeError, type FriendlyError } from "@/app/lib/errors";
import { AuthCallback } from "@/components/auth/auth-callback";
import { GitHubIcon, LayersIcon } from "@/components/ui";

const ICONS: Record<string, React.ReactNode> = {
    github: <GitHubIcon />,
    linear: <LayersIcon className="text-indigo-300" />,
};

/** Finishes a connector OAuth redirect by handing code + state to the backend. */
export function ConnectorCallback({ provider, label }: { provider: string; label: string }) {
    const router = useRouter();

    const exchange = React.useCallback(
        async (code: string, state: string) => {
            const workspaceId = sessionStorage.getItem(CONNECTOR_WORKSPACE_KEY);
            sessionStorage.removeItem(CONNECTOR_WORKSPACE_KEY);
            if (!workspaceId) {
                throw new ConnectionExpired();
            }
            const { csrf_token } = await getCsrfTokenApi();
            await completeConnectorOAuthApi(workspaceId, provider, code, state, csrf_token);
        },
        [provider]
    );
    const onDone = React.useCallback(() => router.replace("/connectors"), [router]);
    const describeFailure = React.useCallback(
        (err: unknown): FriendlyError => {
            if (err instanceof ConnectionExpired || (err instanceof ApiError && err.status === 401)) {
                return {
                    title: "This connection link has expired",
                    message: `Kontexa couldn't match this redirect to a ${label} connection you started.`,
                    hint: "Go back to Connections and connect again from there.",
                    requestId: err instanceof ApiError ? err.requestId : undefined,
                };
            }
            return describeError(err, `Couldn't connect ${label}`);
        },
        [label]
    );

    return (
        <AuthCallback
            providerName={label}
            providerIcon={ICONS[provider]}
            steps={[`Approved in ${label}`, "Storing the connection securely", "Back to Connections"]}
            workingTitle={`Connecting ${label}`}
            doneTitle={`${label} connected`}
            exchange={exchange}
            onDone={onDone}
            describeFailure={describeFailure}
            back={{ label: "Back to Connections", href: "/connectors" }}
            embedded
        />
    );
}

class ConnectionExpired extends Error {}
