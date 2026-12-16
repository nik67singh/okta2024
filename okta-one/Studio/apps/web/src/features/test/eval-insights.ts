import { EVAL_PASS_CRITERIA } from "@/types/studio-status";

// Shared, framework-agnostic computation for eval reporting — no DOM/HTML/React
// dependencies, so this is importable from both the standalone HTML export
// (eval-report-template.ts) and React components (eval-*-panel.tsx).

// hitl_2turn: 2-turn HITL gate eval (Turn 1/2 Routed, Turn 2 HITL columns).
// routing_quality: routing + correctness/hallucination — the long-standing
// default display (what "legal and others" refers to).
// full_quality: routing_quality plus relevance/specificity/format_compliance.
export type EvalType = "hitl_2turn" | "routing_quality" | "full_quality";

export type EvalRunRow = {
  experiment: string;
  eval_type: EvalType;
  question: string;
  expected_skill: string;
  routed_skill: string;
  routed_skills: string[];
  // 2-turn routing evals: turn 1 (the dataset prompt) is capture-only; turn 2
  // (the follow-up) is the asserted turn. Empty for single-turn datasets, in
  // which case routed_skill/routed_skills/match already reflect turn 1.
  turn1_routed_skills: string[];
  turn2_routed_skills: string[];
  followup_message: string;
  // Turn-2 HITL interrupt: "tool_approval" means the ticket-submission gate
  // fired (the asserted pass condition for 2-turn evals); form is its title.
  turn2_hitl_type: string;
  turn2_hitl_form: string;
  turn2_hitl_form_id: string;
  turn2_hitl_category: string;
  // Which turn the tool_approval gate fired on: 1, 2, or 0 (none).
  hitl_turn: number;
  match: boolean | null;
  agent_answer: string;
  reference_answer: string;
  correctness_score: number | null;
  correctness_reason: string;
  hallucination_score: number | null;
  hallucination_reason: string;
  unsupported_claim_count: number | null;
  // full_quality only — null for hitl_2turn/routing_quality runs.
  relevance_score: number | null;
  relevance_reason: string;
  specificity_score: number | null;
  specificity_reason: string;
  format_compliance_score: number | null;
  format_compliance_reason: string;
  citations: Array<{ uri: string; title: string }>;
  error: string | null;
  hitl_interrupted: boolean;
  hitl_response: string;
  kendra_context: {
    context_text?: string;
    source_docs?: Array<{ title?: string; uri?: string; excerpt?: string }>;
  } | null;
};

export type EvalReportMeta = {
  datasetName: string;
  experimentCount: number;
};

export type SkillFlag = {
  text: string;
  // 1-indexed row numbers (matching the "#" column in Results) that
  // contributed to this flag, so the user can jump straight to them.
  rows: number[];
};

export type SkillInsight = {
  skill: string;
  total: number;
  routingAccuracy: number | null; // % correctly routed
  noRoutePct: number | null; // % that got (none)
  hitlPct: number | null; // % HITL-interrupted
  avgCorrectness: number | null; // avg correctness score 0-1
  avgFaithfulness: number | null; // avg faithfulness score 0-1
  noContextPct: number | null; // % with no kendra context
  overCautiousPct: number | null; // % where judge flagged refusal
  hallucinationPct: number | null; // % where judge flagged unsupported facts
  shortQPct: number | null; // % questions ≤2 words
  flags: SkillFlag[]; // triggered thresholds, with the rows that caused them
};

export const OVER_CAUTIOUS_KWS = [
  "declined",
  "refused",
  "deferred",
  "deflected",
  "redirected",
  "did not answer",
  "did not attempt",
  "rather than providing",
  "failed to provide",
  "chose not to",
];
export const HALLUCINATION_KWS = [
  "not appear in",
  "not in the retrieved",
  "not supported by",
  "not present in",
  "fabricat",
  "invented",
  "does not appear",
  "not found in",
  "not mentioned in",
];

export function computeInsights(runs: EvalRunRow[]): SkillInsight[] {
  // Attach 1-indexed row numbers (matching the "#" column in Results) before
  // grouping, so flags can point back to the exact rows that triggered them.
  const numbered = runs.map((r, i) => ({ r, rowNum: i + 1 }));

  // Group by expected skill
  const bySkill = new Map<string, Array<{ r: EvalRunRow; rowNum: number }>>();
  for (const item of numbered) {
    const s = item.r.expected_skill || "(unknown)";
    if (!bySkill.has(s)) bySkill.set(s, []);
    bySkill.get(s)!.push(item);
  }

  const insights: SkillInsight[] = [];

  for (const [skill, skillItems] of bySkill) {
    const n = skillItems.length;
    const scored = skillItems.filter((x) => x.r.correctness_score !== null);
    const faithScored = skillItems.filter(
      (x) => x.r.hallucination_score !== null,
    );
    const reasoned = skillItems.filter((x) => x.r.correctness_reason);

    const pct = (num: number, den: number) => (den > 0 ? num / den : null);
    const avg = (vals: number[]) =>
      vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
    const rowsOf = (items: Array<{ rowNum: number }>) =>
      items.map((x) => x.rowNum);

    const routedItems = skillItems.filter((x) => x.r.match === true);
    const noRouteItems = skillItems.filter(
      (x) => !x.r.routed_skill || x.r.routed_skill === "(none)",
    );
    const hitlItems = skillItems.filter((x) => x.r.hitl_interrupted);
    const noCtxItems = skillItems.filter(
      (x) =>
        !x.r.kendra_context?.context_text?.trim() &&
        !x.r.kendra_context?.source_docs?.length,
    );
    const shortQItems = skillItems.filter(
      (x) => x.r.question.trim().split(/\s+/).length <= 2,
    );

    const overCautiousItems = reasoned.filter((x) =>
      OVER_CAUTIOUS_KWS.some((kw) =>
        x.r.correctness_reason.toLowerCase().includes(kw),
      ),
    );
    const hallucinationItems = reasoned.filter((x) =>
      HALLUCINATION_KWS.some((kw) =>
        x.r.correctness_reason.toLowerCase().includes(kw),
      ),
    );

    const avgCorr = avg(scored.map((x) => x.r.correctness_score!));
    const avgFaith = avg(faithScored.map((x) => x.r.hallucination_score!));
    const hitlPct = pct(hitlItems.length, n)!;
    const ocPct = pct(overCautiousItems.length, reasoned.length)!;
    const halPct = pct(hallucinationItems.length, reasoned.length)!;
    const noCtxPct = pct(noCtxItems.length, n)!;
    const shortPct = pct(shortQItems.length, n)!;

    const flags: SkillFlag[] = [];
    if (hitlPct >= 0.3)
      flags.push({
        text: `High HITL rate (${(hitlPct * 100).toFixed(0)}% of questions interrupted)`,
        rows: rowsOf(hitlItems),
      });
    if (noCtxPct >= 0.5)
      flags.push({
        text: `No knowledge base context for ${(noCtxPct * 100).toFixed(0)}% of questions`,
        rows: rowsOf(noCtxItems),
      });
    if (ocPct >= 0.3 && reasoned.length >= 3)
      flags.push({
        text: `Agent declined to answer in ${(ocPct * 100).toFixed(0)}% of scored responses`,
        rows: rowsOf(overCautiousItems),
      });
    if (halPct >= 0.1 && reasoned.length >= 3)
      flags.push({
        text: `Unsupported facts detected in ${(halPct * 100).toFixed(0)}% of scored responses`,
        rows: rowsOf(hallucinationItems),
      });
    if (shortPct >= 0.3)
      flags.push({
        text: `${(shortPct * 100).toFixed(0)}% of questions are ≤2 words — routing may be unreliable for terse queries`,
        rows: rowsOf(shortQItems),
      });
    if (pct(noRouteItems.length, n)! >= 0.4)
      flags.push({
        text: `${(pct(noRouteItems.length, n)! * 100).toFixed(0)}% of questions not routed to any skill`,
        rows: rowsOf(noRouteItems),
      });
    if (avgCorr !== null && avgCorr < 0.5)
      flags.push({
        text: `Average correctness below 50%`,
        rows: rowsOf(scored),
      });

    insights.push({
      skill,
      total: n,
      routingAccuracy: pct(routedItems.length, n),
      noRoutePct: pct(noRouteItems.length, n),
      hitlPct,
      avgCorrectness: avgCorr,
      avgFaithfulness: avgFaith,
      noContextPct: noCtxPct,
      overCautiousPct: ocPct,
      hallucinationPct: halPct,
      shortQPct: shortPct,
      flags,
    });
  }

  return insights.sort(
    (a, b) => b.flags.length - a.flags.length || b.total - a.total,
  );
}

export function fmtPct(v: number | null): string {
  return v !== null ? `${(v * 100).toFixed(0)}%` : "—";
}

// Pure tier classifiers — HTML wraps these in a <span class="chip">, React
// wraps them in a Badge/colored div. Neither renderer duplicates the
// threshold logic.
export type ScoreTier = "green" | "yellow" | "red" | "none";

export function scoreTier(v: number | null): ScoreTier {
  if (v === null) return "none";
  return v >= 0.8 ? "green" : v >= 0.6 ? "yellow" : "red";
}

// Hallucination % — lower is better, so colour thresholds are inverted.
export function hallucinationTier(v: number | null): ScoreTier {
  if (v === null) return "none";
  return v <= 0.2 ? "green" : v <= 0.4 ? "yellow" : "red";
}

// Same bar as the overall "Ready for Approval" stat: routing >= 80%,
// correctness >= 80%, hallucination < 20%.
export const READY_ROUTING_MIN = EVAL_PASS_CRITERIA.routing;
export const READY_CORRECTNESS_MIN = EVAL_PASS_CRITERIA.correctness;
export const READY_HALLUCINATION_MAX = EVAL_PASS_CRITERIA.hallucinationRate;

export function skillReadyGap(ins: SkillInsight): {
  ready: boolean | null;
  gaps: string[];
} {
  const hallucination =
    ins.avgFaithfulness !== null ? 1 - ins.avgFaithfulness : null;
  if (
    ins.routingAccuracy === null ||
    ins.avgCorrectness === null ||
    hallucination === null
  ) {
    return { ready: null, gaps: [] };
  }

  const gaps: string[] = [];
  if (ins.routingAccuracy < READY_ROUTING_MIN) {
    gaps.push(
      `Routing +${((READY_ROUTING_MIN - ins.routingAccuracy) * 100).toFixed(0)}pt`,
    );
  }
  if (ins.avgCorrectness < READY_CORRECTNESS_MIN) {
    gaps.push(
      `Correctness +${((READY_CORRECTNESS_MIN - ins.avgCorrectness) * 100).toFixed(0)}pt`,
    );
  }
  if (hallucination >= READY_HALLUCINATION_MAX) {
    gaps.push(
      `Hallucination -${((hallucination - READY_HALLUCINATION_MAX) * 100).toFixed(0)}pt`,
    );
  }

  return { ready: gaps.length === 0, gaps };
}

export function computeStats(runs: EvalRunRow[]) {
  const total = runs.length;
  const matched = runs.filter((r) => r.match === true).length;
  const accuracy = total > 0 ? ((matched / total) * 100).toFixed(1) : "—";

  const avgOf = (vals: (number | null)[]) => {
    const nums = vals.filter((v): v is number => v !== null);
    return nums.length
      ? ((nums.reduce((a, b) => a + b, 0) / nums.length) * 100).toFixed(1) + "%"
      : "—";
  };

  // Invert faithfulness score → hallucination % (lower is better)
  const hallScores = runs
    .map((r) => r.hallucination_score)
    .filter((v): v is number => v !== null)
    .map((v) => 1 - v);
  const avgHallucination = hallScores.length
    ? (
        (hallScores.reduce((a, b) => a + b, 0) / hallScores.length) *
        100
      ).toFixed(1) + "%"
    : "—";

  const corrScores = runs
    .map((r) => r.correctness_score)
    .filter((v): v is number => v !== null);
  const avgCorrNum = corrScores.length
    ? corrScores.reduce((a, b) => a + b, 0) / corrScores.length
    : null;
  const avgHallNum = hallScores.length
    ? hallScores.reduce((a, b) => a + b, 0) / hallScores.length
    : null;
  const routingAccuracyNum = total > 0 ? matched / total : null;
  // Ready for approval: routing > 80%, avg correctness > 80%, avg hallucination < 20%
  const ready =
    routingAccuracyNum !== null && avgCorrNum !== null && avgHallNum !== null
      ? routingAccuracyNum >= 0.8 && avgCorrNum >= 0.8 && avgHallNum < 0.2
      : null;

  return {
    total,
    accuracy: accuracy === "—" ? "—" : accuracy + "%",
    avgCorrectness: avgOf(runs.map((r) => r.correctness_score)),
    avgHallucination,
    ready,
    uniqueSkills: [
      ...new Set(runs.map((r) => r.routed_skill).filter(Boolean)),
    ].sort(),
  };
}
