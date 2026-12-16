"use client";

import { useEffect, useRef, useState } from "react";
import {
  useIsMutating,
  useMutation,
  useMutationState,
  useQueryClient,
} from "@tanstack/react-query";
import { apiClient } from "@/lib/apiClient";
import {
  isTerminalRun,
  useStoredExperiment,
  useClearFinishedExperiment,
} from "./active-experiment-storage";

export function useDatasetRunState(datasetId: string, serverEvalId?: string) {
  const stored = useStoredExperiment(datasetId);
  const [finished, setFinished] = useState<string[]>([]);
  const candidates = [stored?.evalId, serverEvalId].filter((id): id is string =>
    Boolean(id && !finished.includes(id)),
  );
  const evalId = candidates[0];
  const query = apiClient.eval.useRunStatus(evalId ?? "", Boolean(evalId));
  const status = query.data?.status;
  const terminal = isTerminalRun(status);
  useClearFinishedExperiment(evalId ?? "", status);
  const cache = useQueryClient();
  const refreshed = useRef<string | undefined>(undefined);
  const refresh = async () => {
    await Promise.all([
      cache.invalidateQueries({
        queryKey: ["studio", "eval", "status", evalId],
      }),
      cache.invalidateQueries({ queryKey: ["studio", "eval", "datasets"] }),
      cache.invalidateQueries({
        queryKey: ["studio", "eval", "experiments", datasetId],
      }),
    ]);
  };
  useEffect(() => {
    if (!evalId || !terminal || refreshed.current === evalId) return;
    refreshed.current = evalId;
    setFinished((previous) => [...previous, evalId]);
    void cache.invalidateQueries({ queryKey: ["studio", "eval", "datasets"] });
    void cache.invalidateQueries({
      queryKey: ["studio", "eval", "experiments", datasetId],
    });
  }, [cache, datasetId, evalId, terminal]);
  const mutationKey = ["studio", "eval", "cancel", evalId];
  const pending = useIsMutating({ mutationKey });
  const accepted = useMutationState({
    filters: { mutationKey, status: "success" },
  });
  const cancellation = useMutation({
    mutationKey,
    mutationFn: () => apiClient.eval.cancelRun(evalId!),
    onSuccess: refresh,
  });
  const isLocked = Boolean(
    evalId && (!terminal || candidates.some((id) => id !== evalId)),
  );
  const isCancelling =
    isLocked && (status === "cancelling" || pending > 0 || accepted.length > 0);
  return {
    evalId,
    query,
    isLocked,
    isCancelling,
    cancellation,
    canCancel:
      isLocked && !terminal && Boolean(query.data?.permissions?.canCancel),
    cancel: () => {
      if (
        evalId &&
        isLocked &&
        !terminal &&
        query.data?.permissions?.canCancel &&
        !isCancelling &&
        cache.isMutating({ mutationKey }) === 0
      )
        cancellation.mutate();
    },
  };
}
export type DatasetRunState = ReturnType<typeof useDatasetRunState>;
