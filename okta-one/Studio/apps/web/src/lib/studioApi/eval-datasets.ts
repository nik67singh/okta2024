import { z } from "zod";

export const parseStartedEval = (data: unknown) =>
  z.object({ eval_id: z.string().trim().min(1) }).parse(data);

// The generated list operation returns unknown; validate its wire data here.
const datasetSchema = z
  .object({
    id: z.string().min(1),
    name: z.string().nullish(),
    description: z.string().nullish(),
    example_count: z.number().int().nonnegative().nullish(),
    experiment_count: z.number().int().nonnegative().nullish(),
    session_count: z.number().int().nonnegative().nullish(),
    last_run_at: z.string().nullish(),
    last_run_by: z.string().nullish(),
    uploaded_by: z.string().nullish(),
    uploaded_at: z.string().nullish(),
    updated_at: z.string().nullish(),
    created_at: z.string().nullish(),
    active_run: z.object({ eval_id: z.string() }).nullish(),
    // Every live run on the dataset, by anyone. Sent by a server that runs experiments on the queue,
    // where several people can run one dataset at once; active_run is then only the caller's own.
    active_runs: z
      .array(
        z
          .object({
            eval_id: z.string(),
            status: z.string().nullish(),
            created_by: z.string().nullish(),
          })
          .passthrough(),
      )
      .nullish(),
    experiments: z.lazy(() => z.array(experimentPreviewSchema)).nullish(),
    my_latest_experiment: z.lazy(() => experimentPreviewSchema).nullish(),
  })
  .passthrough();

export type EvalDataset = z.infer<typeof datasetSchema>;
const score = z.number().finite().min(0).max(1).nullish();
const metricsSchema = z.object({
  routing_accuracy: score,
  correctness: score,
  hallucination: score,
});
const deltaScore = z.number().finite().min(-1).max(1).nullish();
const experimentSchema = z
  .object({
    id: z.string().min(1),
    eval_id: z.string().min(1).nullish(),
    name: z.string().nullish(),
    description: z.string().nullish(),
    eval_type: z.string().nullish(),
    skill_ids: z.array(z.string()).nullish(),
    start_time: z.string().nullish(),
    run_count: z.number().int().nonnegative().nullish(),
    status: z.string().nullish(),
    total: z.number().int().nonnegative().nullish(),
    completed: z.number().int().nonnegative().nullish(),
    created_by: z.string().nullish(),
    skill_names: z.array(z.string()).nullish(),
    metrics: metricsSchema.nullish(),
    previous_eval_id: z.string().min(1).nullish(),
    delta: z
      .object({
        routing_accuracy: deltaScore,
        correctness: deltaScore,
        hallucination: deltaScore,
      })
      .nullish(),
  })
  .passthrough();
export const parseDatasetExperiments = (data: unknown) =>
  z.array(experimentSchema).parse(data);
export type DatasetExperiment = z.infer<typeof experimentSchema>;
const experimentPreviewSchema = experimentSchema.extend({
  id: z.string().min(1).nullish(),
  eval_id: z.string().min(1),
  created_at: z.string().nullish(),
});
export type DatasetExperimentPreview = z.infer<typeof experimentPreviewSchema>;
const questionSchema = z.object({
  id: z.string().min(1),
  inputs: z.record(z.unknown()).nullish(),
  outputs: z.record(z.unknown()).nullish(),
  metadata: z.record(z.unknown()).nullish(),
});
export type DatasetQuestion = z.infer<typeof questionSchema>;
export const parseDatasetQuestions = (data: unknown) =>
  z.array(questionSchema).parse(data);
// The agent names a dataset's examples expect, read across the whole dataset (BTGAI-3472).
export const parseExpectedSkills = (data: unknown) =>
  z.object({ skill_names: z.array(z.string()) }).parse(data);
export const parseExperimentMetrics = (data: unknown) =>
  z
    .object({
      total_runs: z.number().int().nonnegative().optional(),
      completed_runs: z.number().int().nonnegative().optional(),
      routing_pool: z.array(z.string()).optional(),
      metrics: metricsSchema,
    })
    .parse(data);

const checklistSchema = z.array(
  z.object({
    label: z.string(),
    // A status this client does not know is read as neutral instead of failing the whole page.
    status: z.string(),
    note: z.string().nullish(),
  }),
);
export type ChecklistItem = z.infer<typeof checklistSchema>[number];
const resultRowSchema = z.object({
  question: z.string(),
  expected_skill: z.string().nullish(),
  routed_skill: z.string().nullish(),
  routed_skills: z.array(z.string()).nullish(),
  match: z.boolean().nullish(),
  agent_answer: z.string().nullish(),
  reference_answer: z.string().nullish(),
  correctness_score: score,
  hallucination_score: score,
  correctness_reason: z.string().nullish(),
  hallucination_reason: z.string().nullish(),
  unsupported_claim_count: z.number().int().nonnegative().nullish(),
  is_retrieval_gap: z.boolean().nullish(),
  is_safety_refusal: z.boolean().nullish(),
  hitl_interrupted: z.boolean().nullish(),
  // The question or approval prompt the run paused on; empty when it ran to completion.
  hitl_response: z.string().nullish(),
  error: z.string().nullish(),
  run_id: z.string().nullish(),
  // The judges' reasoning as checklist items (BTGAI-3335). Absent on older runs, or when the
  // structuring step failed; the drawer then shows the plain text.
  correctness_checklist: checklistSchema.nullish(),
  hallucination_checklist: checklistSchema.nullish(),
  // The conversation thread this question ran on, shown in the question detail drawer.
  thread_id: z.string().nullish(),
  // The 2-turn HITL run: the follow-up the evaluation sent, and the gate the agent reached.
  followup_message: z.string().nullish(),
  hitl_turn: z.number().int().nonnegative().nullish(),
  turn2_hitl_type: z.string().nullish(),
  turn2_hitl_form: z.string().nullish(),
  turn1_routed_skills: z.array(z.string()).nullish(),
  turn2_routed_skills: z.array(z.string()).nullish(),
  citations: z
    .array(z.object({ uri: z.string().nullish(), title: z.string().nullish() }))
    .nullish(),
  kendra_context: z
    .object({
      context_text: z.string().nullish(),
      source_docs: z.array(z.unknown()).nullish(),
    })
    .nullish(),
});
export const parseExperimentDetails = (data: unknown) =>
  z
    .object({
      session_id: z.string().min(1),
      total_runs: z.number().int().nonnegative(),
      // How the run was evaluated ("hitl_2turn", "routing_quality", ...). The question drawer picks
      // its layout from this, not from what the dataset's rows happen to contain.
      eval_type: z.string().nullish(),
      routing_pool: z.array(z.string()).optional(),
      skill_error_counts: z.record(z.number().int().nonnegative()).optional(),
      runs: z.array(resultRowSchema),
    })
    .parse(data);
export type ExperimentResultRow = z.infer<typeof resultRowSchema>;
export const parseEvalRunStatus = (data: unknown) =>
  z
    .object({
      eval_id: z.string().min(1),
      experiment_id: z.string().nullish(),
      dataset_id: z.string().nullish(),
      eval_type: z.string().nullish(),
      skill_ids: z.array(z.string()).nullish(),
      skill_names: z.array(z.string()).nullish(),
      description: z.string().nullish(),
      status: z.string(),
      total: z.number().int().nonnegative(),
      completed: z.number().int().nonnegative(),
      permissions: z.object({ canCancel: z.boolean() }).optional(),
    })
    .parse(data);
export const parseEvalCancellation = (data: unknown) =>
  z.object({ status: z.string() }).parse(data);
export const parseEvalDatasets = (data: unknown): EvalDataset[] =>
  z.array(datasetSchema).parse(data);

const uploadedDatasetSchema = z.object({
  dataset_id: z.string().min(1),
  name: z.string(),
  examples_created: z.number().int().nonnegative(),
});
export type UploadedDataset = {
  id: string;
  name: string;
  example_count: number;
};
export const parseUploadedDataset = (data: unknown): UploadedDataset => {
  const result = uploadedDatasetSchema.parse(data);
  return {
    id: result.dataset_id,
    name: result.name,
    example_count: result.examples_created,
  };
};
