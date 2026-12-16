"use client";

import { type EvalRunRow, computeInsights } from "./eval-insights";
import {
  ALL_FAILURE_MODES,
  FAILURE_MODE_LABELS,
  FAILURE_MODE_DESCRIPTIONS,
  classifyFailureModes,
  significantOverlaps,
  formatOverlapCallout,
  buildFailureModeMatrix,
  type FailureMode,
} from "./eval-failure-modes";
import { type ResultsFilterState } from "./eval-score-panel";

// Correctness (0-1): higher is better. Shared thresholds with the Results tab.
function correctnessColor(score: number | null): string {
  if (score === null) return "text-muted-foreground";
  if (score >= 0.8) return "text-green-600";
  if (score >= 0.6) return "text-yellow-600";
  return "text-red-600";
}

// Hallucination % (0-1, inverted from faithfulness): lower is better.
function hallucinationColor(halPct: number | null): string {
  if (halPct === null) return "text-muted-foreground";
  if (halPct <= 0.2) return "text-green-600";
  if (halPct <= 0.4) return "text-yellow-600";
  return "text-red-600";
}

export type EvalDiagnosticsPanelProps = {
  runs: EvalRunRow[];
  onJumpToResults: (filter: Partial<ResultsFilterState>) => void;
};

export function EvalDiagnosticsPanel({
  runs,
  onJumpToResults,
}: EvalDiagnosticsPanelProps) {
  const results = classifyFailureModes(runs);
  const totals = Object.fromEntries(
    results.map((r) => [r.mode, r.rowNumbers.length]),
  ) as Record<FailureMode, number>;
  const overlaps = significantOverlaps(results);
  const matrix = buildFailureModeMatrix(runs, results);

  // Per-skill headline quality metrics, keyed by skill, so the matrix can
  // surface them alongside the failure-mode counts. avgFaithfulness is a
  // faithfulness score (higher = better); we display it inverted as a
  // hallucination % (lower = better).
  const qualityBySkill = new Map(
    computeInsights(runs).map((ins) => [
      ins.skill,
      {
        correctness: ins.avgCorrectness,
        hallucinationPct:
          ins.avgFaithfulness !== null ? 1 - ins.avgFaithfulness : null,
      },
    ]),
  );

  return (
    <div className="space-y-4">
      <div className="overflow-hidden rounded-lg border bg-white">
        <div className="border-b bg-slate-50 px-4 py-3">
          <span className="text-sm font-bold">Failure modes</span>
          <span className="text-muted-foreground ml-2 text-xs">
            counted separately because they have different owners — click any
            card to open the rows
          </span>
        </div>
        <div className="grid grid-cols-2 gap-px bg-slate-100 sm:grid-cols-3 lg:grid-cols-4">
          {ALL_FAILURE_MODES.map((mode) => (
            <button
              key={mode}
              onClick={() => onJumpToResults({ failureMode: mode })}
              disabled={totals[mode] === 0}
              className="flex flex-col items-start gap-1 bg-white p-4 text-left transition-colors hover:bg-slate-50 disabled:cursor-default disabled:hover:bg-white"
            >
              <span
                className={
                  totals[mode] > 0
                    ? "text-2xl font-bold text-red-700"
                    : "text-2xl font-bold text-green-600"
                }
              >
                {totals[mode]}
              </span>
              <span className="text-xs font-semibold text-slate-800">
                {FAILURE_MODE_LABELS[mode]}
              </span>
              <span className="text-muted-foreground text-[11px] leading-snug">
                {FAILURE_MODE_DESCRIPTIONS[mode]}
              </span>
            </button>
          ))}
        </div>
      </div>

      {overlaps.length > 0 && (
        <div className="space-y-1 rounded-lg border bg-slate-50 px-4 py-3 text-xs text-slate-600">
          {overlaps.map((o, i) => (
            <p key={i}>{formatOverlapCallout(o, totals)}</p>
          ))}
        </div>
      )}

      <div className="overflow-hidden rounded-lg border bg-white">
        <div className="border-b bg-slate-50 px-4 py-3">
          <span className="text-sm font-bold">
            Where each failure mode lives
          </span>
          <span className="text-muted-foreground ml-2 text-xs">
            counts by skill — click any non-zero count to open exactly those
            rows
          </span>
        </div>
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b bg-slate-50/50 text-left text-[11px] font-semibold tracking-wide text-slate-500 uppercase">
              <th className="px-4 py-2">Skill</th>
              <th className="px-4 py-2">QS</th>
              <th
                className="px-4 py-2"
                title="Mean judge correctness score for this skill (higher is better)"
              >
                Correctness
              </th>
              <th
                className="px-4 py-2"
                title="Mean hallucination % for this skill — share of the answer not grounded in the reference or retrieved context (lower is better)"
              >
                Hallucination
              </th>
              {ALL_FAILURE_MODES.map((mode) => (
                <th
                  key={mode}
                  className="px-4 py-2"
                >
                  {FAILURE_MODE_LABELS[mode]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {matrix.map((row) => (
              <tr
                key={row.skill}
                className="border-b last:border-0 hover:bg-slate-50/50"
              >
                <td className="px-4 py-2 font-medium">{row.skill}</td>
                <td className="px-4 py-2 text-slate-500">{row.total}</td>
                <td className="px-4 py-2">
                  {(() => {
                    const c =
                      qualityBySkill.get(row.skill)?.correctness ?? null;
                    return (
                      <span className={`font-medium ${correctnessColor(c)}`}>
                        {c !== null ? `${Math.round(c * 100)}%` : "—"}
                      </span>
                    );
                  })()}
                </td>
                <td className="px-4 py-2">
                  {(() => {
                    const h =
                      qualityBySkill.get(row.skill)?.hallucinationPct ?? null;
                    return (
                      <span className={`font-medium ${hallucinationColor(h)}`}>
                        {h !== null ? `${Math.round(h * 100)}%` : "—"}
                      </span>
                    );
                  })()}
                </td>
                {ALL_FAILURE_MODES.map((mode) => {
                  const count = row.counts[mode];
                  return (
                    <td
                      key={mode}
                      className="px-4 py-2"
                    >
                      {count > 0 ? (
                        <button
                          className="font-medium text-blue-600 hover:underline"
                          onClick={() =>
                            onJumpToResults({
                              expectedSkill: row.skill,
                              failureMode: mode,
                            })
                          }
                        >
                          {count}
                        </button>
                      ) : (
                        // 0 failures for this mode is a good outcome — show
                        // green rather than greyed out.
                        <span className="font-medium text-green-600">0</span>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
