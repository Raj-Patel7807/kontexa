"use client";

import { SessionProvider } from "@/lib/session";
import { useWorkspaceEvents } from "@/lib/queries";
import { LogoMark } from "@/components/logo";
import { CommandPalette } from "@/components/shell/command-palette";
import { CreateWorkspace } from "@/components/settings/create-workspace";
import { ErrorState } from "@/components/ui/states";

function Live() {
    useWorkspaceEvents();
    return <CommandPalette />;
}

const loading = (
    <div className="flex h-full items-center justify-center" role="status" aria-label="Loading">
        <span className="animate-pulse">
            <LogoMark size={36} />
        </span>
    </div>
);

export default function AppLayout({ children }: { children: React.ReactNode }) {
    return (
        <SessionProvider
            fallback={loading}
            failed={(error, retry) => <ErrorState error={error} onRetry={retry} />}
            empty={
                <main className="mx-auto max-w-sm px-6 pt-[18vh]">
                    <h1 className="text-xl font-semibold">Create a workspace</h1>
                    <p className="mb-6 mt-1.5 text-muted">
                        You are not a member of any workspace. Create one to connect repositories.
                    </p>
                    <CreateWorkspace />
                </main>
            }
        >
            {children}
            <Live />
        </SessionProvider>
    );
}
