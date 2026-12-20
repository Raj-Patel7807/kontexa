"use client";

import { ErrorState } from "@/components/ui/states";

/** Shown when a page throws while rendering. */
export default function ErrorPage({ error, reset }: { error: Error; reset: () => void }) {
    return <ErrorState error={error} onRetry={reset} />;
}
