"use client";

import { Suspense, useCallback } from "react";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import { takeConnectingWorkspace } from "@/lib/github-connect";
import { OAuthCallback } from "@/components/auth/oauth-callback";

export default function Page() {
    const router = useRouter();
    const client = useQueryClient();
    const { workspace, selectWorkspace } = useSession();
    const exchange = useCallback(
        async (code: string, state: string) => {
            const id = takeConnectingWorkspace() ?? workspace.workspace_id;
            await api(`/workspaces/${id}/github/callback`, { method: "POST", body: { code, state } });
            selectWorkspace(id);
            await client.invalidateQueries({ queryKey: [id] });
            router.replace("/settings?tab=github");
        },
        [router, client, workspace.workspace_id, selectWorkspace],
    );
    return (
        <Suspense>
            <OAuthCallback
                working="Connecting GitHub to your workspace"
                exchange={exchange}
                back={{ label: "Back to settings", href: "/settings?tab=github" }}
            />
        </Suspense>
    );
}
