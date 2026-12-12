"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { getCsrfTokenApi } from "@/app/lib/auth";
import { CONNECTOR_WORKSPACE_KEY, completeConnectorOAuthApi } from "@/app/lib/connectors";

type Status = "loading" | "success" | "error";

/** Finishes a connector OAuth redirect by handing code + state to the backend. */
export function ConnectorCallback({ provider, label }: { provider: string; label: string }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const started = useRef(false);
  const [status, setStatus] = useState<Status>("loading");
  const [message, setMessage] = useState(`Connecting ${label}...`);

  useEffect(() => {
    if (started.current) return;
    started.current = true;

    const fail = (text: string) => {
      setStatus("error");
      setMessage(text);
    };

    const oauthError = searchParams.get("error");
    const code = searchParams.get("code");
    const state = searchParams.get("state");
    const workspaceId = sessionStorage.getItem(CONNECTOR_WORKSPACE_KEY);
    sessionStorage.removeItem(CONNECTOR_WORKSPACE_KEY);

    if (oauthError) {
      fail(
        oauthError === "access_denied"
          ? `${label} authorization was cancelled.`
          : `${label} authorization failed. Please try again.`
      );
      return;
    }
    if (!code || !state || !workspaceId) {
      fail("This connection link is incomplete or has expired. Please connect again.");
      return;
    }

    (async () => {
      try {
        const { csrf_token } = await getCsrfTokenApi();
        await completeConnectorOAuthApi(workspaceId, provider, code, state, csrf_token);
        setStatus("success");
        setMessage(`${label} connected. Redirecting...`);
        router.replace("/connectors");
      } catch (err: unknown) {
        fail(err instanceof Error ? err.message : `Failed to connect ${label}.`);
      }
    })();
  }, [label, provider, router, searchParams]);

  return (
    <div className="min-h-screen bg-[#09090b] text-zinc-100 flex items-center justify-center px-4">
      <div className="w-full max-w-sm rounded-xl border border-zinc-800 bg-zinc-900/60 p-6 text-center space-y-4">
        <h1 className="text-base font-semibold text-white">{label} Integration</h1>
        <p
          role={status === "error" ? "alert" : "status"}
          className={`text-xs ${status === "error" ? "text-red-300" : "text-zinc-300"}`}
        >
          {message}
        </p>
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
