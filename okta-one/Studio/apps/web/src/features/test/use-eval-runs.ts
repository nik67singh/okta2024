"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { type EvalRunRow, type EvalType } from "./eval-insights";
import { apiClient } from "@/lib/apiClient";

// Shape of GET /api/eval/experiments/{session_id}/detailed-results — the
// backend returns a generic dict, so this is a local cast target rather
// than a generated contract.
type DetailedResultsResponse = { runs?: unknown[]; eval_type?: EvalType };

type ExperimentLike = { id: string; name: string };

// A multi-selected report's HITL-only columns (HITL Interrupted/Response,
// Turn 1/2 Routed, etc.) must only show when EVERY selected experiment is a
// hitl_2turn eval — not just the last one fetched. Selecting a mix of eval
// types on the same dataset is possible, and picking "last fetched wins"
// makes the column set depend on network/response order (BTGAI-2804 follow-up
// from Copilot review on PR #695).
export function isHitlOnlyReport(evalTypes: Iterable<EvalType>): boolean {
  let sawAny = false;
  for (const t of evalTypes) {
    sawAny = true;
    if (t !== "hitl_2turn") return false;
  }
  return sawAny;
}

// Builds the header/rows for EvalResultsPanel's downloadCsv — extracted so the
// HITL/turn column gating (BTGAI-2804) can be unit tested without rendering
// the component or mocking Blob/URL.createObjectURL. Turn 1/2 Routed, Turn 2
// HITL, HITL Turn, Form ID, and Category are only meaningful for hitl_2turn
// evals; a routing/full_quality eval's single turn already has that info in
// Routed Skill, and turn2_* fields are simply empty for those runs.
export function buildEvalResultsCsvRows(
  rows: Array<{ row: EvalRunRow; rowNum: number }>,
  evalType: EvalType,
  flagsFor: (rowNum: number) => string[],
): { header: string[]; rows: string[][] } {
  const isHitlEval = evalType === "hitl_2turn";
  const isFullQuality = evalType === "full_quality";

  const header = [
    "#",
    "Experiment",
    "Question",
    "Expected Skill",
    "Routed Skill",
    ...(isHitlEval
      ? [
          "Turn 1 Routed",
          "Turn 2 Routed",
          "Follow-up",
          "Turn 2 HITL",
          "HITL Turn",
          "Form ID",
          "Category",
        ]
      : []),
    "Correctness",
    "Hallucination %",
    ...(isFullQuality ? ["Relevance", "Specificity", "Format Compliance"] : []),
    "Unsupported Claims",
    "Flags",
  ];

  const csvRows = rows.map(({ row, rowNum }) => [
    String(rowNum),
    row.experiment,
    row.question,
    row.expected_skill,
    row.routed_skill,
    ...(isHitlEval
      ? [
          row.turn1_routed_skills.join(", "),
          row.turn2_routed_skills.join(", "),
          row.followup_message,
          row.turn2_hitl_type
            ? `${row.turn2_hitl_type}${row.turn2_hitl_form ? ` (${row.turn2_hitl_form})` : ""}`
            : "",
          row.hitl_turn > 0 ? `Turn ${row.hitl_turn}` : "",
          row.turn2_hitl_form_id,
          row.turn2_hitl_category,
        ]
      : []),
    row.correctness_score !== null
      ? (row.correctness_score * 100).toFixed(1) + "%"
      : "",
    row.hallucination_score !== null
      ? ((1 - row.hallucination_score) * 100).toFixed(1) + "%"
      : "",
    ...(isFullQuality
      ? [
          row.relevance_score !== null
            ? (row.relevance_score * 100).toFixed(1) + "%"
            : "",
          row.specificity_score !== null
            ? (row.specificity_score * 100).toFixed(1) + "%"
            : "",
          row.format_compliance_score !== null
            ? (row.format_compliance_score * 100).toFixed(1) + "%"
            : "",
        ]
      : []),
    row.unsupported_claim_count !== null
      ? String(row.unsupported_claim_count)
      : "",
    flagsFor(rowNum).join("; "),
  ]);

  return { header, rows: csvRows };
}

// Single mapping function for the raw /detailed-results run shape → EvalRunRow.
// Previously duplicated verbatim between downloadDetailedReport and
// downloadHtmlReport in eval-results-tab.tsx.
// `evalType` comes from the /detailed-results response's top-level
// `eval_type` field (job-level, not per-row) — see eval_routes.py's
// eval_experiment_detailed_results.
export function mapRunToRow(
  run: any,
  experimentLabel: string,
  evalType: EvalType = "routing_quality",
): EvalRunRow {
  return {
    experiment: experimentLabel,
    eval_type: evalType,
    question: run.question || "",
    expected_skill: run.expected_skill || "",
    routed_skill: run.routed_skill || "",
    routed_skills: Array.isArray(run.routed_skills) ? run.routed_skills : [],
    turn1_routed_skills: Array.isArray(run.turn1_routed_skills)
      ? run.turn1_routed_skills
      : [],
    turn2_routed_skills: Array.isArray(run.turn2_routed_skills)
      ? run.turn2_routed_skills
      : [],
    followup_message: run.followup_message || "",
    turn2_hitl_type: run.turn2_hitl_type || "",
    turn2_hitl_form: run.turn2_hitl_form || "",
    turn2_hitl_form_id: run.turn2_hitl_form_id || "",
    turn2_hitl_category: run.turn2_hitl_category || "",
    hitl_turn: typeof run.hitl_turn === "number" ? run.hitl_turn : 0,
    match: run.match,
    agent_answer: run.agent_answer || "",
    reference_answer: run.reference_answer || "",
    correctness_score: run.correctness_score,
    correctness_reason: run.correctness_reason || "",
    hallucination_score: run.hallucination_score,
    hallucination_reason: run.hallucination_reason || "",
    unsupported_claim_count: run.unsupported_claim_count ?? null,
    relevance_score: run.relevance_score,
    relevance_reason: run.relevance_reason || "",
    specificity_score: run.specificity_score,
    specificity_reason: run.specificity_reason || "",
    format_compliance_score: run.format_compliance_score,
    format_compliance_reason: run.format_compliance_reason || "",
    citations: run.citations || [],
    error: run.error || "",
    hitl_interrupted: run.hitl_interrupted || false,
    hitl_response: run.hitl_response || "",
    kendra_context: run.kendra_context || null,
  };
}

export type UseEvalRunsResult = {
  runs: EvalRunRow[] | null;
  loading: boolean;
  error: string | null;
  refetch: () => void;
};

// Fetches and flattens per-run detailed results for a set of experiments.
// Caches by the exact experiment-id set so switching tabs / re-rendering
// doesn't re-fetch already-loaded data.
export function useEvalRuns(
  selectedExperiments: string[],
  experiments: ExperimentLike[],
): UseEvalRunsResult {
  const [runs, setRuns] = useState<EvalRunRow[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const cacheKeyRef = useRef<string>("");
  const [refetchToken, setRefetchToken] = useState(0);

  const cacheKey = [...selectedExperiments].sort().join(",");

  // Read via a ref (always current) rather than closing over `experiments`
  // directly — the effect below intentionally does NOT depend on
  // `experiments` (only cacheKey/refetchToken should trigger a refetch), but
  // the fetch loop still needs the latest names even if `experiments`
  // updates asynchronously after the initial fetch, so labels don't go stale.
  const experimentsRef = useRef(experiments);
  experimentsRef.current = experiments;

  const refetch = useCallback(() => setRefetchToken((t) => t + 1), []);

  useEffect(() => {
    if (selectedExperiments.length === 0) {
      setRuns(null);
      cacheKeyRef.current = "";
      return;
    }
    if (cacheKeyRef.current === cacheKey && refetchToken === 0) return;

    let cancelled = false;
    setLoading(true);
    setError(null);

    (async () => {
      try {
        const allRuns: EvalRunRow[] = [];
        for (const sessionId of selectedExperiments) {
          const exp = experimentsRef.current.find((e) => e.id === sessionId);
          const expLabel = exp ? exp.name : sessionId;
          let data: DetailedResultsResponse;
          try {
            data = (await apiClient.eval.detailedResults({
              sessionId,
            })) as DetailedResultsResponse;
          } catch {
            continue;
          }
          const evalType = data.eval_type || "routing_quality";
          for (const run of data.runs || []) {
            allRuns.push(mapRunToRow(run, expLabel, evalType));
          }
        }
        if (cancelled) return;
        cacheKeyRef.current = cacheKey;
        setRuns(allRuns);
      } catch (err) {
        if (cancelled) return;
        setError(
          err instanceof Error ? err.message : "Failed to load run details",
        );
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cacheKey, refetchToken]);

  return { runs, loading, error, refetch };
}
