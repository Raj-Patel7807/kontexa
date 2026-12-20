"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { login, register, startGitHubSignIn } from "@/lib/auth";
import { describeError } from "@/lib/errors";
import { safeNext } from "@/lib/format";
import { GitHubIcon } from "@/components/github-icon";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/field";
import { Notice } from "@/components/ui/states";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
    const registering = mode === "register";
    const router = useRouter();
    const params = useSearchParams();
    const client = useQueryClient();
    const next = safeNext(params.get("next"));
    const [busy, setBusy] = React.useState<"password" | "github" | null>(null);
    const [error, setError] = React.useState<string | null>(null);

    const run = async (kind: "password" | "github", action: () => Promise<void>) => {
        setBusy(kind);
        setError(null);
        try {
            await action();
        } catch (err) {
            setError(describeError(err).message);
            setBusy(null);
        }
    };

    const submit = (event: React.FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const value = (name: string) => String(form.get(name) ?? "");
        void run("password", async () => {
            if (registering) {
                await register(value("name").trim(), value("email").trim(), value("password"));
            } else {
                await login(value("email").trim(), value("password"));
            }
            client.clear();
            router.replace(next);
        });
    };

    const other = registering ? "/login" : "/register";
    const query = params.get("next") ? `?next=${encodeURIComponent(next)}` : "";
    return (
        <>
            <h2 className="text-2xl font-semibold tracking-tight">
                {registering ? "Create your account" : "Sign in"}
            </h2>
            <p className="mt-1.5 text-muted">
                {registering ? "Already have an account?" : "New to Kontexa?"}{" "}
                <Link href={other + query} className="text-ink underline underline-offset-4">
                    {registering ? "Sign in" : "Create an account"}
                </Link>
            </p>
            <Button
                className="mt-7 w-full"
                busy={busy === "github"}
                disabled={busy !== null}
                onClick={() => void run("github", () => startGitHubSignIn(next))}
            >
                <GitHubIcon /> Continue with GitHub
            </Button>
            <div className="my-6 flex items-center gap-3 text-[13px] text-faint">
                <hr className="flex-1" /> or use your email <hr className="flex-1" />
            </div>
            <form onSubmit={submit} className="space-y-4">
                {registering && (
                    <Field label="Name">
                        {(props) => (
                            <Input {...props} name="name" autoComplete="name" maxLength={100} required />
                        )}
                    </Field>
                )}
                <Field label="Email">
                    {(props) => (
                        <Input {...props} name="email" type="email" autoComplete="email" required />
                    )}
                </Field>
                <Field label="Password" hint={registering ? "At least 8 characters." : undefined}>
                    {(props) => (
                        <Input
                            {...props}
                            name="password"
                            type="password"
                            autoComplete={registering ? "new-password" : "current-password"}
                            minLength={registering ? 8 : undefined}
                            required
                        />
                    )}
                </Field>
                {error && <Notice tone="bad">{error}</Notice>}
                <Button
                    type="submit"
                    variant="primary"
                    className="w-full"
                    busy={busy === "password"}
                    disabled={busy !== null}
                >
                    {registering ? "Create account" : "Sign in"}
                </Button>
            </form>
        </>
    );
}
