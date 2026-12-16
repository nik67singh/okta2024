"use client";

import { useEffect, useState } from "react";

export const ACTIVE_EXPERIMENT_STORAGE_KEY = "studio.eval.activeEvalId";
const changedEvent = "studio:active-experiments-changed";
export type StoredExperiment = { datasetId: string; evalId: string };
export const isTerminalRun = (status?: string) =>
  Boolean(
    status &&
    ["completed", "error", "cancelled", "failed", "done"].includes(status),
  );

function readRuns(): StoredExperiment[] {
  try {
    const value: unknown = JSON.parse(
      window.localStorage.getItem(ACTIVE_EXPERIMENT_STORAGE_KEY) ?? "null",
    );
    const values: unknown[] = Array.isArray(value) ? value : [value];
    return values.filter((run): run is StoredExperiment =>
      Boolean(
        run &&
        typeof run === "object" &&
        "datasetId" in run &&
        typeof run.datasetId === "string" &&
        run.datasetId &&
        "evalId" in run &&
        typeof run.evalId === "string" &&
        run.evalId,
      ),
    );
  } catch {
    return [];
  }
}

export function readActiveExperiment(
  datasetId?: string,
): StoredExperiment | undefined {
  return readRuns().find((run) => !datasetId || run.datasetId === datasetId);
}

function writeRuns(runs: StoredExperiment[]) {
  try {
    if (runs.length)
      window.localStorage.setItem(
        ACTIVE_EXPERIMENT_STORAGE_KEY,
        JSON.stringify(runs),
      );
    else window.localStorage.removeItem(ACTIVE_EXPERIMENT_STORAGE_KEY);
    window.dispatchEvent(new Event(changedEvent));
  } catch {
    /* Storage availability must not affect an accepted run. */
  }
}

export function useStoredExperiment(datasetId: string) {
  const [run, setRun] = useState<StoredExperiment>();
  useEffect(() => {
    const update = () => setRun(readActiveExperiment(datasetId));
    update();
    window.addEventListener("storage", update);
    window.addEventListener(changedEvent, update);
    return () => {
      window.removeEventListener("storage", update);
      window.removeEventListener(changedEvent, update);
    };
  }, [datasetId]);
  return run?.datasetId === datasetId ? run : undefined;
}

export function persistActiveExperiment(evalId: string, datasetId: string) {
  writeRuns([
    ...readRuns().filter((run) => run.datasetId !== datasetId),
    { datasetId, evalId },
  ]);
}

export function useClearFinishedExperiment(evalId: string, status?: string) {
  useEffect(() => {
    if (isTerminalRun(status)) {
      const runs = readRuns();
      if (runs.some((run) => run.evalId === evalId))
        writeRuns(runs.filter((run) => run.evalId !== evalId));
    }
  }, [evalId, status]);
}
