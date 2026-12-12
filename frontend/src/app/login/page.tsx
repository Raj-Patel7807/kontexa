"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import {
  loginApi,
  initGoogleOAuthLoginApi,
  initGitHubOAuthLoginApi,
} from "../lib/auth";
import { NEXT_PATH_KEY, safeNextPath } from "../lib/navigation";

export default function LoginPage() {
  return (
    <Suspense>
      <LoginForm />
    </Suspense>
  );
}

function LoginForm() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const params = useSearchParams();
  const nextPath = safeNextPath(params.get("next"));
  const notice = params.get("expired")
    ? "Your session expired. Sign in again to continue."
    : params.get("registered")
      ? "Account created. Sign in to continue."
      : null;

  useEffect(() => {
    // Kept for the OAuth round trip, which returns to /auth/<provider>/callback.
    sessionStorage.setItem(NEXT_PATH_KEY, nextPath);
  }, [nextPath]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await loginApi({ email, password });
      router.push(nextPath);
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : "An unexpected authentication error occurred."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#09090b] text-zinc-100 flex flex-col justify-center px-4 py-12">
      <div className="mx-auto w-full max-w-sm space-y-6">
        <div className="space-y-2 text-center">
          <Link href="/" className="inline-flex items-center gap-2">
            <span className="flex h-7 w-7 items-center justify-center rounded-md bg-indigo-600 font-mono text-xs font-semibold text-white">
              K
            </span>
            <span className="text-base font-semibold tracking-tight text-white">
              Kontexa
            </span>
          </Link>
          <h1 className="text-xl font-semibold tracking-tight text-white">
            Sign in to your workspace
          </h1>
          <p className="text-xs text-zinc-400">
            New to Kontexa?{" "}
            <Link
              href="/register"
              className="text-indigo-400 hover:text-indigo-300 font-medium"
            >
              Create an account
            </Link>
          </p>
        </div>

        <div className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-6 space-y-5">
          {notice && !error && (
            <div
              role="status"
              className="rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2.5 text-xs text-zinc-200"
            >
              {notice}
            </div>
          )}
          {error && (
            <div
              role="alert"
              className="rounded-md border border-red-800/60 bg-red-950/40 px-3 py-2.5 text-xs text-red-200"
            >
              {error}
            </div>
          )}

          <div className="grid grid-cols-2 gap-2.5">
            <button
              type="button"
              onClick={async () => {
                try {
                  const res = await initGoogleOAuthLoginApi();
                  window.location.assign(res.authorization_url);
                } catch (err: unknown) {
                  setError(
                    err instanceof Error ? err.message : "Google sign-in failed."
                  );
                }
              }}
              className="flex items-center justify-center rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 text-xs font-medium text-zinc-200 hover:bg-zinc-800 transition-colors"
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
                    err instanceof Error ? err.message : "GitHub sign-in failed."
                  );
                }
              }}
              className="flex items-center justify-center rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 text-xs font-medium text-zinc-200 hover:bg-zinc-800 transition-colors"
            >
              GitHub
            </button>
          </div>

          <div className="relative">
            <div className="absolute inset-0 flex items-center">
              <div className="w-full border-t border-zinc-800" />
            </div>
            <div className="relative flex justify-center text-[11px] uppercase">
              <span className="bg-zinc-900 px-2 text-zinc-500">Or email</span>
            </div>
          </div>

          <form className="space-y-4" onSubmit={handleSubmit}>
            <div>
              <label
                htmlFor="login-email"
                className="block text-xs font-medium text-zinc-300 mb-1.5"
              >
                Email address
              </label>
              <input
                id="login-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
                className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 text-xs text-zinc-100 placeholder-zinc-500 focus:border-indigo-500 focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="login-password"
                className="block text-xs font-medium text-zinc-300 mb-1.5"
              >
                Password
              </label>
              <input
                id="login-password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 text-xs text-zinc-100 placeholder-zinc-500 focus:border-indigo-500 focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-md bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500 transition-colors disabled:opacity-50"
            >
              {loading ? "Signing in..." : "Sign in"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
