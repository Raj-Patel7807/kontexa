"use client";

import { Suspense } from "react";
import { ConnectorCallback } from "@/components/connector-callback";

export default function GitHubConnectorCallbackPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-[#09090b]" />}>
      <ConnectorCallback provider="github" label="GitHub" />
    </Suspense>
  );
}
