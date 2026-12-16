import type { UtteranceCollisionMatch } from "@/lib/apiClient";

export type UtteranceCollisionMatches = Record<
  string,
  UtteranceCollisionMatch[]
>;

export function severityForSimilarity(
  similarity: number,
): "high" | "medium" | "low" {
  if (similarity > 0.7) return "high";
  if (similarity >= 0.4) return "medium";
  return "low";
}

export function getRowSeverity(
  collisions: readonly UtteranceCollisionMatch[],
): "high" | "medium" | "low" | undefined {
  if (!collisions.length) return undefined;
  const severities = collisions.map((collision) =>
    severityForSimilarity(collision.similarity),
  );
  if (severities.includes("high")) return "high";
  if (severities.includes("medium")) return "medium";
  return "low";
}

// Shared across every place a severity badge is rendered (ReviewUtterances.tsx,
// EditUtterancesStep.tsx, UtteranceCollisionDetails.tsx) so the color mapping can't drift
// between them -- only the label text differs per-file (translated, so it stays local to
// each file's own `t`/`editT` import).
export const SEVERITY_BADGE_COLOR: Record<
  "high" | "medium" | "low",
  "error" | "warning" | "success"
> = {
  high: "error",
  medium: "warning",
  low: "success",
};

export function getHighestSimilarity(
  collisions: readonly UtteranceCollisionMatch[],
) {
  return Math.round(
    Math.max(...collisions.map((collision) => collision.similarity)) * 100,
  );
}

export function normalizeCollisionMatches(
  collisions: readonly UtteranceCollisionMatch[],
  checkedUtterances: readonly string[] = [],
): UtteranceCollisionMatches {
  const sources = new Map<string, Map<string, UtteranceCollisionMatch>>();
  // Empty results distinguish checked utterances from rows still awaiting a check.
  for (const utterance of checkedUtterances) {
    sources.set(utterance.trim().toLowerCase(), new Map());
  }

  for (const collision of collisions) {
    const source = collision.utterance_text.trim().toLowerCase();
    const matches =
      sources.get(source) ?? new Map<string, UtteranceCollisionMatch>();
    const key = JSON.stringify([
      collision.matched_skill_id,
      collision.matched_utterance_text.trim().toLowerCase(),
    ]);
    const previous = matches.get(key);
    if (!previous || collision.similarity > previous.similarity) {
      matches.set(key, collision);
    }
    sources.set(source, matches);
  }

  return Object.fromEntries(
    Array.from(sources, ([source, matches]) => [source, [...matches.values()]]),
  );
}
