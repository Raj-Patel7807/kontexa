"use client";

import * as React from "react";
import { useSearchParams } from "next/navigation";
import { describeError, describeProviderError, type FriendlyError } from "@/lib/errors";
import { LogoMark } from "@/components/logo";
import { ButtonLink } from "@/components/ui/button";
import { WorkingBar } from "@/components/ui/states";

/** Finishes a redirect back from GitHub and explains any failure. */
export function OAuthCallback({
    working,
    exchange,
    back,
}: {
    working: string;
    /** Exchange the code and leave the page. Throw to fail. */
    exchange: (code: string, state: string) => Promise<void>;
    back: { label: string; href: string };
}) {
    const params = useSearchParams();
    const started = React.useRef(false);
    const [failure, setFailure] = React.useState<FriendlyError | null>(null);
    const code = params.get("code");
    const state = params.get("state");
    const providerError = params.get("error");

    React.useEffect(() => {
        // A code works once, and React may run effects twice.
        if (started.current || providerError || !code || !state) return;
        started.current = true;
        exchange(code, state).catch((error: unknown) =>
            setFailure(describeError(error, "GitHub could not be connected")),
        );
    }, [code, state, providerError, exchange]);

    const problem: FriendlyError | null = providerError
        ? describeProviderError("GitHub", providerError)
        : !code || !state
          ? {
                title: "This link is incomplete",
                message: "It was opened without the details GitHub sends back. Start again.",
            }
          : failure;
    return (
        <main className="mx-auto flex min-h-[70dvh] w-full max-w-sm flex-col justify-center px-6">
            <LogoMark size={32} />
            {problem ? (
                <div role="alert">
                    <h1 className="mt-5 text-xl font-semibold">{problem.title}</h1>
                    <p className="mt-2 text-muted">{problem.message}</p>
                    {problem.hint && <p className="mt-1 text-muted">{problem.hint}</p>}
                    <ButtonLink href={back.href} variant="primary" className="mt-6">
                        {back.label}
                    </ButtonLink>
                </div>
            ) : (
                <div className="mt-5">
                    <WorkingBar label={working} />
                </div>
            )}
        </main>
    );
}
