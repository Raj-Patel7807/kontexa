"use client";

import { Suspense, useCallback } from "react";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { finishGitHubSignIn, takeNext } from "@/lib/auth";
import { OAuthCallback } from "@/components/auth/oauth-callback";

export default function Page() {
    const router = useRouter();
    const client = useQueryClient();
    const exchange = useCallback(
        async (code: string, state: string) => {
            await finishGitHubSignIn(code, state);
            client.clear();
            router.replace(takeNext());
        },
        [router, client],
    );
    return (
        <Suspense>
            <OAuthCallback
                working="Signing you in with GitHub"
                exchange={exchange}
                back={{ label: "Back to sign in", href: "/login" }}
            />
        </Suspense>
    );
}
