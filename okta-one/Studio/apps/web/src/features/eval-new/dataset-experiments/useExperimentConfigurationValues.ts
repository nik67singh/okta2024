import { apiClient } from "@/lib/apiClient";
import type { DatasetExperiment } from "@/lib/studioApi/eval-datasets";
import { EVAL_METHOD_VALUES } from "@/types/studio-status";
import { newExperimentText } from "../new-experiment/translations";

function evaluationMethodLabel(value?: string | null) {
  const method = EVAL_METHOD_VALUES.find((entry) => entry === value);
  return method ? newExperimentText.method(method) : undefined;
}

// An experiment's evaluation method and tested skills come from the list payload when it carries
// them and from a per-run lookup when it does not. The table cell and the expanded row both read
// this, so the row shows exactly the values the cell resolved, in full.
//
// `field` says which of the two the caller needs, so the per-run lookup only runs when the field
// being shown is missing from the list payload. Without it (the expanded row shows both) it runs
// when either is missing.
export function useExperimentConfigurationValues(
  experiment: DatasetExperiment,
  field?: "metrics" | "agents",
) {
  const needsConfiguration =
    field === "metrics"
      ? !experiment.eval_type
      : field === "agents"
        ? !experiment.skill_ids
        : !experiment.eval_type || !experiment.skill_ids;
  const query = apiClient.eval.useExperimentConfiguration(
    experiment.eval_id ?? undefined,
    needsConfiguration,
  );
  const config = query.data;
  const method = evaluationMethodLabel(
    experiment.eval_type ?? config?.eval_type,
  );
  const ids = experiment.skill_ids ?? config?.skill_ids;
  const names = experiment.skill_ids
    ? experiment.skill_names
    : config?.skill_ids
      ? config.skill_names
      : experiment.skill_names;
  // A skill without a name falls back to its id, so nothing is shown blank.
  const skillLabels = ids?.length
    ? ids.map((id, index) => names?.[index] || id)
    : (names ?? []);
  return { method, ids, names, skillLabels };
}
