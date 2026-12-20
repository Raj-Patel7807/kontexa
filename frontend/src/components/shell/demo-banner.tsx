"use client";

import { useAIStatus } from "@/lib/queries";

/** Says so plainly when the server has no real model. */
export function DemoBanner() {
    const status = useAIStatus();
    if (!status.data?.demo) return null;
    return (
        <p className="shrink-0 border-b bg-warn-soft px-4 py-1.5 text-center text-[13px] text-warn">
            No AI provider is configured. Browsing and text search work; chat, analyses and tasks
            need a Gemini or OpenAI key on the server.
        </p>
    );
}
