"use client";

import * as React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ApiError } from "@/lib/api";
import { ToastProvider } from "@/components/ui/toast";

export function Providers({ children }: { children: React.ReactNode }) {
    const [client] = React.useState(
        () =>
            new QueryClient({
                defaultOptions: {
                    queries: {
                        // Only outages are worth repeating; a 404 stays a 404.
                        retry: (failures, error) =>
                            failures < 2 && !(error instanceof ApiError && error.status < 500),
                        refetchOnWindowFocus: true,
                    },
                },
            }),
    );
    return (
        <QueryClientProvider client={client}>
            <ToastProvider>{children}</ToastProvider>
        </QueryClientProvider>
    );
}
