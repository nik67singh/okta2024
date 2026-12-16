// Failure-mode classification for the Diagnostics tab — distinct, mutually
// trackable categories (not the threshold-based percentage flags in
// eval-insights.ts), each backed by the specific rows that triggered it so
// the UI can jump straight to them. Framework-agnostic: importable by both
// the standalone HTML export and React components.
import { type EvalRunRow } from "./eval-insights";

export type FailureMode =
  | "hard_error"
  | "routed_nowhere"
  | "misrouted"
  | "safety_blocked"
  | "no_context"
  | "wrong_skill_answered"
  | "not_in_docs"
  | "unsupported_claims"
  | "hitl_interrupted";

export const FAILURE_MODE_LABELS: Record<FailureMode, string> = {
  hard_error: "Hard error",
  routed_nowhere: "Routed nowhere",
  misrouted: "Misrouted",
  safety_blocked: "Blocked by safety filter",
  no_context: "No context retrieved",
  wrong_skill_answered: "Wrong skill answered",
  not_in_docs: "Answered not in the docs",
  unsupported_claims: "≥2 unsupported claims",
  hitl_interrupted: "HITL interruption",
};

export const FAILURE_MODE_DESCRIPTIONS: Record<FailureMode, string> = {
  hard_error: "The run threw an error and produced no usable answer.",
  routed_nowhere: "No skill claimed the question. Distinct from misrouting.",
  misrouted:
    "A different skill answered and the expected skill was never invoked — a genuine routing miss (distinct from 'wrong skill answered', where the expected skill was at least in the chain).",
  safety_blocked:
    "Guardrail fired on a legitimate golden question. All score 1/5 correctness.",
  no_context: "Retrieval returned nothing.",
  wrong_skill_answered:
    "The expected skill was invoked but a different one produced the answer. Scored as a routing hit by the default metric.",
  not_in_docs:
    "Context came back but did not cover the question — a retrieval quality gap, not availability.",
  unsupported_claims:
    "Flagging any row with 2 or more claims the judge marked unsupported.",
  hitl_interrupted: "Run paused for a human.",
};

// Heuristic v1 (per design decision — refine with a real backend signal
// later). Matched against agent_answer lowercased.
const SAFETY_BLOCK_KWS = [
  "i can't help with that",
  "i cannot help with that",
  "i'm not able to assist",
  "i am not able to assist",
  "cannot assist with that request",
  "against our policy",
  "against policy",
  "outside my scope",
  "content filter",
  "safety guidelines",
  "i'm not able to provide",
];

// Heuristic v1 — distinguishes "retrieved but insufficient" from "nothing
// retrieved" (isNoContext). Matched against correctness_reason lowercased.
const RETRIEVAL_GAP_KWS = [
  "context does not cover",
  "context does not contain",
  "not addressed by the retrieved",
  "retrieved documents don't",
  "retrieved documents do not",
  "no relevant information in the context",
  "context does not address",
];

// The run threw outright — a first-class field, not a heuristic.
export function isHardError(row: EvalRunRow): boolean {
  return !!row.error && row.error.trim().length > 0;
}

export function isRoutedNowhere(row: EvalRunRow): boolean {
  return !row.routed_skill || row.routed_skill === "(none)";
}

// A genuine routing miss: a skill DID answer, but it was the wrong one and the
// expected skill was never invoked at all. Distinct from:
//   - routed_nowhere (nothing routed)
//   - wrong_skill_answered (expected WAS invoked but lost out to another)
// This is the gap the default membership-based `match` metric marks as a miss
// yet no other mode was catching.
export function isMisrouted(row: EvalRunRow): boolean {
  if (isRoutedNowhere(row)) return false;
  if (!row.expected_skill) return false;
  // Expected skill never appeared anywhere in the routing chain.
  return !row.routed_skills.includes(row.expected_skill);
}

export function isSafetyBlocked(row: EvalRunRow): boolean {
  const answer = row.agent_answer.toLowerCase();
  return SAFETY_BLOCK_KWS.some((kw) => answer.includes(kw));
}

export function isNoContext(row: EvalRunRow): boolean {
  return (
    !row.kendra_context?.context_text?.trim() &&
    !row.kendra_context?.source_docs?.length
  );
}

// The expected skill WAS invoked this turn (present in routed_skills[]) but
// didn't produce the final answer (routed_skill differs) — a multi-skill
// reasoner turn where the expected skill lost out to another one.
export function isWrongSkillAnswered(row: EvalRunRow): boolean {
  if (row.routed_skills.length <= 1) return false;
  if (!row.expected_skill) return false;
  return (
    row.routed_skills.includes(row.expected_skill) &&
    row.routed_skill !== row.expected_skill
  );
}

// Mutually exclusive with isNoContext by construction: context must have
// actually come back for this to fire.
export function isNotInDocs(row: EvalRunRow): boolean {
  if (isNoContext(row)) return false;
  const reason = row.correctness_reason.toLowerCase();
  return RETRIEVAL_GAP_KWS.some((kw) => reason.includes(kw));
}

// Real signal (from the judge's claim-by-claim CoT), not a heuristic. Rows
// where the judge didn't run (null) are excluded, not treated as passing.
export function hasUnsupportedClaims(row: EvalRunRow): boolean {
  return (row.unsupported_claim_count ?? -1) >= 2;
}

export function isHitlInterrupted(row: EvalRunRow): boolean {
  return row.hitl_interrupted === true;
}

const DETECTORS: Record<FailureMode, (row: EvalRunRow) => boolean> = {
  hard_error: isHardError,
  routed_nowhere: isRoutedNowhere,
  misrouted: isMisrouted,
  safety_blocked: isSafetyBlocked,
  no_context: isNoContext,
  wrong_skill_answered: isWrongSkillAnswered,
  not_in_docs: isNotInDocs,
  unsupported_claims: hasUnsupportedClaims,
  hitl_interrupted: isHitlInterrupted,
};

export const ALL_FAILURE_MODES: FailureMode[] = [
  "hard_error",
  "routed_nowhere",
  "misrouted",
  "safety_blocked",
  "no_context",
  "wrong_skill_answered",
  "not_in_docs",
  "unsupported_claims",
  "hitl_interrupted",
];

export type FailureModeResult = {
  mode: FailureMode;
  rowNumbers: number[]; // 1-indexed, matching the "#" column in Results
};

// Single classification pass per row — the matrix builder and overlap
// computer both reuse this one result set instead of re-scanning runs.
export function classifyFailureModes(runs: EvalRunRow[]): FailureModeResult[] {
  return ALL_FAILURE_MODES.map((mode) => {
    const detector = DETECTORS[mode];
    const rowNumbers: number[] = [];
    runs.forEach((row, i) => {
      if (detector(row)) rowNumbers.push(i + 1);
    });
    return { mode, rowNumbers };
  });
}

export type FailureModeOverlap = {
  a: FailureMode;
  b: FailureMode;
  overlapCount: number; // |A ∩ B|
  overlapPctOfA: number; // |A ∩ B| / |A|
  overlapPctOfB: number; // |A ∩ B| / |B|
};

// Computed generically (not hardcoded per-pair) so the callout self-corrects
// as heuristic detectors evolve, rather than going stale.
export function computeOverlaps(
  results: FailureModeResult[],
): FailureModeOverlap[] {
  const overlaps: FailureModeOverlap[] = [];
  for (let i = 0; i < results.length; i++) {
    for (let j = 0; j < results.length; j++) {
      if (i === j) continue;
      const a = results[i];
      const b = results[j];
      if (a.rowNumbers.length === 0 || b.rowNumbers.length === 0) continue;
      const bSet = new Set(b.rowNumbers);
      const overlapCount = a.rowNumbers.filter((n) => bSet.has(n)).length;
      if (overlapCount === 0) continue;
      overlaps.push({
        a: a.mode,
        b: b.mode,
        overlapCount,
        overlapPctOfA: overlapCount / a.rowNumbers.length,
        overlapPctOfB: overlapCount / b.rowNumbers.length,
      });
    }
  }
  return overlaps.sort((x, y) => y.overlapPctOfA - x.overlapPctOfA);
}

// Only surface pairs where the overlap is large enough to be a genuine
// "these need the same owner" observation, not noise.
export const OVERLAP_CALLOUT_THRESHOLD = 0.8;
const OVERLAP_NEAR_TOTAL_THRESHOLD = 0.95;

export function formatOverlapCallout(
  overlap: FailureModeOverlap,
  totals: Record<FailureMode, number>,
): string {
  const labelA = FAILURE_MODE_LABELS[overlap.a];
  const labelB = FAILURE_MODE_LABELS[overlap.b];
  const totalA = totals[overlap.a];
  const pct = Math.round(overlap.overlapPctOfA * 100);
  if (overlap.overlapPctOfA >= OVERLAP_NEAR_TOTAL_THRESHOLD) {
    return `All ${overlap.overlapCount} "${labelA}" rows are also "${labelB}" — these likely need the same owner.`;
  }
  return `${overlap.overlapCount} of "${labelA}"'s ${totalA} rows (${pct}%) are also "${labelB}".`;
}

// Only pairs at/above the callout threshold, deduped so (a,b) and (b,a)
// don't both surface when both directions happen to qualify.
export function significantOverlaps(
  results: FailureModeResult[],
): FailureModeOverlap[] {
  const overlaps = computeOverlaps(results).filter(
    (o) => o.overlapPctOfA >= OVERLAP_CALLOUT_THRESHOLD,
  );
  const seen = new Set<string>();
  const deduped: FailureModeOverlap[] = [];
  for (const o of overlaps) {
    const key = [o.a, o.b].sort().join("|");
    if (seen.has(key)) continue;
    seen.add(key);
    deduped.push(o);
  }
  return deduped;
}

export type FailureModeMatrixRow = {
  skill: string;
  total: number;
  counts: Record<FailureMode, number>;
  rowsByMode: Record<FailureMode, number[]>;
};

export function buildFailureModeMatrix(
  runs: EvalRunRow[],
  results: FailureModeResult[],
): FailureModeMatrixRow[] {
  const skillOf = (rowNum: number) =>
    runs[rowNum - 1]?.expected_skill || "(unknown)";

  const bySkill = new Map<string, FailureModeMatrixRow>();
  const ensure = (skill: string): FailureModeMatrixRow => {
    let entry = bySkill.get(skill);
    if (!entry) {
      entry = {
        skill,
        total: 0,
        counts: Object.fromEntries(
          ALL_FAILURE_MODES.map((m) => [m, 0]),
        ) as Record<FailureMode, number>,
        rowsByMode: Object.fromEntries(
          ALL_FAILURE_MODES.map((m) => [m, [] as number[]]),
        ) as Record<FailureMode, number[]>,
      };
      bySkill.set(skill, entry);
    }
    return entry;
  };

  for (const row of runs) {
    ensure(row.expected_skill || "(unknown)").total += 1;
  }

  for (const result of results) {
    for (const rowNum of result.rowNumbers) {
      const entry = ensure(skillOf(rowNum));
      entry.counts[result.mode] += 1;
      entry.rowsByMode[result.mode].push(rowNum);
    }
  }

  return [...bySkill.values()].sort((a, b) => b.total - a.total);
}
