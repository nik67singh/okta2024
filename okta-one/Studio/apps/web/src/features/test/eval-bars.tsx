"use client";

import { cn } from "@/lib/utils";
import { scoreTier, hallucinationTier } from "./eval-insights";

// Purpose-built progress bars for the eval Score tab. Not a shadcn Progress
// wrapper: @radix-ui/react-progress is single-value/single-color with no
// tick-mark or stacked-segment support — building those features on top of
// it would mean re-deriving nearly all the styling anyway. Plain divs carry
// the same ARIA semantics directly (role="progressbar" + aria-value*),
// consistent with the existing inline-style progress bar in test/page.tsx.

type Tier = "green" | "yellow" | "red";

function tierClasses(tier: Tier): {
  track: string;
  fill: string;
  text: string;
} {
  switch (tier) {
    case "green":
      return {
        track: "bg-green-100",
        fill: "bg-green-500",
        text: "text-green-700",
      };
    case "yellow":
      return {
        track: "bg-yellow-100",
        fill: "bg-yellow-500",
        text: "text-yellow-700",
      };
    case "red":
      return { track: "bg-red-100", fill: "bg-red-500", text: "text-red-700" };
  }
}

export type GateBarProps = {
  /** 0-1 */
  value: number | null;
  /** 0-1 — tick mark rendered at this position */
  target: number;
  /** true for metrics where lower is better (e.g. Unsupported %) */
  invert?: boolean;
  className?: string;
};

export function GateBar({
  value,
  target,
  invert = false,
  className,
}: GateBarProps) {
  if (value === null) {
    return <span className="text-muted-foreground text-xs">—</span>;
  }
  // Reuse the same tier thresholds as the rest of the report (eval-insights.ts)
  // so a bar's color always matches the equivalent chip/badge elsewhere.
  const computedTier = invert ? hallucinationTier(value) : scoreTier(value);
  const tier: Tier = computedTier === "none" ? "red" : computedTier;
  const { track, fill, text } = tierClasses(tier);
  const pct = Math.round(value * 100);

  return (
    <div className={cn("flex items-center gap-2", className)}>
      <div
        className={cn(
          "relative h-1.5 w-24 overflow-hidden rounded-full",
          track,
        )}
        role="progressbar"
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className={cn(
            "h-full rounded-full transition-all duration-500",
            fill,
          )}
          style={{ width: `${Math.min(100, pct)}%` }}
        />
        <div
          className="absolute top-0 h-full w-px bg-slate-400/70"
          style={{ left: `${Math.min(100, target * 100)}%` }}
          title={`Target: ${Math.round(target * 100)}%`}
        />
      </div>
      <span className={cn("text-xs font-medium tabular-nums", text)}>
        {pct}%
      </span>
    </div>
  );
}

export type ClaimsBucket = {
  label: string;
  count: number;
  tier: Tier;
};

export type StackedClaimsBarProps = {
  buckets: ClaimsBucket[];
  className?: string;
};

// Distribution of unsupported-claim counts across a skill's responses,
// ordered green→red so the "how bad does the tail get" shape is readable
// at a glance.
export function StackedClaimsBar({
  buckets,
  className,
}: StackedClaimsBarProps) {
  const total = buckets.reduce((s, b) => s + b.count, 0);
  if (total === 0) {
    return <span className="text-muted-foreground text-xs">—</span>;
  }

  return (
    <div
      className={cn(
        "flex h-4 w-32 overflow-hidden rounded-full bg-slate-100",
        className,
      )}
      role="img"
      aria-label={buckets.map((b) => `${b.label}: ${b.count}`).join(", ")}
    >
      {buckets
        .filter((b) => b.count > 0)
        .map((b, i) => {
          const { fill } = tierClasses(b.tier);
          return (
            <div
              key={i}
              className={fill}
              style={{ width: `${(b.count / total) * 100}%` }}
              title={`${b.label}: ${b.count}`}
            />
          );
        })}
    </div>
  );
}

// Buckets an array of unsupported_claim_count values into the standard
// 0 / 1-2 / 3+ distribution used by the Score tab's claims-per-response bar.
export function bucketClaimCounts(
  counts: Array<number | null>,
): ClaimsBucket[] {
  const graded = counts.filter((c): c is number => c !== null);
  const zero = graded.filter((c) => c === 0).length;
  const oneToTwo = graded.filter((c) => c >= 1 && c <= 2).length;
  const threePlus = graded.filter((c) => c >= 3).length;
  return [
    { label: "0 unsupported", count: zero, tier: "green" },
    { label: "1-2 unsupported", count: oneToTwo, tier: "yellow" },
    { label: "3+ unsupported", count: threePlus, tier: "red" },
  ];
}
