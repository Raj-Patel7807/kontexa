"use client";

import { AppShell } from "@/components/app-shell";
import { WorkspaceProvider } from "@/components/workspace-provider";
import { Alert, Button, ToastProvider } from "@/components/ui";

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
                        <div role="status" className="flex flex-col items-center gap-4 animate-fade-in">
                            <span
                                aria-hidden="true"
                                className="flex h-10 w-10 animate-pulse items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 font-mono text-sm font-semibold text-white shadow-glow"
                            >
                                K
                            </span>
                            <p className="text-sm text-zinc-400">Loading your workspace…</p>
                        </div>
                    )}
                </div>
            )}
        >
            <ToastProvider>
                <AppShell>{children}</AppShell>
            </ToastProvider>
        </WorkspaceProvider>
    );
}
