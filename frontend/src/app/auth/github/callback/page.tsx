"use client";

import { Suspense } from "react";
import { CallbackFallback, LoginCallback } from "@/components/auth/login-callback";

export default function GitHubCallbackPage() {
  return (
    <Suspense fallback={<CallbackFallback />}>
      <LoginCallback provider="github" />
    </Suspense>
  );
}
