"use client";

import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { apiClient, StudioApiError, type EvalDataset } from "@/lib/apiClient";
import type { EvalMethod } from "@/types/studio-status";
import type { AgentSelection } from "./AgentPicker";
import { persistActiveExperiment } from "../shared/active-experiment-storage";

export const STARTED_EXPERIMENT_KEY = ["studio", "eval", "started"] as const;
export type StartedExperiment = { dataset: EvalDataset; evalId: string };
export type StartError = "failed" | "forbidden" | "locked" | "connection";

export function useStartExperiment() {
  const router = useRouter();
  const cache = useQueryClient();
  const pending = useRef(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const [isStarting, setStarting] = useState(false);
  const [error, setError] = useState<StartError>();

  const start = async (
    dataset: EvalDataset,
    method: EvalMethod,
    selection: AgentSelection,
    rerunEvalId?: string,
    description?: string,
  ) => {
    if (pending.current) return;
    pending.current = true;
    setStarting(true);
    setError(undefined);
    let response;
    try {
      response = rerunEvalId
        ? await apiClient.eval.rerun(rerunEvalId)
        : await apiClient.eval.runRouting({
            dataset_id: dataset.id,
            ...(description?.trim() ? { description: description.trim() } : {}),
            eval_type: method,
            all_active: selection.allActive,
            // With all_active the server adds these to the active agents, so the dataset's own
            // draft or staging agent is still tested (BTGAI-4228).
            skill_ids: selection.agents.map((agent) => agent.skill_id),
          });
    } catch (caught) {
      if (!mounted.current) return;
      const status =
        caught instanceof StudioApiError ? caught.status : undefined;
      setError(
        status === 403
          ? "forbidden"
          : status === 409
            ? "locked"
            : status === 428
              ? "connection"
              : "failed",
      );
      pending.current = false;
      setStarting(false);
      return;
    }
    persistActiveExperiment(response.eval_id, dataset.id);
    cache.setQueryData<StartedExperiment>(STARTED_EXPERIMENT_KEY, {
      dataset,
      evalId: response.eval_id,
    });
    cache.setQueriesData<EvalDataset[]>(
      { queryKey: ["studio", "eval", "datasets"] },
      (rows) =>
        rows?.map((row) =>
          row.id === dataset.id
            ? { ...row, active_run: { eval_id: response.eval_id } }
            : row,
        ),
    );
    // A refresh failure must not offer to submit the successful run again. The dataset's
    // experiments list is refreshed too: the new run has to be there when the page opens.
    void Promise.all([
      cache.invalidateQueries({ queryKey: ["studio", "eval", "datasets"] }),
      cache.invalidateQueries({
        queryKey: ["studio", "eval", "experiments", dataset.id],
      }),
    ]).catch(() => undefined);
    if (mounted.current)
      router.push(`/datasets/${encodeURIComponent(dataset.id)}/experiments`);
  };
  const dismissError = () => setError(undefined);
  return { start, isStarting, error, dismissError };
}
