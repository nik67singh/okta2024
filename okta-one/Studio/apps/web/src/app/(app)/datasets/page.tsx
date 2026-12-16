"use client";

import { Suspense } from "react";
import { DatasetExperiments } from "@/features/eval-new/dataset-experiments/DatasetExperiments";
import { Toaster } from "@/components/ui/sonner";

export default function DatasetsPage() {
  return (
    <>
      <Toaster />
      <Suspense>
        <DatasetExperiments />
      </Suspense>
    </>
  );
}
