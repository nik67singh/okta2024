"use client";

import { useState, useEffect, useCallback } from "react";
import { apiClient } from "@/lib/apiClient";

// The experiments endpoint (/datasets/{id}/experiments) caps its page at this
// many rows, so a session_count backfilled from that response is a lower bound
// once it reaches the cap — surfaced to the UI via `session_count_capped`.
export const EXPERIMENTS_PAGE_LIMIT = 50;

export interface Dataset {
  id: string;
  name: string;
  description: string;
  example_count: number;
  // null = not computed at list time (resolved lazily when a dataset is
  // selected and its experiments load). Avoids N serial LangSmith calls.
  session_count: number | null;
  // true when session_count hit EXPERIMENTS_PAGE_LIMIT and is therefore a
  // lower bound (display as "50+") rather than an exact total.
  session_count_capped?: boolean;
}

export interface Experiment {
  id: string;
  name: string;
  start_time: string | null;
  run_count: number | null;
  test_run_number: number | null;
}

export interface ExperimentResult {
  session_id: string;
  total_runs: number;
  completed_runs: number;
  metrics: Record<string, number | null>;
}

export type UseEvalSelectionResult = {
  datasets: Dataset[];
  selectedDataset: string;
  setSelectedDataset: (id: string) => void;
  experiments: Experiment[];
  selectedExperiments: string[];
  setSelectedExperiments: (ids: string[]) => void;
  toggleExperiment: (id: string) => void;
  results: Record<string, ExperimentResult>;
  loadingDatasets: boolean;
  loadingExperiments: boolean;
  loadingResults: Set<string>;
  error: string | null;
  refetchDatasets: () => void;
};

// Owns dataset/experiment/result selection state at a level shared by both
// the Eval Results Metrics and Eval Diagnostics page tabs, so switching
// between them (which remounts each tab's component) doesn't reset the
// user's current selection.
// `enabled` gates the (slow) initial dataset fetch — pass false while the user
// is on a non-eval tab so landing on the Test page doesn't pay the LangSmith
// round-trip until an eval tab is actually opened. Defaults to true for
// standalone consumers that mount this hook only when eval UI is shown.
export function useEvalSelection(
  enabled: boolean = true,
): UseEvalSelectionResult {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [selectedDataset, setSelectedDataset] = useState("");
  const [experiments, setExperiments] = useState<Experiment[]>([]);
  const [selectedExperiments, setSelectedExperiments] = useState<string[]>([]);
  const [results, setResults] = useState<Record<string, ExperimentResult>>({});

  // Starts false: nothing is loading until the first (enabled) fetch fires.
  const [loadingDatasets, setLoadingDatasets] = useState(false);
  const [loadingExperiments, setLoadingExperiments] = useState(false);
  const [loadingResults, setLoadingResults] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [fetched, setFetched] = useState(false);

  const fetchDatasets = useCallback(async () => {
    setLoadingDatasets(true);
    setError(null);
    try {
      const data = (await apiClient.eval.listDatasets()) as Dataset[];
      // Sort by example_count (returned inline by the list) — session_count is
      // no longer computed at list time (see eval_routes.eval_list_datasets).
      setDatasets([...data].sort((a, b) => b.example_count - a.example_count));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load datasets");
    } finally {
      setLoadingDatasets(false);
      // Mark as attempted even on failure, so the lazy effect below doesn't
      // re-fire on every re-render (an infinite retry loop against a failing
      // endpoint). The error surfaces once; refetchDatasets() is the manual retry.
      setFetched(true);
    }
  }, []);

  // Fetch once, lazily, the first time the hook is enabled (e.g. the user opens
  // an eval tab). `fetched` is set in fetchDatasets' finally (success OR
  // failure), so this never loops on error. refetchDatasets bypasses the guard.
  useEffect(() => {
    if (enabled && !fetched) {
      fetchDatasets();
    }
  }, [enabled, fetched, fetchDatasets]);

  useEffect(() => {
    if (!selectedDataset) {
      setExperiments([]);
      setSelectedExperiments([]);
      setResults({});
      return;
    }
    let cancelled = false;

    async function load() {
      setLoadingExperiments(true);
      setError(null);
      try {
        // Request the backend's max page size so the backfilled run count is
        // as accurate as possible; when it hits the cap the count is a lower
        // bound (surfaced as "50+" via session_count_capped).
        const data = (await apiClient.eval.datasetExperiments({
          datasetId: selectedDataset,
          params: { limit: EXPERIMENTS_PAGE_LIMIT },
        })) as Experiment[];
        if (!cancelled) {
          setExperiments(data);
          // Lazily backfill the run count for this dataset now that we know it,
          // so the dropdown/card labels populate on selection.
          const capped = data.length >= EXPERIMENTS_PAGE_LIMIT;
          setDatasets((prev) =>
            prev.map((d) =>
              d.id === selectedDataset
                ? {
                    ...d,
                    session_count: data.length,
                    session_count_capped: capped,
                  }
                : d,
            ),
          );
          setSelectedExperiments([]);
          setResults({});
          if (data.length >= 2) {
            setSelectedExperiments([data[0].id, data[1].id]);
          } else if (data.length === 1) {
            setSelectedExperiments([data[0].id]);
          }
        }
      } catch (err) {
        if (!cancelled)
          setError(
            err instanceof Error ? err.message : "Failed to load experiments",
          );
      } finally {
        if (!cancelled) setLoadingExperiments(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [selectedDataset]);

  useEffect(() => {
    const toFetch = selectedExperiments.filter((id) => !results[id]);
    if (toFetch.length === 0) return;

    setLoadingResults((prev) => new Set([...prev, ...toFetch]));

    Promise.all(
      toFetch.map(async (sessionId) => {
        try {
          const data = (await apiClient.eval.results({
            sessionId,
          })) as ExperimentResult;
          return { sessionId, data };
        } catch {
          return null;
        }
      }),
    ).then((fetched) => {
      const newResults: Record<string, ExperimentResult> = {};
      for (const item of fetched) {
        if (item) newResults[item.sessionId] = item.data;
      }
      setResults((prev) => ({ ...prev, ...newResults }));
      setLoadingResults((prev) => {
        const next = new Set(prev);
        for (const id of toFetch) next.delete(id);
        return next;
      });
    });
  }, [selectedExperiments, results]);

  const toggleExperiment = useCallback((id: string) => {
    setSelectedExperiments((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    );
  }, []);

  return {
    datasets,
    selectedDataset,
    setSelectedDataset,
    experiments,
    selectedExperiments,
    setSelectedExperiments,
    toggleExperiment,
    results,
    loadingDatasets,
    loadingExperiments,
    loadingResults,
    error,
    refetchDatasets: fetchDatasets,
  };
}
