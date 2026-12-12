"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { describeProviderError, type FriendlyError } from "@/app/lib/errors";
import { LogoMark } from "@/components/brand/logo";
import { CheckIcon, XIcon } from "@/components/ui";

type Phase = "working" | "done" | "failed";

export interface AuthCallbackProps {
    /** Provider name shown to the user, e.g. "Google". */
    providerName: string;
    providerIcon: React.ReactNode;
    /** Three short progress labels: provider confirmed, server work, what happens next. */
    steps: [string, string, string];
    /** Exchange the code with the API. Throw to fail. */
    exchange: (code: string, state: string) => Promise<void>;
    /** Called after a successful exchange, usually a redirect. */
    onDone: () => void;
    /** Turn a thrown error into words for the user. */
    describeFailure: (err: unknown) => FriendlyError;
    retry?: { label: string; action: () => Promise<void> | void };
    back: { label: string; href: string };
    /** Headline while the exchange runs. Defaults to "Signing you in with <provider>". */
    workingTitle?: string;
    /** Headline after success. Defaults to "You're in". */
    doneTitle?: string;
    /** Render inside the app shell instead of as a full page. */
    embedded?: boolean;
}

/** Branded screen that finishes an OAuth redirect and explains any failure. */
export function AuthCallback({
    providerName,
    providerIcon,
    steps,
    exchange,
    onDone,
    describeFailure,
    retry,
    back,
    workingTitle,
    doneTitle = "You're in",
    embedded = false,
}: AuthCallbackProps) {
    const params = useSearchParams();
    const started = React.useRef(false);
    const [phase, setPhase] = React.useState<Phase>("working");
    const [error, setError] = React.useState<FriendlyError | null>(null);
    const [retrying, setRetrying] = React.useState(false);

    React.useEffect(() => {
        // An authorization code works once; never send it twice (React may re-run effects).
        if (started.current) return;
        started.current = true;

        const fail = (friendly: FriendlyError) => {
            setError(friendly);
            setPhase("failed");
        };
        const providerError = params.get("error");
        if (providerError) {
            fail(describeProviderError(providerName, providerError));
            return;
        }
        const code = params.get("code");
        const state = params.get("state");
        if (!code || !state) {
            fail({
                title: "This link is incomplete",
                message: `The page was opened without the details ${providerName} sends back.`,
                hint: "Start again from the beginning.",
            });
            return;
        }
        (async () => {
            try {
                await exchange(code, state);
                setPhase("done");
                // Let the success state register before moving on.
                window.setTimeout(onDone, 600);
            } catch (err: unknown) {
                fail(describeFailure(err));
            }
        })();
    }, [params, providerName, exchange, onDone, describeFailure]);

    const onRetry = async () => {
        if (!retry) return;
        setRetrying(true);
        try {
            await retry.action();
        } catch (err: unknown) {
            setRetrying(false);
            setError(describeFailure(err));
        }
    };

    const title =
        phase === "failed"
            ? error?.title
            : phase === "done"
              ? doneTitle
              : (workingTitle ?? `Signing you in with ${providerName}`);
    const Root = embedded ? "div" : "main";

    return (
        <Root
            className={`relative flex flex-col items-center justify-center overflow-hidden px-4 py-12 text-zinc-100 ${
                embedded ? "min-h-full flex-1" : "min-h-screen bg-canvas"
            }`}
        >
            <div
                aria-hidden="true"
                className="pointer-events-none absolute inset-0 bg-grid [mask-image:radial-gradient(ellipse_at_center,black_10%,transparent_60%)]"
            />
            <div
                aria-hidden="true"
                className={`pointer-events-none absolute left-1/2 top-[-14rem] h-[30rem] w-[44rem] -translate-x-1/2 rounded-full transition-colors duration-700 ${
                    phase === "failed"
                        ? "bg-[radial-gradient(closest-side,rgb(244_63_94/0.16),transparent)]"
                        : phase === "done"
                          ? "bg-[radial-gradient(closest-side,rgb(16_185_129/0.18),transparent)]"
                          : "bg-[radial-gradient(closest-side,rgb(99_102_241/0.25),transparent)]"
                }`}
            />

            <div className="relative w-full max-w-md animate-slide-up">
                <div className="rounded-2xl border border-white/[0.08] bg-zinc-900/60 p-7 shadow-pop backdrop-blur-xl">
                    <ConnectionVisual phase={phase} providerIcon={providerIcon} />

                    <div className="mt-6 text-center" aria-live="polite">
                        <h1 className="text-xl font-semibold tracking-tight text-white">{title}</h1>
                        {phase !== "failed" && (
                            <p className="mt-1.5 text-sm text-zinc-400">
                                {phase === "done" ? steps[2] : "This only takes a moment."}
                            </p>
                        )}
                    </div>

                    {phase !== "failed" ? (
                        <ol className="mt-6 space-y-2.5">
                            {steps.map((label, i) => {
                                const state =
                                    phase === "done" || i === 0 ? "done" : i === 1 ? "active" : "pending";
                                return <Step key={label} label={label} state={state} />;
                            })}
                        </ol>
                    ) : (
                        error && (
                            <div role="alert" className="mt-5 space-y-2 text-center">
                                <p className="text-sm text-zinc-300">{error.message}</p>
                                {error.hint && <p className="text-xs text-zinc-500">{error.hint}</p>}
                                {error.requestId && (
                                    <p className="pt-1 font-mono text-[11px] text-zinc-600">
                                        Reference {error.requestId}
                                    </p>
                                )}
                            </div>
                        )
                    )}

                    {phase === "failed" && (
                        <div className="mt-6 flex flex-col gap-2.5 sm:flex-row-reverse">
                            {retry && (
                                <button
                                    type="button"
                                    onClick={() => void onRetry()}
                                    disabled={retrying}
                                    className="inline-flex h-10 items-center sm:flex-1 justify-center rounded-lg bg-gradient-to-b from-indigo-500 to-indigo-600 px-4 text-sm font-medium text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.18)] transition-shadow hover:shadow-glow disabled:cursor-wait disabled:opacity-60"
                                >
                                    {retrying ? "Redirecting…" : retry.label}
                                </button>
                            )}
                            <Link
                                href={back.href}
                                className="inline-flex h-10 items-center sm:flex-1 justify-center rounded-lg border border-white/10 px-4 text-sm text-zinc-300 transition-colors hover:border-white/20 hover:text-white"
                            >
                                {back.label}
                            </Link>
                        </div>
                    )}
                </div>
            </div>
        </Root>
    );
}

/** Provider tile and Kontexa tile joined by a line that animates while the exchange runs. */
function ConnectionVisual({ phase, providerIcon }: { phase: Phase; providerIcon: React.ReactNode }) {
    const tone =
        phase === "failed" ? "bg-rose-500/70" : phase === "done" ? "bg-emerald-400/80" : "bg-indigo-400/70";
    return (
        <div className="flex items-center justify-center gap-3" aria-hidden="true">
            <span className="flex h-14 w-14 items-center justify-center rounded-2xl border border-white/10 bg-white/[0.04] shadow-card [&_svg]:h-7 [&_svg]:w-7">
                {providerIcon}
            </span>
            <span className="relative flex h-6 w-24 items-center">
                <span className={`h-px w-full transition-colors duration-500 ${tone}`} />
                {phase === "working" && (
                    <span className="absolute left-0 h-1.5 w-1.5 rounded-full bg-indigo-300 shadow-[0_0_8px_2px_rgb(129_140_248/0.6)] motion-safe:animate-[travel_1.4s_ease-in-out_infinite]" />
                )}
                <span
                    className={`absolute left-1/2 flex h-6 w-6 -translate-x-1/2 items-center justify-center rounded-full border transition-all duration-500 ${
                        phase === "failed"
                            ? "scale-100 border-rose-400/40 bg-rose-500/15 text-rose-300"
                            : phase === "done"
                              ? "scale-100 border-emerald-400/40 bg-emerald-500/15 text-emerald-300"
                              : "scale-0 border-transparent"
                    }`}
                >
                    {phase === "failed" ? (
                        <XIcon className="h-3.5 w-3.5" />
                    ) : phase === "done" ? (
                        <CheckIcon className="h-3.5 w-3.5" />
                    ) : null}
                </span>
            </span>
            <LogoMark size={56} className="drop-shadow-[0_8px_24px_rgb(99_102_241/0.35)]" />
        </div>
    );
}

function Step({ label, state }: { label: string; state: "done" | "active" | "pending" }) {
    return (
        <li className="flex items-center gap-3 text-sm">
            <span
                className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full border transition-colors duration-300 ${
                    state === "done"
                        ? "border-emerald-400/40 bg-emerald-500/15 text-emerald-300"
                        : state === "active"
                          ? "border-indigo-400/50"
                          : "border-white/10"
                }`}
            >
                {state === "done" ? (
                    <CheckIcon className="h-3 w-3" />
                ) : state === "active" ? (
                    <span className="h-3 w-3 animate-spin rounded-full border-2 border-indigo-300/30 border-t-indigo-300" />
                ) : null}
            </span>
            <span className={state === "pending" ? "text-zinc-500" : "text-zinc-200"}>{label}</span>
        </li>
    );
}
