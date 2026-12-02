"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { completeGoogleOAuthLoginApi } from "@/app/lib/auth";

function GoogleCallbackContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [message, setMessage] = useState("Completing Google sign-in...");

  useEffect(() => {
    let active = true;
    async function run() {
      const oauthError = searchParams.get("error");
      if (oauthError) {
        if (active) {
          setStatus("error");
          setMessage(
            oauthError === "access_denied"
              ? "Google authorization was cancelled."
              : "Google authentication failed. Please try again."
          );
        }
        return;
      }

      const code = searchParams.get("code");
      const state = searchParams.get("state");
      if (!code || !state) {
        if (active) {
          setStatus("error");
          setMessage("Missing authorization code or state parameter.");
        }
        return;
      }

      const rawTx = sessionStorage.getItem("kontexa_oauth_google");
      sessionStorage.removeItem("kontexa_oauth_google");
      if (!rawTx) {
        if (active) {
          setStatus("error");
          setMessage("Authentication session expired or already used. Please sign in again.");
        }
        return;
      }

      try {
        const tx = JSON.parse(rawTx) as {
          state: string;
          nonce: string;
          code_verifier: string;
        };
        await completeGoogleOAuthLoginApi({
          code,
          state,
          expected_state: tx.state,
          expected_nonce: tx.nonce,
          code_verifier: tx.code_verifier,
        });
        if (active) {
          setStatus("success");
          setMessage("Successfully signed in. Redirecting to dashboard...");
          router.replace("/dashboard");
        }
      } catch (err: unknown) {
        if (active) {
          setStatus("error");
          setMessage(
            err instanceof Error
              ? err.message
              : "Authentication failed. Please try again."
          );
        }
      }
    }
    run();
    return () => {
      active = false;
    };
  }, [router, searchParams]);

  return (
    <div className="min-h-screen bg-[#09090b] text-zinc-100 flex items-center justify-center px-4">
      <div className="w-full max-w-sm rounded-xl border border-zinc-800 bg-zinc-900/60 p-6 text-center space-y-4">
        <div className="mx-auto flex h-9 w-9 items-center justify-center rounded-md bg-indigo-600 font-mono text-xs font-semibold text-white">
          K
        </div>
        <h1 className="text-base font-semibold text-white">Google Sign-In</h1>
        <p
          role={status === "error" ? "alert" : "status"}
          className={`text-xs ${
            status === "error"
              ? "text-red-300"
              : status === "success"
                ? "text-emerald-300"
                : "text-zinc-400"
          }`}
        >
          {message}
        </p>
        {status === "error" && (
          <Link
            href="/login"
            className="inline-block rounded-md bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500 transition-colors"
          >
            Back to Sign In
          </Link>
        )}
      </div>
    </div>
  );
}

export default function GoogleCallbackPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-[#09090b] text-zinc-400 flex items-center justify-center text-xs">
          Completing Google sign-in...
        </div>
      }
    >
      <GoogleCallbackContent />
    </Suspense>
  );
}
