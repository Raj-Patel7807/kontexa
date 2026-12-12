"use client";

import * as React from "react";
import { initGitHubOAuthLoginApi, initGoogleOAuthLoginApi } from "@/app/lib/auth";
import { describeError, type FriendlyError } from "@/app/lib/errors";
import { GitHubIcon } from "@/components/ui";

export type OAuthProvider = "google" | "github";

export const PROVIDER_LABEL: Record<OAuthProvider, string> = { google: "Google", github: "GitHub" };

export function GoogleIcon({ className = "h-4 w-4" }: { className?: string }) {
    return (
        <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
            <path fill="#4285F4" d="M22.5 12.3c0-.8-.1-1.5-.2-2.3H12v4.3h5.9a5 5 0 0 1-2.2 3.3v2.8h3.6c2.1-1.9 3.2-4.8 3.2-8.1Z" />
            <path fill="#34A853" d="M12 23c3 0 5.5-1 7.3-2.7l-3.6-2.8c-1 .7-2.2 1.1-3.7 1.1-2.9 0-5.3-1.9-6.2-4.5H2.1v2.9A11 11 0 0 0 12 23Z" />
            <path fill="#FBBC05" d="M5.8 14.1a6.6 6.6 0 0 1 0-4.2V7H2.1a11 11 0 0 0 0 10l3.7-2.9Z" />
            <path fill="#EA4335" d="M12 5.4c1.6 0 3.1.6 4.2 1.7l3.2-3.2A11 11 0 0 0 2.1 7l3.7 2.9C6.7 7.3 9.1 5.4 12 5.4Z" />
        </svg>
    );
}

export function ProviderIcon({ provider, className }: { provider: OAuthProvider; className?: string }) {
    return provider === "google" ? <GoogleIcon className={className} /> : <GitHubIcon className={className} />;
}

/** Ask the API for the provider's sign-in URL and leave for it. */
export async function startOAuthLogin(provider: OAuthProvider): Promise<void> {
    const res = provider === "google" ? await initGoogleOAuthLoginApi() : await initGitHubOAuthLoginApi();
    window.location.assign(res.authorization_url);
}

function Spinner() {
    return (
        <span
            aria-hidden="true"
            className="h-4 w-4 animate-spin rounded-full border-2 border-white/20 border-t-white/80"
        />
    );
}

/** Google and GitHub buttons that show progress and report failures in plain words. */
export function OAuthButtons({ onError }: { onError: (error: FriendlyError | null) => void }) {
    const [pending, setPending] = React.useState<OAuthProvider | null>(null);

    const start = async (provider: OAuthProvider) => {
        onError(null);
        setPending(provider);
        try {
            await startOAuthLogin(provider);
            // Keep the spinner: the browser is leaving for the provider.
        } catch (err: unknown) {
            setPending(null);
            onError(describeError(err, `${PROVIDER_LABEL[provider]} sign-in is unavailable`));
        }
    };

    return (
        <div className="grid grid-cols-2 gap-2.5">
            {(["google", "github"] as const).map((provider) => (
                <button
                    key={provider}
                    type="button"
                    onClick={() => void start(provider)}
                    disabled={pending !== null}
                    aria-busy={pending === provider}
                    className="group flex h-10 items-center justify-center gap-2 rounded-lg border border-white/10 bg-white/[0.03] px-3 text-sm font-medium text-zinc-200 transition-[background-color,border-color,transform] duration-200 hover:-translate-y-px hover:border-white/20 hover:bg-white/[0.06] active:translate-y-0 disabled:cursor-wait disabled:opacity-60"
                >
                    {pending === provider ? <Spinner /> : <ProviderIcon provider={provider} />}
                    {pending === provider ? "Redirecting…" : PROVIDER_LABEL[provider]}
                </button>
            ))}
        </div>
    );
}

/** Inline error box used by the sign-in and sign-up forms. */
export function FormError({ error }: { error: FriendlyError }) {
    return (
        <div
            role="alert"
            className="rounded-lg border border-rose-500/25 bg-rose-500/[0.08] px-3 py-2.5 text-sm animate-slide-up"
        >
            <p className="font-medium text-rose-100">{error.title}</p>
            <p className="mt-0.5 text-rose-200/90">{error.message}</p>
            {error.hint && <p className="mt-1 text-xs text-rose-200/70">{error.hint}</p>}
            {error.requestId && (
                <p className="mt-1 font-mono text-[11px] text-rose-200/50">Ref {error.requestId}</p>
            )}
        </div>
    );
}
