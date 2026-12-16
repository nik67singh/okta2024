"use client";
import { useEffect, useRef, useState } from "react";
import {
  apiClient,
  StudioApiError,
  type UploadedDataset,
} from "@/lib/apiClient";
type Phase = "idle" | "uploading" | "failed";
export type UploadError = {
  code: string;
  missing?: string[];
  unsupported?: string[];
};
function errorDetail(error: unknown): UploadError | undefined {
  if (!(error instanceof StudioApiError) || error.status >= 500) return;
  const body = error.body;
  if (
    body &&
    typeof body === "object" &&
    "detail" in body &&
    body.detail &&
    typeof body.detail === "object" &&
    "code" in body.detail
  ) {
    const detail = body.detail;
    return {
      code: String(detail.code),
      missing:
        "missing_columns" in detail && Array.isArray(detail.missing_columns)
          ? detail.missing_columns.map(String)
          : undefined,
      unsupported:
        "unsupported_columns" in detail &&
        Array.isArray(detail.unsupported_columns)
          ? detail.unsupported_columns.map(String)
          : undefined,
    };
  }
  return { code: error.status === 403 ? "FORBIDDEN" : "UPLOAD_FAILED" };
}

export function useDatasetUpload(
  onUploaded: (dataset: UploadedDataset) => void,
) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState<UploadError>();
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  const start = async (body: {
    name: string;
    description: string;
    file: File;
  }) => {
    if (active.current) return;
    const controller = new AbortController();
    active.current = controller;
    setError(undefined);
    setPhase("uploading");
    let result: UploadedDataset;
    try {
      result = await apiClient.eval.uploadDataset(body, controller.signal);
    } catch (caught) {
      if (!controller.signal.aborted) {
        setError(errorDetail(caught) ?? { code: "UPLOAD_FAILED" });
        setPhase("failed");
      }
      return;
    } finally {
      if (active.current === controller) active.current = null;
    }
    // Aborting on unmount only stops client work, not the server upload.
    if (!controller.signal.aborted) onUploaded(result);
  };
  return {
    start,
    error,
    phase,
    isBusy: phase === "uploading",
    reset: () => {
      if (!active.current) {
        setError(undefined);
        setPhase("idle");
      }
    },
  };
}
