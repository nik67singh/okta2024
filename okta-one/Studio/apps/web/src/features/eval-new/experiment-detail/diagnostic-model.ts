import type { ExperimentResultRow } from "@/lib/studioApi/eval-datasets";
import { agentPerformance, meetsTarget } from "./results-utils";
export { meetsTarget } from "./results-utils";

// Ported from the older features/test/eval-failure-modes.ts heuristic
// (isNotInDocs) — matched against correctness_reason lowercased. Distinguishes
// "retrieved but insufficient" from "nothing retrieved" (empty kendra_context).
const RETRIEVAL_GAP_KWS = [
  "context does not cover",
  "context does not contain",
  "not addressed by the retrieved",
  "retrieved documents don't",
  "retrieved documents do not",
  "no relevant information in the context",
  "context does not address",
];

export const diagnosticKeys = [
  "system",
  "routingGroup",
  "wrongAnswer",
  "noRoute",
  "wrongRoute",
  "qualityGroup",
  "safety",
  "human",
  "retrievalGap",
  "noKnowledge",
  "claims",
] as const;
export type DiagnosticKey = (typeof diagnosticKeys)[number];
export type QuestionSelection = { agent?: string; failure?: DiagnosticKey };

export function diagnosticMatch(
  row: ExperimentResultRow,
  key: DiagnosticKey,
): boolean | undefined {
  switch (key) {
    case "system":
      return Boolean(row.error);
    case "routingGroup":
      return row.match == null ? undefined : !row.match;
    // The expected skill WAS invoked this turn (present in routed_skills[])
    // but didn't produce the final answer (routed_skill differs) — a
    // multi-skill reasoner turn where the expected skill lost out to another.
    case "wrongAnswer":
      return row.routed_skills == null || row.expected_skill == null
        ? undefined
        : row.routed_skills.length > 1 &&
            row.routed_skills.includes(row.expected_skill) &&
            row.routed_skill !== row.expected_skill;
    // No context retrieved at all, or context came back but didn't cover the
    // question (a retrieval-gap keyword match on the judge's reasoning).
    case "noKnowledge": {
      const hasNoContext =
        !row.kendra_context?.context_text?.trim() &&
        !row.kendra_context?.source_docs?.length;
      if (hasNoContext) return true;
      const reason = row.correctness_reason?.toLowerCase() ?? "";
      return RETRIEVAL_GAP_KWS.some((kw) => reason.includes(kw));
    }
    case "noRoute":
      return row.routed_skills == null || row.match == null
        ? undefined
        : !row.match && row.routed_skills.length === 0;
    // A genuine routing miss: a skill DID answer, but it was the wrong one and
    // the expected skill was never invoked at all. Distinct from noRoute
    // (nothing routed) and wrongAnswer (expected WAS invoked but lost out).
    case "wrongRoute":
      return row.routed_skills == null ||
        row.match == null ||
        row.expected_skill == null
        ? undefined
        : !row.match &&
            row.routed_skills.length > 0 &&
            !row.routed_skills.includes(row.expected_skill);
    case "safety":
      return row.is_safety_refusal ?? undefined;
    case "human":
      return row.hitl_interrupted ?? undefined;
    case "retrievalGap":
      return row.is_retrieval_gap ?? undefined;
    case "claims":
      return row.unsupported_claim_count == null
        ? undefined
        : row.unsupported_claim_count >= 2;
    case "qualityGroup": {
      if (row.error) return false;
      if (
        (row.correctness_score != null && row.correctness_score < 0.8) ||
        (row.hallucination_score != null && row.hallucination_score <= 0.8)
      )
        return true;
      return row.correctness_score != null && row.hallucination_score != null
        ? false
        : undefined;
    }
  }
}
export function diagnosticRows(rows: ExperimentResultRow[]) {
  return diagnosticKeys.map((id) => {
    const values = rows.map((row) => diagnosticMatch(row, id));
    return {
      id,
      group: id === "routingGroup" || id === "qualityGroup",
      count: values.some((value) => value != null)
        ? values.filter(Boolean).length
        : undefined,
    };
  });
}
export function questionStatus(row: ExperimentResultRow) {
  if (
    row.error ||
    row.match === false ||
    (row.correctness_score != null &&
      !meetsTarget(row.correctness_score, "correctness")) ||
    (row.hallucination_score != null &&
      !meetsTarget(1 - row.hallucination_score, "hallucination"))
  )
    return "failed";
  if (
    row.match == null ||
    row.correctness_score == null ||
    row.hallucination_score == null
  )
    return "notScored";
  return "success";
}
export function readiness(agent: ReturnType<typeof agentPerformance>[number]) {
  if (agent.questions > 0 && agent.errors === agent.questions)
    return "systemErrors";
  if (
    agent.routing == null ||
    agent.correctness == null ||
    agent.hallucination == null
  )
    return "notScored";
  if (agent.errors > 0) return "hasSystemErrors";
  return meetsTarget(agent.routing, "routing") &&
    meetsTarget(agent.correctness, "correctness") &&
    meetsTarget(agent.hallucination, "hallucination")
    ? "meetsTargets"
    : "belowTargets";
}
export function selectedQuestion(
  row: ExperimentResultRow,
  selection?: QuestionSelection,
) {
  return (
    (!selection?.agent || row.expected_skill === selection.agent) &&
    (!selection?.failure || diagnosticMatch(row, selection.failure) === true)
  );
}
