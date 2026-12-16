import {
  EVAL_PASS_CRITERIA,
  EXPERIMENT_STATUS,
  type ExperimentStatus,
} from "@/types/studio-status";
import type { DatasetExperiment } from "./studioApi/eval-datasets";

export function computeExperimentStatus(
  experiment: Pick<DatasetExperiment, "status" | "metrics">,
): ExperimentStatus {
  switch (experiment.status) {
    case "running":
    case "queued":
    case "pending":
      return EXPERIMENT_STATUS.running;
    case "cancelling":
      return EXPERIMENT_STATUS.cancelling;
    case "error":
    case "failed":
      return EXPERIMENT_STATUS.error;
    case "cancelled":
      return EXPERIMENT_STATUS.cancelled;
    case "completed":
    case "done":
      break;
    default:
      return EXPERIMENT_STATUS.notScored;
  }
  const metrics = experiment.metrics;
  if (
    !metrics ||
    [metrics.routing_accuracy, metrics.correctness, metrics.hallucination].some(
      (score) =>
        score == null || !Number.isFinite(score) || score < 0 || score > 1,
    )
  )
    return EXPERIMENT_STATUS.notScored;

  // The API hallucination score measures clean responses, not hallucination rate.
  return metrics.routing_accuracy! >= EVAL_PASS_CRITERIA.routing &&
    metrics.correctness! >= EVAL_PASS_CRITERIA.correctness &&
    metrics.hallucination! > 1 - EVAL_PASS_CRITERIA.hallucinationRate
    ? EXPERIMENT_STATUS.pass
    : EXPERIMENT_STATUS.fail;
}
