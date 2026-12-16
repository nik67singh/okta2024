import type { ExperimentResultRow } from "@/lib/studioApi/eval-datasets";
import { EVAL_PASS_CRITERIA } from "@/types/studio-status";

export function meetsTarget(
  value: number,
  metric: "routing" | "correctness" | "hallucination",
) {
  return metric === "hallucination"
    ? value < EVAL_PASS_CRITERIA.hallucinationRate - Number.EPSILON
    : value >= EVAL_PASS_CRITERIA[metric];
}

export const average = (values: (number | null | undefined)[]) => {
  const scored = values.filter((value): value is number => value != null);
  return scored.length
    ? scored.reduce((sum, value) => sum + value, 0) / scored.length
    : undefined;
};
export const hallucinationRate = (faithfulness: number | null | undefined) =>
  faithfulness == null ? undefined : 1 - faithfulness;
export const failureKeys = [
  "execution",
  "routing",
  "retrieval",
  "refusal",
  "unsupported",
  "lowCorrectness",
  "highHallucination",
] as const;
export type FailureKey = (typeof failureKeys)[number];
export function failures(row: ExperimentResultRow): FailureKey[] {
  if (row.error) return ["execution"];
  return [
    ...(row.match === false ? ["routing" as const] : []),
    ...(row.is_retrieval_gap === true ? ["retrieval" as const] : []),
    ...(row.is_safety_refusal === true ? ["refusal" as const] : []),
    ...(row.unsupported_claim_count != null && row.unsupported_claim_count >= 2
      ? ["unsupported" as const]
      : []),
    ...(row.correctness_score != null &&
    !meetsTarget(row.correctness_score, "correctness")
      ? ["lowCorrectness" as const]
      : []),
    ...(row.hallucination_score != null &&
    !meetsTarget(1 - row.hallucination_score, "hallucination")
      ? ["highHallucination" as const]
      : []),
  ];
}
export function agentPerformance(rows: ExperimentResultRow[], pool: string[]) {
  const names = [
    ...new Set([
      ...pool,
      ...rows
        .map((row) => row.expected_skill)
        .filter((name): name is string => Boolean(name)),
    ]),
  ];
  return names
    .map((name) => {
      const questions = rows.filter((row) => row.expected_skill === name);
      const scored = questions.filter((row) => !row.error);
      return {
        name,
        questions: questions.length,
        routing: average(
          questions.map((row) =>
            row.match == null ? (row.error ? 0 : undefined) : Number(row.match),
          ),
        ),
        correctness: average(scored.map((row) => row.correctness_score)),
        hallucination: hallucinationRate(
          average(scored.map((row) => row.hallucination_score)),
        ),
        errors: questions.filter((row) => Boolean(row.error)).length,
      };
    })
    .sort((a, b) => Number(a.questions === 0) - Number(b.questions === 0));
}
export const csvCell = (value: string) =>
  `"${(/^[=+@\-\t\r]/.test(value) ? "'" : "") + value.replaceAll('"', '""')}"`;
export function resultsCsv(rows: ExperimentResultRow[]) {
  return [
    [
      "question",
      "expected_skill",
      "routed_skill",
      "match",
      "agent_answer",
      "reference_answer",
      "correctness_score",
      "hallucination_rate",
      "unsupported_claim_count",
      "error",
      "correctness_reason",
      "hallucination_reason",
      "failure_flags",
      "hitl_prompt",
    ],
    ...rows.map((row) => [
      row.question,
      row.expected_skill,
      row.routed_skills?.join(", ") || row.routed_skill,
      row.match,
      row.agent_answer,
      row.reference_answer,
      row.correctness_score,
      hallucinationRate(row.hallucination_score),
      row.unsupported_claim_count,
      row.error,
      row.correctness_reason,
      row.hallucination_reason,
      failures(row).join("; "),
      row.hitl_response,
    ]),
  ]
    .map((row) =>
      row.map((value) => csvCell(value == null ? "" : String(value))).join(","),
    )
    .join("\r\n");
}
