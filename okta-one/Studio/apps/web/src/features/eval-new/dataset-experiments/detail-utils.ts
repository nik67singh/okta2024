import type { DatasetQuestion } from "@/lib/apiClient";
import { translate } from "@/locales/translator";
import type { EvalDataset } from "@/lib/studioApi/eval-datasets";
import { isTerminalRun } from "../shared/active-experiment-storage";
import { percent } from "../experiment-detail/translations";
import { formatDateTime } from "@/lib/format-date-time";

export function datasetActiveEvalId(dataset: EvalDataset) {
  // A server that lists active_runs already says which run is the caller's own (active_run). Another
  // person's run on the same dataset must not lock the caller out, so the previews are not consulted.
  if (dataset.active_runs) return dataset.active_run?.eval_id || undefined;
  return (
    dataset.active_run?.eval_id ||
    dataset.experiments?.find((row) => row.status && !isTerminalRun(row.status))
      ?.eval_id
  );
}

export const detailText = (
  key: string,
  values?: Record<string, string | number>,
) => translate(`studio.evalNew.datasetDetail.${key}`, values);

const firstText = (...values: unknown[]) =>
  values.find(
    (value): value is string => typeof value === "string" && value.length > 0,
  ) ?? "";

export function questionFields(question: DatasetQuestion) {
  const { inputs, outputs, metadata } = question;
  const message: unknown = Array.isArray(inputs?.messages)
    ? inputs.messages[0]
    : undefined;
  const content =
    message && typeof message === "object" && "content" in message
      ? message.content
      : message;
  return {
    input: firstText(content, inputs?.question, inputs?.input),
    expectedOutput: firstText(
      outputs?.expected_answer,
      outputs?.expected_output,
      outputs?.output,
      outputs?.reference_answer,
    ),
    expectedSkill: firstText(metadata?.expected_skill, outputs?.expected_skill),
  };
}

export function questionsCsv(questions: DatasetQuestion[]) {
  const cell = (value: string) => {
    // Prevent spreadsheet formula execution when opening downloaded CSVs.
    const safe = /^[\s]*[=+@-]/.test(value) ? `'${value}` : value;
    return `"${safe.replaceAll('"', '""')}"`;
  };
  return [
    "input,expected_output,expected_skill",
    ...questions.map((question) => {
      const fields = questionFields(question);
      return [fields.input, fields.expectedOutput, fields.expectedSkill]
        .map(cell)
        .join(",");
    }),
  ].join("\r\n");
}

export function formatDate(value?: string | null) {
  return formatDateTime(value, detailText("missing"));
}

export function formatScore(value?: number | null, invert = false) {
  return value == null
    ? detailText("missing")
    : percent(invert ? 1 - value : value);
}
