"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import {
    loginApi,
    initGoogleOAuthLoginApi,
    initGitHubOAuthLoginApi,
} from "../lib/auth";

export default function LoginPage() {
    const router = useRouter();
    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [error, setError] = useState<string | null>(null);
    const [loading, setLoading] = useState(false);

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);
        setLoading(true);

        try {
            await loginApi({ email, password });
            router.push("/dashboard");
        } catch (err: unknown) {
            if (err instanceof Error) {
                setError(err.message);
            } else {
                setError("An unexpected authentication error occurred.");
            }
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="flex min-h-screen items-center justify-center px-4 py-12 bg-slate-950 sm:px-6 lg:px-8">
            <div className="w-full max-w-md space-y-8 rounded-xl border border-slate-800 bg-slate-900/90 p-8 shadow-2xl backdrop-blur-sm">
                <div className="text-center">
                    <Link
                        href="/"
                        className="inline-block text-2xl font-bold tracking-tight text-white"
                    >
                        Kontexa<span className="text-cyan-400">.</span>
                    </Link>
                    <h2 className="mt-4 text-xl font-semibold text-slate-100">
                        Sign in to your account
                    </h2>
                    <p className="mt-2 text-sm text-slate-400">
                        Or{" "}
                        <Link
                            href="/register"
                            className="font-medium text-cyan-400 hover:text-cyan-300"
                        >
                            create a new account
                        </Link>
                    </p>
                </div>

                {error && (
                    <div className="rounded-md border border-red-500/30 bg-red-950/40 p-3 text-sm text-red-300">
                        {error}
                    </div>
                )}

                <form className="mt-8 space-y-5" onSubmit={handleSubmit}>
                    <div>
                        <label className="block text-xs font-medium uppercase tracking-wider text-slate-300">
                            Email address
                        </label>
                        <input
                            type="email"
                            required
                            value={email}
                            onChange={(e) => setEmail(e.target.value)}
                            className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-cyan-500 focus:outline-none focus:ring-1 focus:ring-cyan-500"
                            placeholder="developer@example.com"
                        />
                    </div>

                    <div>
                        <label className="block text-xs font-medium uppercase tracking-wider text-slate-300">
                            Password
                        </label>
                        <input
                            type="password"
                            required
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                            className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-cyan-500 focus:outline-none focus:ring-1 focus:ring-cyan-500"
                            placeholder="••••••••"
                        />
                    </div>

                    <button
                        type="submit"
                        disabled={loading}
                        className="flex w-full justify-center rounded-lg bg-cyan-500 px-4 py-2.5 text-sm font-semibold text-slate-950 shadow-md transition hover:bg-cyan-400 focus:outline-none focus:ring-2 focus:ring-cyan-400 focus:ring-offset-2 focus:ring-offset-slate-900 disabled:opacity-50"
                    >
                        {loading ? "Authenticating..." : "Sign In"}
                    </button>
                </form>

                <div className="relative my-4">
                    <div className="absolute inset-0 flex items-center">
                        <div className="w-full border-t border-slate-800" />
                    </div>
                    <div className="relative flex justify-center text-xs uppercase">
                        <span className="bg-slate-900 px-2 text-slate-400">
                            Or continue with
                        </span>
                    </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                    <button
                        type="button"
                        onClick={async () => {
                            try {
                                const res = await initGoogleOAuthLoginApi();
                                window.location.assign(res.authorization_url);
                            } catch (err: unknown) {
                                setError(
                                    err instanceof Error
                                        ? err.message
                                        : "Google sign-in failed."
                                );
                            }
                        }}
                        className="flex items-center justify-center gap-2 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800 transition-colors"
                    >
                        Google
                    </button>
                    <button
                        type="button"
                        onClick={async () => {
                            try {
                                const res = await initGitHubOAuthLoginApi();
                                window.location.assign(res.authorization_url);
                            } catch (err: unknown) {
                                setError(
                                    err instanceof Error
                                        ? err.message
                                        : "GitHub sign-in failed."
                                );
                            }
                        }}
                        className="flex items-center justify-center gap-2 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800 transition-colors"
                    >
                        GitHub
                    </button>
                </div>
            </div>
        </div>
    );
}
