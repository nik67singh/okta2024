import { computeExperimentStatus } from "./experiment-status";
import { EXPERIMENT_STATUS } from "@/types/studio-status";

const metrics = {
  routing_accuracy: 0.8,
  correctness: 0.8,
  hallucination: 0.81,
};

it("passes only when all three thresholds are satisfied", () => {
  expect(computeExperimentStatus({ status: "completed", metrics })).toBe(
    EXPERIMENT_STATUS.pass,
  );
});

it.each([
  { ...metrics, routing_accuracy: 0.79 },
  { ...metrics, correctness: 0.79 },
  { ...metrics, hallucination: 0.8 },
])("fails a completed evaluation below any target", (metrics) => {
  expect(computeExperimentStatus({ status: "completed", metrics })).toBe(
    EXPERIMENT_STATUS.fail,
  );
});

it.each([
  undefined,
  {},
  { ...metrics, correctness: null },
  { ...metrics, correctness: NaN },
  { ...metrics, correctness: 2 },
])("does not fabricate a result from missing or invalid scores", (metrics) => {
  expect(computeExperimentStatus({ status: "completed", metrics })).toBe(
    EXPERIMENT_STATUS.notScored,
  );
});

it.each([
  ["running", EXPERIMENT_STATUS.running],
  ["queued", EXPERIMENT_STATUS.running],
  ["cancelling", EXPERIMENT_STATUS.cancelling],
  ["error", EXPERIMENT_STATUS.error],
  ["failed", EXPERIMENT_STATUS.error],
  ["cancelled", EXPERIMENT_STATUS.cancelled],
  ["unknown", EXPERIMENT_STATUS.notScored],
])("preserves lifecycle state %s regardless of scores", (status, expected) => {
  expect(computeExperimentStatus({ status, metrics })).toBe(expected);
});
