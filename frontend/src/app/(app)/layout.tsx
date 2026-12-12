"use client";

import { AppShell } from "@/components/app-shell";
import { WorkspaceProvider } from "@/components/workspace-provider";
import { Alert, Button, ToastProvider } from "@/components/ui";
import { LogoMark } from "@/components/brand/logo";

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
                            <LogoMark size={40} className="animate-pulse" />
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
