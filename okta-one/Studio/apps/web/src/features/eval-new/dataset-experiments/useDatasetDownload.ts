import { useEffect, useRef, useState } from "react";
import { apiClient } from "@/lib/apiClient";
import type { DatasetQuestion } from "@/lib/apiClient";
import { questionsCsv } from "./detail-utils";

export async function fetchDownloadQuestions(
  datasetId: string,
  signal: AbortSignal,
) {
  const questions: DatasetQuestion[] = [];
  const seen = new Set<string>();
  const limit = 100;
  for (let offset = 0; ; offset += limit) {
    if (signal.aborted) throw new DOMException("Aborted", "AbortError");
    const page = await apiClient.eval.questions({
      datasetId,
      params: { offset, limit },
      signal,
    });
    // A repeated page must fail rather than loop forever or export incomplete data.
    for (const question of page) {
      if (seen.has(question.id)) throw new Error("Repeated question in export");
      seen.add(question.id);
      questions.push(question);
    }
    if (page.length < limit) return questions;
  }
}

export function useDatasetDownload(datasetId: string) {
  const controller = useRef<AbortController | null>(null);
  const [isDownloading, setDownloading] = useState(false);
  const [hasError, setError] = useState(false);
  useEffect(() => () => controller.current?.abort(), []);
  const download = async () => {
    if (controller.current) return;
    const request = new AbortController();
    controller.current = request;
    setDownloading(true);
    setError(false);
    try {
      const questions = await fetchDownloadQuestions(datasetId, request.signal);
      if (request.signal.aborted)
        throw new DOMException("Aborted", "AbortError");
      const url = URL.createObjectURL(
        new Blob([questionsCsv(questions)], { type: "text/csv;charset=utf-8" }),
      );
      const link = document.createElement("a");
      link.href = url;
      link.download = `dataset-${datasetId}.csv`;
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      if (!request.signal.aborted) setError(true);
    } finally {
      controller.current = null;
      if (!request.signal.aborted) setDownloading(false);
    }
  };
  return { download, isDownloading, hasError };
}
