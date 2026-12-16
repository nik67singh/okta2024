"use client";

import { use } from "react";
import { notFound } from "next/navigation";
import { DatasetDetails } from "@/features/eval-new/dataset-experiments/DatasetDetails";

export default function DatasetTabPage({
  params,
}: {
  params: Promise<{ datasetId: string; tab: string }>;
}) {
  const { datasetId, tab } = use(params);
  if (tab !== "experiments" && tab !== "questions") notFound();
  return (
    <DatasetDetails
      key={datasetId}
      datasetId={datasetId}
      tab={tab}
    />
  );
}
