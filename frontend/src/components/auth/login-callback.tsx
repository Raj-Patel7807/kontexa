"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { ApiError } from "@/app/lib/api";
import { completeGitHubOAuthLoginApi, completeGoogleOAuthLoginApi } from "@/app/lib/auth";
import { describeError, type FriendlyError } from "@/app/lib/errors";
import { NEXT_PATH_KEY, safeNextPath } from "@/app/lib/navigation";
import { AuthCallback } from "@/components/auth/auth-callback";
import { PROVIDER_LABEL, ProviderIcon, startOAuthLogin, type OAuthProvider } from "@/components/auth/oauth-buttons";
import { LogoMark } from "@/components/brand/logo";

const COMPLETE: Record<OAuthProvider, (body: { code: string; state: string }) => Promise<unknown>> = {
    google: completeGoogleOAuthLoginApi,
    github: completeGitHubOAuthLoginApi,
};

function describeLoginFailure(err: unknown): FriendlyError {
    // 401 here means the signed sign-in cookie was missing, expired or did not match the state.
    if (err instanceof ApiError && err.status === 401) {
        return {
            title: "This sign-in link has expired",
            message: "Kontexa couldn't match this redirect to a sign-in you started in this browser.",
            hint:
                "Start again from the sign-in page. If it keeps happening, your browser may be blocking cookies " +
                "from the Kontexa API (private windows and strict tracking protection do this).",
            requestId: err.requestId,
        };
    }
    return describeError(err, "Sign-in failed");
}

/** Finishes a Google or GitHub sign-in redirect and opens the workspace. */
export function LoginCallback({ provider }: { provider: OAuthProvider }) {
    const router = useRouter();
    const name = PROVIDER_LABEL[provider];

    const exchange = React.useCallback(
        async (code: string, state: string) => {
            await COMPLETE[provider]({ code, state });
        },
        [provider]
    );
    const onDone = React.useCallback(() => {
        router.replace(safeNextPath(sessionStorage.getItem(NEXT_PATH_KEY)));
    }, [router]);
    const retry = React.useMemo(
        () => ({ label: `Try ${name} again`, action: () => startOAuthLogin(provider) }),
        [name, provider]
    );

    return (
        <AuthCallback
            providerName={name}
            providerIcon={<ProviderIcon provider={provider} />}
            steps={[`Confirmed with ${name}`, "Creating your session", "Opening your workspace"]}
            exchange={exchange}
            onDone={onDone}
            describeFailure={describeLoginFailure}
            retry={retry}
            back={{ label: "Back to sign in", href: "/login" }}
        />
    );
}

/** Suspense fallback that matches the callback screen, so nothing jumps when it mounts. */
export function CallbackFallback() {
    return (
        <main className="flex min-h-screen items-center justify-center bg-canvas">
            <LogoMark size={48} className="animate-pulse" />
        </main>
    );
}
