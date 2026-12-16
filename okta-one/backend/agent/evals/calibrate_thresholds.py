"""
One-shot script: fetch scores from the latest sanity-small-prod experiment,
compute P25 and stdev per evaluator, and suggest thresholds (P25 - 1σ, floor 0).
"""
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).resolve().parents[1] / ".env", override=False)

from langsmith import Client  # noqa: E402

DATASET_NAMES = ["sanity-small-prod", "routing-sanity"]


def main():
    client = Client()

    all_scores: dict[str, list[float]] = defaultdict(list)

    for DATASET_NAME in DATASET_NAMES:
        # Find dataset
        datasets = list(client.list_datasets(dataset_name=DATASET_NAME))
        if not datasets:
            print(f"Dataset '{DATASET_NAME}' not found — skipping")
            continue
        ds = datasets[0]
        print(f"Dataset: {ds.name}  (id={ds.id})")

        # Find most-recent experiment
        projects = list(client.list_projects(reference_dataset_id=ds.id))
        if not projects:
            print("  No experiments found — skipping\n")
            continue

        latest = sorted(projects, key=lambda p: str(p.start_time or ""), reverse=True)[0]
        print(f"  Experiment: {latest.name}  (started {latest.start_time})")

        # Collect scores keyed by evaluator name
        scores: dict[str, list[float]] = defaultdict(list)
        runs = list(client.list_runs(project_name=latest.name, is_root=True))
        print(f"  Runs: {len(runs)}\n")

        for run in runs:
            for fb in client.list_feedback(run_ids=[run.id]):
                if fb.score is not None:
                    scores[fb.key].append(fb.score)
                    all_scores[fb.key].append(fb.score)

        if not scores:
            print("  No feedback scores found\n")
            continue

        _print_table(scores, title=f"--- {DATASET_NAME} ---")

    # Combined view
    if all_scores:
        _print_table(all_scores, title="=== COMBINED (all datasets) ===", show_suggested=True)


def _print_table(scores, title="", show_suggested=False):
    print(f"\n{title}")
    print(f"  {'Evaluator':<28s} {'n':>4s} {'mean':>6s} {'med':>6s} {'P25':>6s} {'min':>6s} {'max':>6s} {'stdev':>6s} {'sugg':>6s}")
    print("  " + "-" * 96)

    suggested = {}
    for key in sorted(scores.keys()):
        vals = scores[key]
        if not vals:
            continue
        n = len(vals)
        mn = min(vals)
        mx = max(vals)
        mean = statistics.mean(vals)
        median = statistics.median(vals)
        sv = sorted(vals)
        p25 = sv[max(0, n // 4 - 1)] if n >= 4 else mn
        stdev = statistics.stdev(vals) if n > 1 else 0.0
        thr = max(0.0, round(p25 - stdev, 2))
        suggested[key] = thr
        print(f"  {key:<28s} {n:4d} {mean:6.3f} {median:6.3f} {p25:6.3f} {mn:6.3f} {mx:6.3f} {stdev:6.3f} {thr:6.2f}")

    if show_suggested:
        print("\n--- Suggested PASS_THRESHOLDS snippet ---")
        print("PASS_THRESHOLDS = {")
        for k, v in sorted(suggested.items()):
            print(f'    "{k}": {v},')
        print("}")


if __name__ == "__main__":
    main()
