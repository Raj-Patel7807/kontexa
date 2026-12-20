import { Suspense } from "react";
import { WorkspaceSettings } from "@/components/settings/workspace-settings";

export default function Page() {
    return (
        <Suspense>
            <WorkspaceSettings />
        </Suspense>
    );
}
