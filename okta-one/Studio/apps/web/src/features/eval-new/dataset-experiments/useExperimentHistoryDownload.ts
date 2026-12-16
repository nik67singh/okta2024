import { useEffect, useRef, useState } from "react";
import { apiClient } from "@/lib/apiClient";
import type { DatasetExperiment } from "@/lib/studioApi/eval-datasets";

export async function fetchExperimentHistory(
  datasetId: string,
  signal: AbortSignal,
  progress: (count: number) => void = () => {},
) {
  const rows: DatasetExperiment[] = [];
  const seen = new Set<string>();
  const limit = 20;
  for (let offset = 0; ; offset += limit) {
    if (signal.aborted) throw new DOMException("Aborted", "AbortError");
    const page = await apiClient.eval.fetchDatasetExperiments(
      datasetId,
      offset,
      limit,
      signal,
    );
    if (signal.aborted) throw new DOMException("Aborted", "AbortError");
    for (const row of page) {
      if (seen.has(row.id)) throw new Error("Repeated experiment in export");
      seen.add(row.id);
      rows.push(row);
    }
    progress(rows.length);
    if (page.length < limit) return rows;
  }
}

export function experimentHistoryCsv(rows: DatasetExperiment[]) {
  const cell = (value: unknown) => {
    const text = value == null ? "" : String(value);
    const safe =
      typeof value === "string" && /^[\s]*[=+@-]/.test(text)
        ? `'${text}`
        : text;
    return `"${safe.replaceAll('"', '""')}"`;
  };
  return [
    [
      "experiment_id",
      "eval_id",
      "name",
      "description",
      "created_at",
      "run_by",
      "status",
      "agent_ids",
      "agents",
      "evaluation_metrics",
      "routing_accuracy",
      "correctness",
      "hallucination_rate",
      "routing_delta",
      "correctness_delta",
      "hallucination_delta",
    ],
    ...rows.map((row) => {
      const metrics = row.status === "running" ? undefined : row.metrics;
      const delta =
        row.previous_eval_id && row.status !== "running"
          ? row.delta
          : undefined;
      return [
        row.id,
        row.eval_id,
        row.name,
        row.description,
        row.start_time,
        row.created_by,
        row.status,
        row.skill_ids?.join("; "),
        row.skill_names?.join("; "),
        row.eval_type,
        metrics?.routing_accuracy,
        metrics?.correctness,
        metrics?.hallucination == null ? undefined : 1 - metrics.hallucination,
        delta?.routing_accuracy,
        delta?.correctness,
        delta?.hallucination == null ? undefined : -delta.hallucination,
      ];
    }),
  ]
    .map((row) => row.map(cell).join(","))
    .join("\r\n");
}

export function useExperimentHistoryDownload(datasetId: string) {
  const controller = useRef<AbortController | null>(null);
  const [isDownloading, setDownloading] = useState(false);
  const [hasError, setError] = useState(false);
  const [count, setCount] = useState(0);
  useEffect(() => {
    setDownloading(false);
    setError(false);
    setCount(0);
    return () => {
      controller.current?.abort();
      controller.current = null;
    };
  }, [datasetId]);
  const download = async () => {
    if (controller.current) return;
    const request = new AbortController();
    controller.current = request;
    setDownloading(true);
    setError(false);
    setCount(0);
    try {
      const rows = await fetchExperimentHistory(
        datasetId,
        request.signal,
        setCount,
      );
      if (request.signal.aborted)
        throw new DOMException("Aborted", "AbortError");
      const url = URL.createObjectURL(
        new Blob([experimentHistoryCsv(rows)], {
          type: "text/csv;charset=utf-8",
        }),
      );
      const link = document.createElement("a");
      link.href = url;
      link.download = `dataset-${datasetId}-experiments.csv`;
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      if (!request.signal.aborted) setError(true);
    } finally {
      if (controller.current === request) controller.current = null;
      if (!request.signal.aborted) setDownloading(false);
    }
  };
  return { download, isDownloading, hasError, count };
}
