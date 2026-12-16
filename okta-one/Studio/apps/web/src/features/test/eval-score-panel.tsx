"use client";

import {
  type EvalRunRow,
  type SkillInsight,
  type EvalType,
  computeStats,
  computeInsights,
  skillReadyGap,
} from "./eval-insights";
import { GateBar, StackedClaimsBar, bucketClaimCounts } from "./eval-bars";

export type ResultsFilterState = {
  search?: string;
  expectedSkill?: string;
  routedSkill?: string;
  routingStatus?: "match" | "no_match";
  failureMode?: string;
};

export type EvalScorePanelProps = {
  runs: EvalRunRow[];
  onJumpToResults: (filter: Partial<ResultsFilterState>) => void;
};

function StatTile({
  label,
  value,
  sub,
}: {
  label: string;
  value: React.ReactNode;
  sub?: string;
}) {
  return (
    <div className="min-w-[140px] rounded-lg border bg-white p-3">
      <div className="text-muted-foreground text-[11px] font-semibold tracking-wide uppercase">
        {label}
      </div>
      <div className="mt-0.5 text-xl font-bold">{value}</div>
      {sub && (
        <div className="text-muted-foreground mt-0.5 text-[10px]">{sub}</div>
      )}
    </div>
  );
}

function avgOfScore(
  runs: EvalRunRow[],
  key: "relevance_score" | "specificity_score" | "format_compliance_score",
): string {
  const vals = runs.map((r) => r[key]).filter((v): v is number => v !== null);
  return vals.length
    ? `${(Math.round((vals.reduce((a, b) => a + b, 0) / vals.length) * 1000) / 10).toFixed(1)}%`
    : "—";
}

export function EvalScorePanel({ runs, onJumpToResults }: EvalScorePanelProps) {
  const evalType: EvalType = runs[0]?.eval_type ?? "routing_quality";
  const stats = computeStats(runs);
  const insights = computeInsights(runs);
  const skillsAtTarget = insights.filter(
    (i) => skillReadyGap(i).ready === true,
  ).length;
  const gatingSkillCount = insights.filter(
    (i) => skillReadyGap(i).ready !== null,
  ).length;

  const cleanCount = runs.filter(
    (r) =>
      (r.unsupported_claim_count ?? 0) === 0 && r.correctness_score !== null,
  ).length;
  const gradedCount = runs.filter((r) => r.correctness_score !== null).length;
  const cleanPct =
    gradedCount > 0 ? Math.round((cleanCount / gradedCount) * 100) : null;

  // Quick-wins: skills closest to their gate, sorted by fewest outstanding
  // gaps (a skill missing only one threshold surfaces before one missing all
  // three) so the easiest wins show up first.
  const quickWins = insights
    .map((ins) => ({ insight: ins, gap: skillReadyGap(ins) }))
    .filter((x) => x.gap.ready === false)
    .sort((a, b) => a.gap.gaps.length - b.gap.gaps.length)
    .slice(0, 5);

  return (
    <div className="space-y-4">
      {quickWins.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-2.5">
          <span className="text-xs font-medium text-red-800">
            Closest to shippable:
          </span>
          {quickWins.flatMap(({ insight, gap }) =>
            gap.gaps.map((g, gi) => (
              <button
                key={`${insight.skill}-${gi}`}
                onClick={() =>
                  onJumpToResults({ expectedSkill: insight.skill })
                }
                className="rounded-full border border-red-300 bg-white px-2.5 py-0.5 text-[11px] font-medium text-red-700 hover:bg-red-100"
              >
                {insight.skill} · {g.toLowerCase()}
              </button>
            )),
          )}
        </div>
      )}

      <div className="flex flex-wrap gap-3">
        <StatTile
          label="Questions"
          value={stats.total}
          sub="1 experiment"
        />
        <StatTile
          label="Skills at Target"
          value={`${skillsAtTarget}/${gatingSkillCount}`}
          sub="gate is per skill"
        />
        <StatTile
          label="Routing Accuracy"
          value={stats.accuracy}
        />
        {evalType !== "hitl_2turn" && (
          <StatTile
            label="Correctness"
            value={stats.avgCorrectness}
            sub="mean judge score"
          />
        )}
        {evalType === "full_quality" && (
          <>
            <StatTile
              label="Relevance"
              value={avgOfScore(runs, "relevance_score")}
              sub="mean judge score"
            />
            <StatTile
              label="Specificity"
              value={avgOfScore(runs, "specificity_score")}
              sub="mean judge score"
            />
            <StatTile
              label="Format Compliance"
              value={avgOfScore(runs, "format_compliance_score")}
              sub="structural check"
            />
          </>
        )}
        <StatTile
          label="Clean Responses"
          value={cleanPct !== null ? `${cleanPct}%` : "—"}
          sub={
            gradedCount > 0
              ? `${cleanCount}/${gradedCount} with 0 unsupported claims`
              : undefined
          }
        />
      </div>

      {evalType !== "hitl_2turn" && (
        <div className="overflow-hidden rounded-lg border bg-white">
          <div className="flex items-baseline gap-3 border-b bg-slate-50 px-4 py-3">
            <span className="text-sm font-bold">Readiness by skill</span>
            <span className="text-muted-foreground text-xs">
              the gate applies per skill — routing &ge; 80%, correctness &ge;
              80%, hallucination &lt; 20%
            </span>
          </div>
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b bg-slate-50/50 text-left text-[11px] font-semibold tracking-wide text-slate-500 uppercase">
                <th className="px-4 py-2">Skill</th>
                <th className="px-4 py-2">QS</th>
                <th className="px-4 py-2">Routing</th>
                <th className="px-4 py-2">Correctness</th>
                <th className="px-4 py-2">Unsupported</th>
                <th className="px-4 py-2">Claims per response</th>
                <th className="px-4 py-2">Gate</th>
                <th className="px-4 py-2">Gap to Target</th>
              </tr>
            </thead>
            <tbody>
              {insights.map((ins) => (
                <SkillRow
                  key={ins.skill}
                  insight={ins}
                  runs={runs}
                  onJumpToResults={onJumpToResults}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function SkillRow({
  insight,
  runs,
  onJumpToResults,
}: {
  insight: SkillInsight;
  runs: EvalRunRow[];
  onJumpToResults: (filter: Partial<ResultsFilterState>) => void;
}) {
  const gap = skillReadyGap(insight);
  const hallucinationPct =
    insight.avgFaithfulness !== null ? 1 - insight.avgFaithfulness : null;
  const claimCounts = runs
    .filter((r) => (r.expected_skill || "(unknown)") === insight.skill)
    .map((r) => r.unsupported_claim_count);
  const buckets = bucketClaimCounts(claimCounts);

  return (
    <tr className="border-b last:border-0 hover:bg-slate-50/50">
      <td className="px-4 py-2.5 font-medium">
        <button
          className="hover:underline"
          onClick={() => onJumpToResults({ expectedSkill: insight.skill })}
        >
          {insight.skill}
        </button>
      </td>
      <td className="px-4 py-2.5 text-slate-500">{insight.total}</td>
      <td className="px-4 py-2.5">
        <GateBar
          value={insight.routingAccuracy}
          target={0.8}
        />
      </td>
      <td className="px-4 py-2.5">
        <GateBar
          value={insight.avgCorrectness}
          target={0.8}
        />
      </td>
      <td className="px-4 py-2.5">
        <GateBar
          value={hallucinationPct}
          target={0.2}
          invert
        />
      </td>
      <td className="px-4 py-2.5">
        <StackedClaimsBar buckets={buckets} />
      </td>
      <td className="px-4 py-2.5 text-center">
        {gap.ready === null ? (
          <span className="text-muted-foreground">—</span>
        ) : gap.ready ? (
          <span className="font-bold text-green-600">✓</span>
        ) : (
          <span className="font-bold text-red-600">✗</span>
        )}
      </td>
      <td className="px-4 py-2.5 text-xs text-red-700">
        {gap.gaps.length ? gap.gaps.join(", ") : gap.ready ? "" : "—"}
      </td>
    </tr>
  );
}
