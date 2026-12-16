"""
Regression check script — CI step that diffs current scores against the latest baseline.

Usage:
    python evals/check_regression.py

Exits with code 1 if any metric drops more than REGRESSION_THRESHOLD (5%) from
the previous baseline. Exits with code 0 if regression check passes or if there
are fewer than two baselines to compare.
"""
import json
import sys
from pathlib import Path

BASELINES_DIR = Path(__file__).parent / "baselines"
REGRESSION_THRESHOLD = 0.05  # 5% relative drop

TRACKED_METRICS = [
    "precision_at_k",
    "recall_at_k",
    "ndcg_at_k",
    "mrr",
    "chunk_coverage",
]


def load_baselines() -> list[tuple[str, dict]]:
    """Return list of (date_str, baseline_dict) sorted oldest-first."""
    files = sorted(BASELINES_DIR.glob("*.json"))
    baselines = []
    for f in files:
        try:
            data = json.loads(f.read_text())
            baselines.append((f.stem, data))
        except (json.JSONDecodeError, KeyError) as exc:
            print(f"Warning: could not load {f.name}: {exc}", file=sys.stderr)
    return baselines


def main() -> int:
    baselines = load_baselines()

    if len(baselines) < 2:
        print(f"Only {len(baselines)} baseline(s) found — nothing to compare against. Passing.")
        return 0

    prev_date, prev = baselines[-2]
    curr_date, curr = baselines[-1]

    print(f"Comparing {curr_date} vs baseline {prev_date}")

    prev_agg = prev.get("aggregate", {})
    curr_agg = curr.get("aggregate", {})

    regressions = []
    for metric in TRACKED_METRICS:
        prev_val = prev_agg.get(metric)
        curr_val = curr_agg.get(metric)

        if prev_val is None or curr_val is None:
            print(f"  {metric}: missing in one baseline — skipping")
            continue

        if prev_val == 0.0:
            # Avoid division-by-zero; any non-zero current is an improvement
            change_pct = 0.0 if curr_val >= 0 else -100.0
        else:
            change_pct = (curr_val - prev_val) / prev_val

        direction = "+" if change_pct >= 0 else ""
        print(f"  {metric}: {prev_val:.4f} → {curr_val:.4f}  ({direction}{change_pct:.1%})")

        if change_pct < -REGRESSION_THRESHOLD:
            regressions.append((metric, prev_val, curr_val, change_pct))

    if regressions:
        print("\nREGRESSIONS DETECTED (> 5% relative drop):")
        for metric, prev_val, curr_val, change_pct in regressions:
            print(f"  {metric}: {prev_val:.4f} → {curr_val:.4f}  ({change_pct:.1%})")
        return 1

    print("\nNo regressions detected.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
