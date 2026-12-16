"use client";

import { DataDashboard } from "@/features/rag/components/data-dashboard";

import { Toaster } from "@/components/ui/sonner";
import React from "react";
import { LoadingSpinner } from "@/components/ui/loading-spinner";

/**
 * The /rag page.
 * Contains the interface for managing data sources and collections.
 */
export default function RAGPage(): React.ReactNode {
  return (
    <React.Suspense fallback={<LoadingSpinner label="Loading..." />}>
      <Toaster />
      <div className="container mx-auto space-y-6 p-6">
        <DataDashboard />
      </div>
    </React.Suspense>
  );
}
