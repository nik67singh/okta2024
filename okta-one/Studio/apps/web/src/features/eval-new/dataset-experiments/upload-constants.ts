export const MAX_DATASET_BYTES = 10 * 1024 * 1024;
export const MAX_DATASET_QUESTIONS = 500;
// The optional columns the eval runner reads from a question. Any other column is rejected, so it
// cannot be stored and then never used. Keep in step with OPTIONAL_DATASET_COLUMNS in
// apps/api/eval_routes.py.
export const OPTIONAL_DATASET_COLUMNS = [
  "expected_skill",
  "followup_message",
] as const;
