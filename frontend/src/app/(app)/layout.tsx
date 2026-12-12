"use client";

import { AppShell } from "@/components/app-shell";
import { WorkspaceProvider } from "@/components/workspace-provider";
import { Alert, Button } from "@/components/ui";

export default function AppLayout({ children }: { children: React.ReactNode }) {
    return (
        <WorkspaceProvider
            fallback={({ error, retry }) => (
                <div className="flex h-dvh items-center justify-center p-6">
                    {error ? (
                        <div className="w-full max-w-sm space-y-3">
                            <Alert>{error}</Alert>
                            <Button size="sm" onClick={retry}>
                                Try again
                            </Button>
                        </div>
                    ) : (
                        <p role="status" className="text-sm text-zinc-400">
                            Loading your workspace…
                        </p>
                    )}
                </div>
            )}
        >
            <AppShell>{children}</AppShell>
        </WorkspaceProvider>
    );
}
