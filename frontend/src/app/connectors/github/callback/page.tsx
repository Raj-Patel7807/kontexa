"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

function GitHubConnectorCallbackContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [message, setMessage] = useState("Connecting GitHub repository integration...");

  useEffect(() => {
    const oauthError = searchParams.get("error");
    if (oauthError) {
      setStatus("error");
      setMessage(
        oauthError === "access_denied"
          ? "GitHub integration authorization was cancelled."
          : "GitHub integration failed. Please try again."
      );
      return;
    }
    const code = searchParams.get("code");
    const state = searchParams.get("state");
    if (!code || !state) {
      setStatus("error");
      setMessage("Missing authorization code or state parameter.");
      return;
    }
    setStatus("success");
    setMessage("GitHub connected. Redirecting to integrations...");
    const timer = setTimeout(() => router.replace("/connectors"), 800);
    return () => clearTimeout(timer);
  }, [router, searchParams]);

  return (
    <div className="min-h-screen bg-[#09090b] text-zinc-100 flex items-center justify-center px-4">
      <div className="w-full max-w-sm rounded-xl border border-zinc-800 bg-zinc-900/60 p-6 text-center space-y-4">
        <h1 className="text-base font-semibold text-white">GitHub Integration</h1>
        <p className="text-xs text-zinc-300">{message}</p>
        {status === "error" && (
          <Link
            href="/connectors"
            className="inline-block rounded-md bg-indigo-600 px-4 py-2 text-xs font-medium text-white"
          >
            Back to Connectors
          </Link>
        )}
      </div>
    </div>
  );
}

export default function GitHubConnectorCallbackPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-[#09090b]" />}>
      <GitHubConnectorCallbackContent />
    </Suspense>
  );
}
