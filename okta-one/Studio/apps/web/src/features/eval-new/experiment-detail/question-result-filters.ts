import type { DataFilter } from "@okta/odyssey-react-mui/labs";
import type { ExperimentResultRow } from "@/lib/studioApi/eval-datasets";
import { diagnosticKeys } from "./diagnostic-model";
import { routedAgents, type QuestionFilters } from "./question-results-model";
import { resultText as t } from "./translations";
export function questionResultFilters(
  rows: ExperimentResultRow[],
  filters: QuestionFilters,
): DataFilter[] {
  const names = (values: (string | null | undefined)[]) =>
    [
      ...new Set(values.filter((value): value is string => Boolean(value))),
    ].sort();
  const choices = [
    {
      id: "expected" as const,
      label: t("expected"),
      options: names([
        ...rows.map((row) => row.expected_skill),
        ...filters.expected,
      ]).map((name) => ({ value: name, label: name })),
    },
    {
      id: "routed" as const,
      label: t("actual"),
      options: names([...rows.flatMap(routedAgents), ...filters.routed]).map(
        (name) => ({ value: name, label: name }),
      ),
    },
    {
      id: "routing" as const,
      label: t("routingOutcome"),
      options: [
        { value: "matched", label: t("matched") },
        { value: "misrouted", label: t("questionFlag.routing") },
      ],
    },
    {
      id: "failure" as const,
      label: t("failureFilter"),
      // One option per failure mode on the Failure modes tab. "Correctness & Hallucination" covers
      // correctness below 80% and hallucination at or above 20% together, so those are not offered
      // as separate options as well (BTGAI-3546). A row's Failure flags still name which it was.
      options: diagnosticKeys.map((key) => ({
        value: key,
        label: t(`failure.${key}`),
      })),
    },
  ];
  return choices.map((choice) => {
    const selected = filters[choice.id];
    const value = selected.length
      ? selected.map(
          (value) =>
            choice.options.find((option) => option.value === value) ?? {
              value,
              label: value,
            },
        )
      : undefined;
    return { ...choice, variant: "multi-select", value };
  });
}
