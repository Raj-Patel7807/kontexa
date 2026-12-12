"use client";

import { Suspense } from "react";
import { CallbackFallback, LoginCallback } from "@/components/auth/login-callback";

export default function GoogleCallbackPage() {
  return (
    <Suspense fallback={<CallbackFallback />}>
      <LoginCallback provider="google" />
    </Suspense>
  );
}
