"use client";

import React from "react";

import ErrorBoundary from "@/components/ErrorBoundary";
import { Toaster } from "@/components/ui/sonner";
import SkillsInterface from "@/features/skills";
import { appRouteTranslations } from "../translations";

export default function SkillsOldPage(): React.ReactNode {
  return (
    <React.Suspense
      fallback={<div>{appRouteTranslations.loading.generic()}</div>}
    >
      <Toaster />
      <ErrorBoundary>
        <div className="container mx-auto px-4 py-6">
          <SkillsInterface />
        </div>
      </ErrorBoundary>
    </React.Suspense>
  );
}
