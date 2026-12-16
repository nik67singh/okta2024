"use client";

import { use } from "react";
import {
  redirectEvalPage,
  type EvalPageSearchParams,
} from "@/features/eval-new/shared/redirectEvalPage";

export default function DatasetPage({
  params,
  searchParams,
}: {
  params: Promise<{ datasetId: string }>;
  searchParams: Promise<EvalPageSearchParams>;
}) {
  const { datasetId } = use(params);
  redirectEvalPage(
    `/datasets/${encodeURIComponent(datasetId)}/experiments`,
    use(searchParams),
  );
  return null;
}
