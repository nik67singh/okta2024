"use client";

import { useCallback, useMemo, useState } from "react";
import {
  generateEvalHtmlReport,
  type EvalRunRow,
  type EvalType,
} from "./eval-report-template";
import { mapRunToRow, isHitlOnlyReport } from "./use-eval-runs";
import { EvalPerRunView } from "./eval-per-run-view";
import {
  useEvalSelection,
  type Dataset,
  type Experiment,
  type UseEvalSelectionResult,
} from "./use-eval-selection";
import {
  BarChart3,
  ChevronDown,
  Download,
  Loader2,
  TrendingUp,
  TrendingDown,
  Minus,
  AlertCircle,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { SelectSearchInput } from "@/components/ui/select-search-input";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";
import { apiClient } from "@/lib/apiClient";
import { formatDateTime } from "@/lib/format-date-time";

// Shape of GET /api/eval/experiments/{session_id}/detailed-results — the
// backend returns a generic dict, so this is a local cast target rather
// than a generated contract.
type DetailedResultsResponse = { runs?: unknown[]; eval_type?: EvalType };

// ---------------------------------------------------------------------------
// Metric display config
// ---------------------------------------------------------------------------
const METRIC_CONFIG: Record<
  string,
  { label: string; description: string; higherIsBetter: boolean }
> = {
  routing_accuracy: {
    label: "Routing Accuracy",
    description: "Fraction of questions routed to the correct coworker skill",
    higherIsBetter: true,
  },
  correctness: {
    label: "Correctness",
    description: "How well the answer matches the reference",
    higherIsBetter: true,
  },
  relevance: {
    label: "Relevance",
    description: "How well the answer addresses the question",
    higherIsBetter: true,
  },
  hallucination: {
    label: "Hallucination",
    description:
      "% of responses containing unsupported facts (lower is better)",
    higherIsBetter: false,
  },
  semantic_similarity: {
    label: "Semantic Similarity",
    description: "Embedding-based similarity to reference answer",
    higherIsBetter: true,
  },
  specificity: {
    label: "Specificity",
    description: "Level of concrete detail in the answer",
    higherIsBetter: true,
  },
  format_compliance: {
    label: "Format Compliance",
    description: "Adherence to expected output format",
    higherIsBetter: true,
  },
  fallback_quality: {
    label: "Fallback Quality",
    description: "Quality when coworker skill routing fails",
    higherIsBetter: true,
  },
  answer_grounding: {
    label: "Answer Grounding",
    description: "Whether answer is grounded in retrieved sources",
    higherIsBetter: true,
  },
};

function formatMetricName(key: string): string {
  return (
    METRIC_CONFIG[key]?.label ||
    key.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())
  );
}

// `value` is the DISPLAYED score (already inverted for lower-is-better
// metrics like hallucination, so a good hallucination rate is a LOW display
// value) — thresholds must therefore be evaluated in "goodness" terms, not
// raw magnitude, or a good low hallucination rate gets colored red.
function scoreColor(value: number | null, higherIsBetter = true): string {
  if (value === null) return "text-muted-foreground";
  const goodness = higherIsBetter ? value : 1 - value;
  if (goodness >= 0.8) return "text-green-600";
  if (goodness >= 0.6) return "text-yellow-600";
  return "text-red-600";
}

function scoreBg(value: number | null, higherIsBetter = true): string {
  if (value === null) return "bg-muted/50";
  const goodness = higherIsBetter ? value : 1 - value;
  if (goodness >= 0.8) return "bg-green-50";
  if (goodness >= 0.6) return "bg-yellow-50";
  return "bg-red-50";
}

// Source docs are already covered by the Citations column — this only needs
// the raw retrieved-context blob fed to the correctness judge.
function formatKendraContext(
  kendraContext: { context_text?: string } | null,
): string {
  return kendraContext?.context_text?.trim() || "";
}

function shortName(exp: Experiment): string {
  return exp.name;
}

// ---------------------------------------------------------------------------
// Shared dataset + experiment selector — used by both Eval Results Metrics
// and Eval Diagnostics tabs, so selection stays visually consistent across
// the two even though state is owned by the page (useEvalSelection).
// ---------------------------------------------------------------------------
export function EvalSelectorBar({
  datasets,
  selectedDataset,
  setSelectedDataset,
  experiments,
  selectedExperiments,
  setSelectedExperiments,
  toggleExperiment,
  loadingDatasets,
  loadingExperiments,
  error,
  refetchDatasets,
  selectionMode = "multi",
}: UseEvalSelectionResult & { selectionMode?: "single" | "multi" }) {
  const [datasetSearch, setDatasetSearch] = useState("");
  const filteredDatasets = useMemo(() => {
    const q = datasetSearch.trim().toLowerCase();
    if (!q) return datasets;
    return datasets.filter((d) => d.name.toLowerCase().includes(q));
  }, [datasets, datasetSearch]);

  return (
    <div className="bg-card space-y-4 rounded-xl border p-5">
      <div className="flex items-center gap-3">
        <BarChart3 className="h-5 w-5 text-[var(--ods-blue-500)]" />
        <h2 className="text-base font-bold">Okta-One Eval Results</h2>
      </div>

      <div className="flex flex-wrap items-end gap-4">
        <div className="min-w-[260px] flex-1 space-y-1.5">
          <p className="text-sm font-medium">
            Select Dataset <span className="text-destructive">*</span>
          </p>
          {loadingDatasets ? (
            <div className="text-muted-foreground flex items-center gap-2 py-2 text-sm">
              <Loader2 className="h-4 w-4 animate-spin" />
              Loading datasets…
            </div>
          ) : (
            <Select
              value={selectedDataset}
              onValueChange={setSelectedDataset}
            >
              <SelectTrigger>
                <SelectValue placeholder="Choose a dataset…" />
              </SelectTrigger>
              <SelectContent className="max-h-[300px]">
                <div className="bg-popover sticky top-0 z-10">
                  <SelectSearchInput
                    value={datasetSearch}
                    onChange={setDatasetSearch}
                    placeholder="Search datasets…"
                  />
                </div>
                {filteredDatasets.length === 0 ? (
                  <p className="text-muted-foreground px-3 py-4 text-center text-xs">
                    No datasets match
                  </p>
                ) : (
                  filteredDatasets.map((d) => (
                    <SelectItem
                      key={d.id}
                      value={d.id}
                    >
                      <span>{d.name}</span>
                      <span className="text-muted-foreground ml-2 text-xs">
                        ({d.example_count}{" "}
                        {d.example_count === 1 ? "example" : "examples"}
                        {d.session_count !== null
                          ? ` · ${d.session_count}${d.session_count_capped ? "+" : ""} ${
                              d.session_count === 1 && !d.session_count_capped
                                ? "run"
                                : "runs"
                            }`
                          : ""}
                        )
                      </span>
                    </SelectItem>
                  ))
                )}
              </SelectContent>
            </Select>
          )}
        </div>

        <div className="min-w-[220px] flex-1 space-y-1.5">
          <p className="text-sm font-medium">
            {selectionMode === "single" ? "Experiment" : "Experiments"}
          </p>
          {selectionMode === "single" ? (
            <Select
              value={selectedExperiments[0] ?? ""}
              onValueChange={(id) => setSelectedExperiments([id])}
              disabled={!selectedDataset || loadingExperiments}
            >
              <SelectTrigger className="w-full">
                {loadingExperiments ? (
                  <span className="text-muted-foreground flex items-center gap-2">
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Loading…
                  </span>
                ) : (
                  <SelectValue
                    placeholder={
                      experiments.length === 0
                        ? "No experiments"
                        : "Select an experiment…"
                    }
                  />
                )}
              </SelectTrigger>
              <SelectContent>
                {experiments.map((exp) => (
                  <SelectItem
                    key={exp.id}
                    value={exp.id}
                  >
                    <span>{shortName(exp)}</span>
                    {exp.start_time && (
                      <span className="text-muted-foreground ml-2 text-xs">
                        {formatDateTime(exp.start_time, "")}
                      </span>
                    )}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="outline"
                  className="w-full justify-between font-normal"
                  disabled={!selectedDataset || loadingExperiments}
                >
                  {loadingExperiments ? (
                    <span className="text-muted-foreground flex items-center gap-2">
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Loading…
                    </span>
                  ) : experiments.length === 0 ? (
                    <span className="text-muted-foreground">
                      No experiments
                    </span>
                  ) : selectedExperiments.length === 0 ? (
                    <span className="text-muted-foreground">
                      Select experiments…
                    </span>
                  ) : (
                    <span>
                      {selectedExperiments.length} experiment
                      {selectedExperiments.length !== 1 ? "s" : ""} selected
                    </span>
                  )}
                  <ChevronDown className="h-4 w-4 opacity-50" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent
                align="start"
                className="max-h-80 w-80 overflow-y-auto"
              >
                {experiments.map((exp) => (
                  <DropdownMenuCheckboxItem
                    key={exp.id}
                    checked={selectedExperiments.includes(exp.id)}
                    onCheckedChange={() => toggleExperiment(exp.id)}
                    onSelect={(e) => e.preventDefault()}
                  >
                    <div className="flex flex-col">
                      <span className="text-sm">{shortName(exp)}</span>
                      {exp.start_time && (
                        <span className="text-muted-foreground text-xs">
                          {formatDateTime(exp.start_time, "")}
                        </span>
                      )}
                    </div>
                  </DropdownMenuCheckboxItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          )}
        </div>

        <Button
          variant="outline"
          size="sm"
          onClick={refetchDatasets}
          disabled={loadingDatasets}
        >
          Refresh
        </Button>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">
          <AlertCircle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Shared CSV/HTML download logic
// ---------------------------------------------------------------------------
function useEvalDownloads(
  selectedExperiments: string[],
  experiments: Experiment[],
  datasets: Dataset[],
  selectedDataset: string,
) {
  const [downloading, setDownloading] = useState(false);
  const [downloadingHtml, setDownloadingHtml] = useState(false);

  const downloadDetailedReport = useCallback(async () => {
    if (selectedExperiments.length === 0) return;
    setDownloading(true);

    try {
      const allRuns: EvalRunRow[] = [];
      const evalTypesSeen = new Set<EvalType>();

      for (const sessionId of selectedExperiments) {
        const exp = experiments.find((e) => e.id === sessionId);
        const expLabel = exp ? shortName(exp) : sessionId;

        let data: DetailedResultsResponse;
        try {
          data = (await apiClient.eval.detailedResults({
            sessionId,
          })) as DetailedResultsResponse;
        } catch {
          continue;
        }
        const runs = data.runs || [];
        const evalType = data.eval_type || "routing_quality";
        evalTypesSeen.add(evalType);

        for (const run of runs) {
          allRuns.push(mapRunToRow(run, expLabel, evalType));
        }
      }

      if (allRuns.length === 0) {
        setDownloading(false);
        return;
      }

      // HITL Interrupted/Response are a HITL-gate signal only meaningful for
      // hitl_2turn evals — routing/correctness/hallucination runs can still
      // incidentally trip a HITL gate mid-conversation, but that's not what
      // those eval types are reporting on, so the columns are omitted
      // (BTGAI-2804). isHitlOnlyReport requires ALL selected experiments to be
      // hitl_2turn, not just the last one fetched.
      const isHitlEval = isHitlOnlyReport(evalTypesSeen);
      const header = [
        "Experiment",
        "Question",
        "Expected Coworker Skill",
        "Routed Coworker Skill",
        "All Routed Coworker Skills",
        "Routing Match",
        ...(isHitlEval ? ["HITL Interrupted", "HITL Response"] : []),
        "Correctness",
        "Correctness Reason",
        "Hallucination %",
        "Hallucination Reason",
        "Agent Answer",
        "Reference Answer",
        "Citations",
        "Kendra Retrieved Context",
        "Error",
      ];
      const rows = allRuns.map((r) => [
        r.experiment,
        r.question,
        r.expected_skill,
        r.routed_skill,
        r.routed_skills.join(", "),
        r.match === null ? "" : r.match ? "Yes" : "No",
        ...(isHitlEval
          ? [r.hitl_interrupted ? "Yes" : "No", r.hitl_response]
          : []),
        r.correctness_score !== null && r.correctness_score !== undefined
          ? (r.correctness_score * 100).toFixed(1) + "%"
          : "",
        r.correctness_reason,
        r.hallucination_score !== null && r.hallucination_score !== undefined
          ? ((1 - r.hallucination_score) * 100).toFixed(1) + "%"
          : "",
        r.hallucination_reason,
        r.agent_answer,
        r.reference_answer,
        r.citations
          .map((c) => (c.title ? `${c.title} (${c.uri})` : c.uri))
          .join(" | "),
        formatKendraContext(r.kendra_context),
        r.error || "",
      ]);

      const escapeCsv = (val: string) =>
        `"${val.replace(/"/g, '""').replace(/\n/g, " ")}"`;
      const csv = [header, ...rows]
        .map((row) => row.map(escapeCsv).join(","))
        .join("\n");

      const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      const dsName =
        datasets.find((d) => d.id === selectedDataset)?.name ?? "eval";
      a.download = `${dsName}-detailed-results.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error("Failed to download detailed results:", err);
    } finally {
      setDownloading(false);
    }
  }, [selectedExperiments, experiments, datasets, selectedDataset]);

  const downloadHtmlReport = useCallback(async () => {
    if (selectedExperiments.length === 0) return;
    setDownloadingHtml(true);
    try {
      const allRuns: EvalRunRow[] = [];
      for (const sessionId of selectedExperiments) {
        const exp = experiments.find((e) => e.id === sessionId);
        const expLabel = exp ? shortName(exp) : sessionId;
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

      if (allRuns.length === 0) return;

      const dsName =
        datasets.find((d) => d.id === selectedDataset)?.name ?? "eval";
      const html = generateEvalHtmlReport(allRuns, {
        datasetName: dsName,
        experimentCount: selectedExperiments.length,
      });

      const blob = new Blob([html], { type: "text/html;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${dsName}-eval-report.html`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      // Delay revoke so Safari has time to start the download
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      console.error("Failed to generate HTML report:", err);
    } finally {
      setDownloadingHtml(false);
    }
  }, [selectedExperiments, experiments, datasets, selectedDataset]);

  return {
    downloading,
    downloadingHtml,
    downloadDetailedReport,
    downloadHtmlReport,
  };
}

// ---------------------------------------------------------------------------
// Eval Results Metrics — aggregate metric comparison table
// ---------------------------------------------------------------------------
export function EvalResultsMetrics(selection: UseEvalSelectionResult) {
  const {
    datasets,
    selectedDataset,
    experiments,
    selectedExperiments,
    results,
    loadingResults,
  } = selection;

  const isLoading = loadingResults.size > 0;
  const {
    downloading,
    downloadingHtml,
    downloadDetailedReport,
    downloadHtmlReport,
  } = useEvalDownloads(
    selectedExperiments,
    experiments,
    datasets,
    selectedDataset,
  );

  const allMetricKeys = useMemo(() => {
    const keys = new Set<string>();
    for (const id of selectedExperiments) {
      const r = results[id];
      if (r?.metrics) {
        for (const k of Object.keys(r.metrics)) keys.add(k);
      }
    }
    const known = Object.keys(METRIC_CONFIG).filter((k) => keys.has(k));
    const unknown = [...keys].filter((k) => !(k in METRIC_CONFIG)).sort();
    return [...known, ...unknown];
  }, [selectedExperiments, results]);

  if (!selectedDataset) {
    return (
      <div className="text-muted-foreground flex h-64 items-center justify-center rounded-xl border">
        <div className="text-center">
          <BarChart3 className="mx-auto mb-3 h-10 w-10 opacity-30" />
          <p className="text-sm">Select a dataset to view metrics</p>
        </div>
      </div>
    );
  }

  return (
    <div className="bg-card space-y-4 overflow-x-auto rounded-xl border p-5">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <h3 className="text-base font-bold">
            {(() => {
              const dsName = datasets.find(
                (d) => d.id === selectedDataset,
              )?.name;
              return dsName ? (
                <>
                  Metric Comparison
                  <span className="text-muted-foreground font-normal">
                    {" "}
                    for {dsName}
                  </span>
                </>
              ) : (
                "Metric Comparison"
              );
            })()}
          </h3>
          {isLoading && (
            <Loader2 className="text-muted-foreground h-4 w-4 animate-spin" />
          )}
        </div>
        {selectedExperiments.length > 0 && allMetricKeys.length > 0 && (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                size="icon"
                variant="outline"
                className="h-8 w-8"
                title="Download results"
                aria-label="Download results"
                disabled={downloading || downloadingHtml}
              >
                {downloading || downloadingHtml ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Download className="h-3.5 w-3.5" />
                )}
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem
                onClick={downloadDetailedReport}
                disabled={downloading}
              >
                Download CSV
              </DropdownMenuItem>
              <DropdownMenuItem
                onClick={downloadHtmlReport}
                disabled={downloadingHtml}
              >
                Download HTML report
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        )}
      </div>

      {selectedExperiments.length === 0 ? (
        <div className="text-muted-foreground flex h-64 items-center justify-center">
          <div className="text-center">
            <BarChart3 className="mx-auto mb-3 h-10 w-10 opacity-30" />
            <p className="text-sm">Select experiments to compare metrics</p>
          </div>
        </div>
      ) : allMetricKeys.length === 0 && !isLoading ? (
        <div className="text-muted-foreground flex h-64 items-center justify-center">
          <div className="text-center">
            <AlertCircle className="mx-auto mb-3 h-10 w-10 opacity-30" />
            <p className="text-sm">
              No metrics available — runs may still be pending
            </p>
          </div>
        </div>
      ) : (
        <>
          {/* Run summary badges */}
          <div className="mb-2 flex flex-wrap gap-2">
            {selectedExperiments.map((id) => {
              const exp = experiments.find((e) => e.id === id);
              const res = results[id];
              if (!exp) return null;
              return (
                <Badge
                  key={id}
                  variant="outline"
                  className="text-xs font-normal"
                >
                  {shortName(exp)}
                  {res && (
                    <span className="text-muted-foreground ml-1">
                      · {res.completed_runs}/{res.total_runs} runs
                    </span>
                  )}
                </Badge>
              );
            })}
          </div>

          {/* Metrics table */}
          <div className="overflow-hidden rounded-lg border">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-muted/50">
                  <th className="px-4 py-2.5 text-left font-semibold">
                    Metric
                  </th>
                  {selectedExperiments.map((id) => {
                    const exp = experiments.find((e) => e.id === id);
                    return (
                      <th
                        key={id}
                        className="min-w-[120px] px-4 py-2.5 text-center font-semibold"
                      >
                        {exp ? shortName(exp) : id.slice(0, 8)}
                      </th>
                    );
                  })}
                  {selectedExperiments.length === 2 && (
                    <th className="min-w-[90px] px-4 py-2.5 text-center font-semibold">
                      Delta
                    </th>
                  )}
                </tr>
              </thead>
              <tbody>
                {allMetricKeys.map((metricKey) => {
                  const higherIsBetter =
                    METRIC_CONFIG[metricKey]?.higherIsBetter !== false;
                  const scores = selectedExperiments.map(
                    (id) => results[id]?.metrics?.[metricKey] ?? null,
                  );
                  const displayScores = scores.map((s) =>
                    s !== null && !higherIsBetter ? 1 - s : s,
                  );
                  let delta: number | null = null;
                  if (
                    selectedExperiments.length === 2 &&
                    scores[0] !== null &&
                    scores[1] !== null
                  ) {
                    delta = higherIsBetter
                      ? scores[0]! - scores[1]!
                      : scores[1]! - scores[0]!;
                  }
                  return (
                    <tr
                      key={metricKey}
                      className="hover:bg-muted/30 border-t transition-colors"
                    >
                      <td className="px-4 py-3">
                        <p className="font-medium">
                          {formatMetricName(metricKey)}
                        </p>
                        {METRIC_CONFIG[metricKey] && (
                          <p className="text-muted-foreground text-xs">
                            {METRIC_CONFIG[metricKey].description}
                          </p>
                        )}
                      </td>
                      {displayScores.map((displayScore, i) => (
                        <td
                          key={selectedExperiments[i]}
                          className="px-4 py-3 text-center"
                        >
                          {loadingResults.has(selectedExperiments[i]) ? (
                            <Loader2 className="text-muted-foreground mx-auto h-4 w-4 animate-spin" />
                          ) : displayScore !== null ? (
                            <span
                              className={cn(
                                "inline-flex items-center justify-center rounded-md px-2.5 py-1 text-sm font-bold",
                                scoreBg(displayScore, higherIsBetter),
                                scoreColor(displayScore, higherIsBetter),
                              )}
                            >
                              {(displayScore * 100).toFixed(1)}%
                            </span>
                          ) : (
                            <span className="text-muted-foreground">—</span>
                          )}
                        </td>
                      ))}
                      {selectedExperiments.length === 2 && (
                        <td className="px-4 py-3 text-center">
                          {delta !== null ? (
                            <span
                              className={cn(
                                "inline-flex items-center gap-0.5 text-sm font-medium",
                                delta > 0.01
                                  ? "text-green-600"
                                  : delta < -0.01
                                    ? "text-red-600"
                                    : "text-muted-foreground",
                              )}
                            >
                              {delta > 0.01 ? (
                                <TrendingUp className="h-3.5 w-3.5" />
                              ) : delta < -0.01 ? (
                                <TrendingDown className="h-3.5 w-3.5" />
                              ) : (
                                <Minus className="h-3.5 w-3.5" />
                              )}
                              {delta > 0 ? "+" : ""}
                              {(delta * 100).toFixed(1)}%
                            </span>
                          ) : (
                            <span className="text-muted-foreground">—</span>
                          )}
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Eval Diagnostics — per-run drill-down (Score / Diagnostics / Results)
// ---------------------------------------------------------------------------
export function EvalDiagnosticsResults({
  selectedDataset,
  selectedExperiments,
  experiments,
}: UseEvalSelectionResult) {
  if (!selectedDataset) {
    return (
      <div className="text-muted-foreground flex h-64 items-center justify-center rounded-xl border">
        <div className="text-center">
          <BarChart3 className="mx-auto mb-3 h-10 w-10 opacity-30" />
          <p className="text-sm">Select a dataset to view diagnostics</p>
        </div>
      </div>
    );
  }

  return (
    <div className="bg-card rounded-xl border p-5">
      <EvalPerRunView
        selectedExperiments={selectedExperiments}
        experiments={experiments}
      />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Default export — self-contained selector + metrics table, for standalone
// consumers (e.g. app/(app)/test-rag) that aren't split across the
// Eval Results Metrics / Eval Diagnostics page tabs and so need their own
// dataset/experiment selection state rather than one shared with a parent.
// ---------------------------------------------------------------------------
export default function EvalResultsTab() {
  const selection = useEvalSelection();
  return (
    <div className="space-y-6">
      <EvalSelectorBar {...selection} />
      {selection.selectedDataset && <EvalResultsMetrics {...selection} />}
    </div>
  );
}
