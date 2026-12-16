"use client";

import { useMemo, useState } from "react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
} from "@/components/ui/sheet";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Download, ArrowUpDown } from "lucide-react";
import { cn } from "@/lib/utils";
import { type EvalRunRow, type EvalType, computeStats } from "./eval-insights";
import {
  ALL_FAILURE_MODES,
  FAILURE_MODE_LABELS,
  classifyFailureModes,
  type FailureMode,
} from "./eval-failure-modes";
import { generateEvalHtmlReport } from "./eval-report-template";
import { buildEvalResultsCsvRows } from "./use-eval-runs";
import { type ResultsFilterState } from "./eval-score-panel";

export type EvalResultsPanelProps = {
  runs: EvalRunRow[];
  filter: ResultsFilterState;
  onFilterChange: (filter: ResultsFilterState) => void;
};

type SortColumn =
  "index" | "question" | "correctness" | "hallucination" | "unsupported";
type SortDirection = "asc" | "desc";

const ALL_VALUE = "__all__";

// Correctness (0-1): higher is better.
function correctnessColor(score: number): string {
  if (score >= 0.8) return "text-green-600";
  if (score >= 0.6) return "text-yellow-600";
  return "text-red-600";
}

// Hallucination % (0-1, already inverted from faithfulness): lower is better.
function hallucinationColor(halPct: number): string {
  if (halPct <= 0.2) return "text-green-600";
  if (halPct <= 0.4) return "text-yellow-600";
  return "text-red-600";
}

// Unsupported claim count: lower is better, so 0 is a *good* value and gets
// coloured green rather than greyed out.
function unsupportedColor(count: number): string {
  if (count === 0) return "text-green-600";
  if (count === 1) return "text-yellow-600";
  return "text-red-600";
}

export function EvalResultsPanel({
  runs,
  filter,
  onFilterChange,
}: EvalResultsPanelProps) {
  const evalType: EvalType = runs[0]?.eval_type ?? "routing_quality";
  const [sort, setSort] = useState<{
    column: SortColumn;
    direction: SortDirection;
  }>({
    column: "index",
    direction: "asc",
  });
  const [selectedRow, setSelectedRow] = useState<number | null>(null);

  const failureResults = useMemo(() => classifyFailureModes(runs), [runs]);
  const flagsByRow = useMemo(() => {
    const map = new Map<number, FailureMode[]>();
    for (const result of failureResults) {
      for (const rowNum of result.rowNumbers) {
        const existing = map.get(rowNum) ?? [];
        existing.push(result.mode);
        map.set(rowNum, existing);
      }
    }
    return map;
  }, [failureResults]);

  const expectedSkills = useMemo(
    () =>
      [...new Set(runs.map((r) => r.expected_skill).filter(Boolean))].sort(),
    [runs],
  );
  const routedSkills = useMemo(
    () => [...new Set(runs.map((r) => r.routed_skill).filter(Boolean))].sort(),
    [runs],
  );

  const filtered = useMemo(() => {
    const q = (filter.search ?? "").toLowerCase();
    return runs
      .map((r, i) => ({ row: r, rowNum: i + 1 }))
      .filter(({ row, rowNum }) => {
        if (q) {
          const haystack =
            `${row.question} ${row.agent_answer} ${row.reference_answer} ${row.expected_skill} ${row.routed_skill} ${row.correctness_reason} ${row.hallucination_reason}`.toLowerCase();
          if (!haystack.includes(q)) return false;
        }
        if (filter.expectedSkill && row.expected_skill !== filter.expectedSkill)
          return false;
        if (filter.routedSkill && row.routed_skill !== filter.routedSkill)
          return false;
        if (filter.routingStatus === "match" && row.match !== true)
          return false;
        if (filter.routingStatus === "no_match" && row.match !== false)
          return false;
        if (filter.failureMode) {
          const flags = flagsByRow.get(rowNum) ?? [];
          if (!flags.includes(filter.failureMode as FailureMode)) return false;
        }
        return true;
      });
  }, [runs, filter, flagsByRow]);

  const sorted = useMemo(() => {
    const dir = sort.direction === "asc" ? 1 : -1;
    return [...filtered].sort((a, b) => {
      switch (sort.column) {
        case "question":
          return dir * a.row.question.localeCompare(b.row.question);
        case "correctness":
          return (
            dir *
            ((a.row.correctness_score ?? -1) - (b.row.correctness_score ?? -1))
          );
        case "hallucination": {
          // Sort by hallucination % (1 - faithfulness); higher % = worse.
          // Ungraded (null) rows always sink to the bottom regardless of sort
          // direction, rather than floating to the top when ascending.
          const an = a.row.hallucination_score;
          const bn = b.row.hallucination_score;
          if (an === null && bn === null) return 0;
          if (an === null) return 1;
          if (bn === null) return -1;
          return dir * (1 - an - (1 - bn));
        }
        case "unsupported":
          return (
            dir *
            ((a.row.unsupported_claim_count ?? -1) -
              (b.row.unsupported_claim_count ?? -1))
          );
        default:
          return dir * (a.rowNum - b.rowNum);
      }
    });
  }, [filtered, sort]);

  const filteredStats = useMemo(
    () => computeStats(filtered.map((f) => f.row)),
    [filtered],
  );
  const misroutedCount = filtered.filter((f) => f.row.match === false).length;
  const cleanCount = filtered.filter(
    (f) =>
      (f.row.unsupported_claim_count ?? 0) === 0 &&
      f.row.correctness_score !== null,
  ).length;
  const gradedCount = filtered.filter(
    (f) => f.row.correctness_score !== null,
  ).length;

  const toggleSort = (column: SortColumn) => {
    setSort((prev) =>
      prev.column === column
        ? { column, direction: prev.direction === "asc" ? "desc" : "asc" }
        : { column, direction: "desc" },
    );
  };

  const downloadCsv = () => {
    const { header, rows } = buildEvalResultsCsvRows(
      sorted,
      evalType,
      (rowNum) =>
        (flagsByRow.get(rowNum) ?? []).map((m) => FAILURE_MODE_LABELS[m]),
    );
    const escapeCsv = (val: string) =>
      `"${val.replace(/"/g, '""').replace(/\n/g, " ")}"`;
    const csv = [header, ...rows]
      .map((r) => r.map(escapeCsv).join(","))
      .join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "eval-results.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const downloadHtml = () => {
    // Export the full standalone report for the currently-filtered rows, so the
    // HTML matches what the user is looking at (same set the CSV exports).
    const rows = sorted.map(({ row }) => row);
    const experimentCount = new Set(rows.map((r) => r.experiment)).size;
    const html = generateEvalHtmlReport(rows, {
      datasetName: "Eval Results",
      experimentCount,
    });
    const blob = new Blob([html], { type: "text/html;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "eval-report.html";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    // Delay revoke so Safari has time to start the download.
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const selected = selectedRow !== null ? runs[selectedRow - 1] : null;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-slate-50 px-3 py-2">
        <Input
          placeholder="Search question, answer, reasoning…"
          value={filter.search ?? ""}
          onChange={(e) =>
            onFilterChange({ ...filter, search: e.target.value })
          }
          className="h-8 max-w-xs bg-white text-xs"
        />
        <FilterSelect
          placeholder="Expected: any"
          value={filter.expectedSkill}
          options={expectedSkills}
          onChange={(v) => onFilterChange({ ...filter, expectedSkill: v })}
        />
        <FilterSelect
          placeholder="Routed: any"
          value={filter.routedSkill}
          options={routedSkills}
          onChange={(v) => onFilterChange({ ...filter, routedSkill: v })}
        />
        <FilterSelect
          placeholder="Routing: any"
          value={filter.routingStatus}
          options={["match", "no_match"]}
          labels={{ match: "Match", no_match: "No match" }}
          onChange={(v) =>
            onFilterChange({
              ...filter,
              routingStatus: v as "match" | "no_match" | undefined,
            })
          }
        />
        <FilterSelect
          placeholder="Failure mode: any"
          value={filter.failureMode}
          options={ALL_FAILURE_MODES}
          labels={FAILURE_MODE_LABELS}
          onChange={(v) => onFilterChange({ ...filter, failureMode: v })}
        />
        {(filter.search ||
          filter.expectedSkill ||
          filter.routedSkill ||
          filter.routingStatus ||
          filter.failureMode) && (
          <Button
            size="sm"
            variant="ghost"
            className="h-8 text-xs"
            onClick={() => onFilterChange({})}
          >
            Clear
          </Button>
        )}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              size="icon"
              variant="outline"
              className="ml-auto h-8 w-8"
              title="Download results"
              aria-label="Download results"
            >
              <Download className="h-3.5 w-3.5" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onClick={downloadCsv}>
              Download CSV
            </DropdownMenuItem>
            <DropdownMenuItem onClick={downloadHtml}>
              Download HTML report
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
        <span className="text-muted-foreground text-xs">
          {sorted.length} of {runs.length}
        </span>
      </div>

      <div className="flex flex-wrap gap-4 rounded-lg border bg-white px-4 py-2 text-xs">
        <span>
          <strong>Rows</strong> {filtered.length}
        </span>
        <span>
          <strong>Routing</strong> {filteredStats.accuracy}
        </span>
        {evalType !== "hitl_2turn" && (
          <span>
            <strong>Correctness</strong> {filteredStats.avgCorrectness}
          </span>
        )}
        <span>
          <strong>Clean</strong>{" "}
          {gradedCount > 0 ? Math.round((cleanCount / gradedCount) * 100) : 0}%
        </span>
        <span>
          <strong>Misrouted</strong> {misroutedCount}
        </span>
      </div>

      <div className="overflow-x-auto rounded-lg border bg-white">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b bg-slate-50/50 text-left text-[11px] font-semibold tracking-wide text-slate-500 uppercase">
              <th className="px-3 py-2">#</th>
              <SortableHeader
                column="question"
                sort={sort}
                onClick={toggleSort}
              >
                Question
              </SortableHeader>
              <th className="px-3 py-2">Expected → Routed</th>
              {evalType !== "hitl_2turn" && (
                <>
                  <SortableHeader
                    column="correctness"
                    sort={sort}
                    onClick={toggleSort}
                    title="Correctness — judge score for how well the answer matches the reference (higher is better)"
                  >
                    Correctness
                  </SortableHeader>
                  <SortableHeader
                    column="hallucination"
                    sort={sort}
                    onClick={toggleSort}
                    title="Hallucination — % of the answer not grounded in the reference or retrieved context (lower is better)"
                  >
                    Hallucination
                  </SortableHeader>
                </>
              )}
              {evalType === "full_quality" && (
                <>
                  <th
                    className="px-3 py-2"
                    title="Relevance — does the answer address the user's actual question (higher is better)"
                  >
                    Relevance
                  </th>
                  <th
                    className="px-3 py-2"
                    title="Specificity — concrete, actionable details vs. generic non-answers (higher is better)"
                  >
                    Specificity
                  </th>
                  <th
                    className="px-3 py-2"
                    title="Format Compliance — structural check: non-empty answer, sources is a list"
                  >
                    Format
                  </th>
                </>
              )}
              {evalType !== "hitl_2turn" && (
                <SortableHeader
                  column="unsupported"
                  sort={sort}
                  onClick={toggleSort}
                  title="Unsupported claims — number of factual claims in the answer not backed by the reference or retrieved context (lower is better)"
                >
                  Unsupported
                </SortableHeader>
              )}
              <th className="px-3 py-2">Flags</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map(({ row, rowNum }) => {
              const flags = flagsByRow.get(rowNum) ?? [];
              return (
                <tr
                  key={rowNum}
                  className={cn(
                    "cursor-pointer border-b last:border-0 hover:bg-slate-50",
                    row.match === true && "bg-green-50/40",
                    row.match === false && "bg-red-50/40",
                  )}
                  onClick={() => setSelectedRow(rowNum)}
                >
                  <td className="px-3 py-2 text-slate-400">{rowNum}</td>
                  <td className="max-w-sm truncate px-3 py-2">
                    {row.question}
                  </td>
                  <td className="px-3 py-2 text-xs whitespace-nowrap">
                    {row.expected_skill}
                    <span className="text-muted-foreground mx-1">→</span>
                    <span
                      className={row.match ? "text-green-700" : "text-red-700"}
                    >
                      {row.routed_skill || "(none)"}
                    </span>
                    {row.followup_message && (
                      // 2-turn eval: routed_skill above is the asserted turn 2.
                      // Show turn 1 (capture-only) + the follow-up for context.
                      <div className="text-muted-foreground mt-0.5 text-[11px]">
                        <span title="Turn 1 (initial prompt) routed here — not asserted">
                          T1: {row.turn1_routed_skills.join(", ") || "(none)"}
                        </span>
                        <span
                          className="ml-1 italic"
                          title={`Turn 2 follow-up: "${row.followup_message}"`}
                        >
                          ↳ &ldquo;{row.followup_message}&rdquo;
                        </span>
                        {row.turn2_hitl_type && (
                          <span
                            className={cn(
                              "ml-1 rounded px-1",
                              row.turn2_hitl_type === "tool_approval"
                                ? "bg-green-100 text-green-700"
                                : "bg-amber-100 text-amber-700",
                            )}
                            title={`Turn 2 HITL: ${row.turn2_hitl_type}${row.turn2_hitl_form ? ` (${row.turn2_hitl_form})` : ""}${row.turn2_hitl_form_id ? ` · id=${row.turn2_hitl_form_id}` : ""}${row.turn2_hitl_category ? ` · category=${row.turn2_hitl_category}` : ""}`}
                          >
                            {row.turn2_hitl_type === "tool_approval"
                              ? `form: ${row.turn2_hitl_form || "tool_approval"}`
                              : row.turn2_hitl_type}
                            {row.hitl_turn > 0 && (
                              <span className="ml-1 rounded bg-blue-100 px-1 text-blue-700">
                                T{row.hitl_turn}
                              </span>
                            )}
                          </span>
                        )}
                        {(row.turn2_hitl_form_id ||
                          row.turn2_hitl_category) && (
                          <div className="text-muted-foreground mt-0.5 text-[11px]">
                            {row.turn2_hitl_form_id && (
                              <code className="mr-1">
                                {row.turn2_hitl_form_id}
                              </code>
                            )}
                            {row.turn2_hitl_category && (
                              <span>· {row.turn2_hitl_category}</span>
                            )}
                          </div>
                        )}
                      </div>
                    )}
                    {!row.followup_message && row.hitl_interrupted && (
                      // Single-turn eval: the agent paused on a HITL interrupt
                      // (ask_user/clarification OR tool_approval — hitl_response
                      // doesn't distinguish which) instead of answering.
                      // Surfaced so a routing mismatch here reads as "paused"
                      // rather than an unexplained miss with a blank/odd answer.
                      <div className="mt-0.5 text-[11px]">
                        <span
                          className="rounded bg-amber-100 px-1 text-amber-700"
                          title={row.hitl_response}
                        >
                          HITL interrupt
                        </span>
                      </div>
                    )}
                  </td>
                  {evalType !== "hitl_2turn" && (
                    <>
                      <td className="px-3 py-2">
                        {row.correctness_score !== null ? (
                          <span
                            className={cn(
                              "font-medium",
                              correctnessColor(row.correctness_score),
                            )}
                          >
                            {Math.round(row.correctness_score * 100)}%
                          </span>
                        ) : (
                          <span className="text-muted-foreground">—</span>
                        )}
                      </td>
                      <td className="px-3 py-2">
                        {row.hallucination_score !== null ? (
                          <span
                            className={cn(
                              "font-medium",
                              hallucinationColor(1 - row.hallucination_score),
                            )}
                          >
                            {Math.round((1 - row.hallucination_score) * 100)}%
                          </span>
                        ) : (
                          <span className="text-muted-foreground">—</span>
                        )}
                      </td>
                    </>
                  )}
                  {evalType === "full_quality" && (
                    <>
                      <td className="px-3 py-2">
                        {row.relevance_score !== null ? (
                          <span
                            className={cn(
                              "font-medium",
                              correctnessColor(row.relevance_score),
                            )}
                          >
                            {Math.round(row.relevance_score * 100)}%
                          </span>
                        ) : (
                          <span className="text-muted-foreground">—</span>
                        )}
                      </td>
                      <td className="px-3 py-2">
                        {row.specificity_score !== null ? (
                          <span
                            className={cn(
                              "font-medium",
                              correctnessColor(row.specificity_score),
                            )}
                          >
                            {Math.round(row.specificity_score * 100)}%
                          </span>
                        ) : (
                          <span className="text-muted-foreground">—</span>
                        )}
                      </td>
                      <td className="px-3 py-2">
                        {row.format_compliance_score !== null ? (
                          <span
                            className={cn(
                              "font-medium",
                              correctnessColor(row.format_compliance_score),
                            )}
                          >
                            {Math.round(row.format_compliance_score * 100)}%
                          </span>
                        ) : (
                          <span className="text-muted-foreground">—</span>
                        )}
                      </td>
                    </>
                  )}
                  {evalType !== "hitl_2turn" && (
                    <td className="px-3 py-2">
                      {row.unsupported_claim_count !== null ? (
                        <span
                          className={cn(
                            "font-medium",
                            unsupportedColor(row.unsupported_claim_count),
                          )}
                        >
                          {row.unsupported_claim_count}
                        </span>
                      ) : (
                        <span className="text-muted-foreground">—</span>
                      )}
                    </td>
                  )}
                  <td className="px-3 py-2">
                    <div className="flex flex-wrap gap-1">
                      {flags.map((f) => (
                        <span
                          key={f}
                          className="rounded-full bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600"
                        >
                          {FAILURE_MODE_LABELS[f]}
                        </span>
                      ))}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <Sheet
        open={selected !== null}
        onOpenChange={(open) => !open && setSelectedRow(null)}
      >
        <SheetContent className="w-full overflow-y-auto sm:max-w-xl">
          {selected && (
            <>
              <SheetHeader>
                <SheetTitle>
                  #{selectedRow} — {selected.expected_skill}
                </SheetTitle>
                <SheetDescription>{selected.question}</SheetDescription>
              </SheetHeader>
              <div className="space-y-4 px-4 pb-4 text-sm">
                <DetailBlock
                  label="Agent Answer"
                  value={selected.agent_answer}
                />
                {selected.hitl_interrupted && (
                  <DetailBlock
                    label="HITL Interrupt"
                    value={selected.hitl_response}
                  />
                )}
                {evalType !== "hitl_2turn" && (
                  <>
                    <DetailBlock
                      label="Reference Answer"
                      value={selected.reference_answer}
                    />
                    <DetailBlock
                      label="Correctness Reason"
                      value={selected.correctness_reason}
                    />
                    <DetailBlock
                      label="Hallucination Reason"
                      value={selected.hallucination_reason}
                    />
                  </>
                )}
                {evalType === "full_quality" && (
                  <>
                    <DetailBlock
                      label="Relevance Reason"
                      value={selected.relevance_reason}
                    />
                    <DetailBlock
                      label="Specificity Reason"
                      value={selected.specificity_reason}
                    />
                    <DetailBlock
                      label="Format Compliance Reason"
                      value={selected.format_compliance_reason}
                    />
                  </>
                )}
                {selected.kendra_context?.context_text && (
                  <DetailBlock
                    label="Retrieved Context"
                    value={selected.kendra_context.context_text}
                  />
                )}
                {selected.error && (
                  <DetailBlock
                    label="Error"
                    value={selected.error}
                  />
                )}
              </div>
            </>
          )}
        </SheetContent>
      </Sheet>
    </div>
  );
}

function SortableHeader({
  column,
  sort,
  onClick,
  children,
  title,
}: {
  column: SortColumn;
  sort: { column: SortColumn; direction: SortDirection };
  onClick: (column: SortColumn) => void;
  children: React.ReactNode;
  title?: string;
}) {
  const active = sort.column === column;
  return (
    <th
      className="px-3 py-2"
      title={title}
    >
      <button
        className={cn(
          "flex items-center gap-1 hover:text-slate-900",
          active && "text-slate-900",
        )}
        onClick={() => onClick(column)}
      >
        {children}
        <ArrowUpDown
          className={cn("h-3 w-3", active ? "opacity-100" : "opacity-30")}
        />
      </button>
    </th>
  );
}

function FilterSelect({
  placeholder,
  value,
  options,
  labels,
  onChange,
}: {
  placeholder: string;
  value: string | undefined;
  options: string[];
  labels?: Record<string, string>;
  onChange: (value: string | undefined) => void;
}) {
  return (
    <Select
      value={value ?? ALL_VALUE}
      onValueChange={(v) => onChange(v === ALL_VALUE ? undefined : v)}
    >
      <SelectTrigger className="h-8 w-[160px] bg-white text-xs">
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={ALL_VALUE}>{placeholder}</SelectItem>
        {options.map((opt) => (
          <SelectItem
            key={opt}
            value={opt}
          >
            {labels?.[opt] ?? opt}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

function DetailBlock({ label, value }: { label: string; value: string }) {
  if (!value) return null;
  return (
    <div>
      <div className="text-muted-foreground mb-1 text-[11px] font-semibold tracking-wide uppercase">
        {label}
      </div>
      <div className="rounded-md bg-slate-50 p-2 text-xs whitespace-pre-wrap">
        {value}
      </div>
    </div>
  );
}
