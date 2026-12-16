import { Box, Status } from "@okta/odyssey-react-mui";
import { DottedSpinner } from "@/components/common/feedback";
import Tooltip from "@mui/material/Tooltip";
import { EVAL_STATUS, EXPERIMENT_STATUS } from "@/types/studio-status";
import { computeExperimentStatus } from "@/lib/experiment-status";
import { detailText as t, formatScore } from "./detail-utils";
import type { DatasetExperiment } from "@/lib/studioApi/eval-datasets";
import { DetailMissingValue } from "./DetailTableFeedback";
import {
  READY_ROUTING_MIN,
  READY_CORRECTNESS_MIN,
  READY_HALLUCINATION_MAX,
} from "@/features/test/eval-insights";

export function ExperimentResult({
  experiment,
}: {
  experiment: DatasetExperiment;
}) {
  const status = computeExperimentStatus(experiment);
  if (
    status === EXPERIMENT_STATUS.running ||
    status === EXPERIMENT_STATUS.cancelling
  ) {
    const isCancelling = status === EXPERIMENT_STATUS.cancelling;
    const hasProgress =
      !isCancelling &&
      Number.isInteger(experiment.completed) &&
      Number.isInteger(experiment.total) &&
      experiment.completed != null &&
      experiment.total != null &&
      experiment.total > 0 &&
      experiment.completed >= 0 &&
      experiment.completed <= experiment.total;
    const label = hasProgress
      ? t("progress", {
          completed: experiment.completed!,
          total: experiment.total!,
        })
      : t(
          isCancelling
            ? "statuses.cancelling"
            : experiment.status === "queued"
              ? "statuses.queued"
              : "statuses.running",
        );
    return (
      <Box
        component="span"
        sx={{
          display: "inline-flex",
          "& > span": {
            display: "inline-flex",
            alignItems: "center",
            gap: 1,
            borderRadius: 1,
            "&:focus-visible": {
              outline: "2px solid currentColor",
              outlineOffset: "2px",
            },
          },
        }}
      >
        <Tooltip
          describeChild
          title={t(isCancelling ? "statuses.cancelling" : "statuses.running")}
        >
          <span tabIndex={0}>
            <DottedSpinner />
            <span>{label}</span>
          </span>
        </Tooltip>
      </Box>
    );
  }
  if (
    status === EXPERIMENT_STATUS.error ||
    status === EXPERIMENT_STATUS.cancelled
  ) {
    return (
      <Status
        label={t("failed")}
        severity="error"
      />
    );
  }
  if (status === EXPERIMENT_STATUS.notScored) return <DetailMissingValue />;
  const passed = status === EXPERIMENT_STATUS.pass;
  return (
    <Status
      label={t(passed ? "passed" : "failed")}
      severity={passed ? "success" : "error"}
    />
  );
}

export function ExperimentMetrics({
  experiment,
  metric,
}: {
  experiment: DatasetExperiment;
  metric: "routing_accuracy" | "correctness" | "hallucination";
}) {
  const score = experiment.metrics?.[metric];
  if (experiment.status === EVAL_STATUS.running || score == null)
    return <DetailMissingValue />;
  const passed =
    metric === "hallucination"
      ? score > 1 - READY_HALLUCINATION_MAX
      : score >=
        (metric === "routing_accuracy"
          ? READY_ROUTING_MIN
          : READY_CORRECTNESS_MIN);
  const delta = experiment.previous_eval_id
    ? experiment.delta?.[metric]
    : undefined;
  const displayedDelta =
    delta == null
      ? undefined
      : (metric === "hallucination" ? -delta : delta) * 100;
  const deltaText =
    displayedDelta == null
      ? undefined
      : new Intl.NumberFormat(undefined, {
          maximumFractionDigits: 1,
          signDisplay: "exceptZero",
        }).format(displayedDelta);
  return (
    <Box
      component="span"
      sx={{ color: passed ? "success.main" : "error.main" }}
    >
      {formatScore(score, metric === "hallucination")}
      {deltaText != null && (
        <Box
          component="span"
          sx={{ display: "block", color: "text.secondary" }}
        >
          {t("metricDelta", { value: deltaText })}
        </Box>
      )}
    </Box>
  );
}
