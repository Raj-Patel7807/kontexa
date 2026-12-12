"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import {
  registerApi,
} from "../lib/auth";
import { Logo } from "@/components/brand/logo";
import { FormError, OAuthButtons } from "@/components/auth/oauth-buttons";
import { describeError, type FriendlyError } from "@/app/lib/errors";

export default function RegisterPage() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<FriendlyError | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await registerApi({ email, password, name });
      router.push("/login?registered=true");
    } catch (err: unknown) {
      setError(describeError(err, "Couldn't create your account"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="relative flex min-h-screen flex-col justify-center overflow-hidden bg-canvas px-4 py-12 text-zinc-100">
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 bg-grid [mask-image:radial-gradient(ellipse_at_top,black_20%,transparent_65%)]" />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute left-1/2 top-[-14rem] h-[30rem] w-[44rem] -translate-x-1/2 rounded-full bg-[radial-gradient(closest-side,rgb(99_102_241/0.25),transparent)]"
      />
      <div className="relative mx-auto w-full max-w-sm space-y-7 animate-slide-up">
        <div className="space-y-2 text-center">
          <Link href="/" className="inline-flex items-center" aria-label="Kontexa home">
            <Logo size={32} textClassName="text-base" />
          </Link>
          <h1 className="pt-4 text-2xl font-semibold tracking-tight text-gradient">
            Create your account
          </h1>
          <p className="text-sm text-zinc-400">
            Already have an account?{" "}
            <Link
              href="/login"
              className="text-indigo-400 hover:text-indigo-300 font-medium"
            >
              Sign in
            </Link>
          </p>
        </div>

        <div className="space-y-5 rounded-2xl border border-white/[0.08] bg-zinc-900/60 p-6 shadow-pop backdrop-blur-xl">
          {error && <FormError error={error} />}

          <OAuthButtons onError={setError} />

          <div className="relative">
            <div className="absolute inset-0 flex items-center">
              <div className="w-full border-t border-white/[0.08]" />
            </div>
            <div className="relative flex justify-center text-[11px] uppercase">
              <span className="bg-zinc-900 px-2 text-zinc-500">or continue with email</span>
            </div>
          </div>

          <form className="space-y-4" onSubmit={handleSubmit}>
            <div>
              <label
                htmlFor="reg-name"
                className="mb-1.5 block text-[13px] font-medium text-zinc-300"
              >
                Full name
              </label>
              <input
                id="reg-name"
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Alex Rivera"
                className="h-10 w-full rounded-lg border border-white/[0.08] bg-black/30 px-3 text-sm text-zinc-100 placeholder-zinc-500 transition-[border-color,box-shadow] hover:border-white/15 focus:border-indigo-500/80 focus:outline-none focus:ring-4 focus:ring-indigo-500/20"
              />
            </div>

            <div>
              <label
                htmlFor="reg-email"
                className="mb-1.5 block text-[13px] font-medium text-zinc-300"
              >
                Work email
              </label>
              <input
                id="reg-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
                className="h-10 w-full rounded-lg border border-white/[0.08] bg-black/30 px-3 text-sm text-zinc-100 placeholder-zinc-500 transition-[border-color,box-shadow] hover:border-white/15 focus:border-indigo-500/80 focus:outline-none focus:ring-4 focus:ring-indigo-500/20"
              />
            </div>

            <div>
              <label
                htmlFor="reg-password"
                className="mb-1.5 block text-[13px] font-medium text-zinc-300"
              >
                Password
              </label>
              <input
                id="reg-password"
                type="password"
                autoComplete="new-password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 8 characters"
                className="h-10 w-full rounded-lg border border-white/[0.08] bg-black/30 px-3 text-sm text-zinc-100 placeholder-zinc-500 transition-[border-color,box-shadow] hover:border-white/15 focus:border-indigo-500/80 focus:outline-none focus:ring-4 focus:ring-indigo-500/20"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="h-10 w-full rounded-lg bg-gradient-to-b from-indigo-500 to-indigo-600 px-4 text-sm font-medium text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.18)] transition-shadow hover:shadow-glow disabled:opacity-50"
            >
              {loading ? "Creating account..." : "Create account"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
