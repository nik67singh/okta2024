"use client";

import React, { Suspense } from "react";
import SigninInterface from "@/features/signin";

export const dynamic = "force-dynamic";

export default function SigninPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center">
          Loading...
        </div>
      }
    >
      <SigninInterface />
    </Suspense>
  );
}
