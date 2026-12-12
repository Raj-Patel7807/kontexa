"use client";

import { StatusScreen } from "@/components/status-screen";

/** Shown when a page throws while rendering; the rest of the app keeps working. */
export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
    return (
        <StatusScreen
            code={error.digest ? `Error ${error.digest}` : "Error"}
            title="Something went wrong"
            message="This page hit an unexpected problem. Try again, and if it keeps happening, sign out and back in."
            action={
                <button
                    type="button"
                    onClick={reset}
                    className="inline-flex h-10 items-center rounded-lg bg-gradient-to-b from-indigo-500 to-indigo-600 px-4 text-sm font-medium text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.18)] transition-shadow hover:shadow-glow"
                >
                    Try again
                </button>
            }
        />
    );
}
