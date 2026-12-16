import type { DataGetDataType } from "@okta/odyssey-react-mui/labs";
import type { ExperimentResultRow } from "@/lib/studioApi/eval-datasets";
import {
  diagnosticKeys,
  diagnosticMatch,
  questionStatus,
  type QuestionSelection,
} from "./diagnostic-model";
import { failures, hallucinationRate } from "./results-utils";

export type QuestionFilters = {
  search: string;
  expected: string[];
  routed: string[];
  routing: string[];
  failure: string[];
};
export const emptyQuestionFilters: QuestionFilters = {
  search: "",
  expected: [],
  routed: [],
  routing: [],
  failure: [],
};
export type QuestionRow = { row: ExperimentResultRow; index: number };

export function filtersForSelection(
  selection: QuestionSelection,
): QuestionFilters {
  return {
    ...emptyQuestionFilters,
    expected: selection.agent ? [selection.agent] : [],
    failure: selection.failure ? [selection.failure] : [],
  };
}

export function routedAgents(row: ExperimentResultRow): string[] {
  return row.routed_skills?.length
    ? row.routed_skills
    : row.routed_skill
      ? [row.routed_skill]
      : [];
}

export function filterQuestions(rows: QuestionRow[], filters: QuestionFilters) {
  const term = filters.search.trim().toLowerCase();
  return rows.filter(({ row }) => {
    if (
      filters.expected.length &&
      !filters.expected.includes(row.expected_skill ?? "")
    )
      return false;
    if (
      filters.routed.length &&
      !routedAgents(row).some((name) => filters.routed.includes(name))
    )
      return false;
    if (filters.routing.length) {
      const matches =
        (filters.routing.includes("matched") && row.match === true) ||
        (filters.routing.includes("misrouted") && row.match === false);
      if (!matches) return false;
    }
    if (filters.failure.length) {
      const matchesFailure = filters.failure.some((failure) => {
        const diagnostic = diagnosticKeys.find((key) => key === failure);
        return diagnostic
          ? diagnosticMatch(row, diagnostic) === true
          : failures(row).some((key) => key === failure);
      });
      if (!matchesFailure) return false;
    }
    return (
      !term ||
      [
        row.question,
        row.agent_answer,
        row.reference_answer,
        row.correctness_reason,
        row.hallucination_reason,
        row.expected_skill,
        ...routedAgents(row),
      ].some((value) => value?.toLowerCase().includes(term))
    );
  });
}

export function sortQuestions(
  rows: QuestionRow[],
  sort: DataGetDataType["sort"],
) {
  const value = (
    { row }: QuestionRow,
    id: string,
  ): string | number | null | undefined => {
    switch (id) {
      case "question":
        return row.question;
      case "status":
        return questionStatus(row);
      case "correctness_score":
        return row.correctness_score;
      case "hallucination_score":
        return hallucinationRate(row.hallucination_score);
      case "unsupported_claim_count":
        return row.unsupported_claim_count;
      default:
        return undefined;
    }
  };
  return [...rows].sort((a, b) => {
    for (const { id, desc } of sort ?? []) {
      const left = value(a, id);
      const right = value(b, id);
      // Missing scores stay last in either direction; zero is a real score.
      if (left == null || right == null) {
        if (left == null && right == null) continue;
        return left == null ? 1 : -1;
      }
      const comparison =
        typeof left === "number" && typeof right === "number"
          ? left - right
          : String(left).localeCompare(String(right));
      if (comparison) return comparison * (desc ? -1 : 1);
    }
    return a.index - b.index;
  });
}
