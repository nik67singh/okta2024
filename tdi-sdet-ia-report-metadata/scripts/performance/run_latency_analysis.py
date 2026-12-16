#!/usr/bin/env python3
"""
Quick Latency Distribution Analysis for Dev Environment

Runs a safe load test (10 users) and generates latency distribution report.
Based on validated safe limits from DEV_CAPACITY_CONFIGURATION.md
"""

import subprocess
import sys
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any
import statistics

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from tdi_ai_testing.utils.metrics import MetricsCollector


class LatencyAnalyzer:
    """Analyze latency distribution from test results."""

    def __init__(self, results_file: str):
        """Initialize analyzer with results file."""
        self.results_file = results_file
        self.results = self._load_results()

    def _load_results(self) -> Dict[str, Any]:
        """Load results from JSON file."""
        try:
            with open(self.results_file, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            print(f"❌ Results file not found: {self.results_file}")
            return {}
        except json.JSONDecodeError:
            print(f"❌ Invalid JSON in results file: {self.results_file}")
            return {}

    def extract_latencies(self) -> List[float]:
        """Extract all latency values from results."""
        latencies = []

        # Try different result structures
        if "latencies" in self.results:
            latencies = self.results["latencies"]
        elif "results" in self.results and isinstance(self.results["results"], list):
            for result in self.results["results"]:
                if "latency" in result:
                    latencies.append(result["latency"])

        return latencies

    def calculate_distribution(self) -> Dict[str, float]:
        """Calculate latency distribution statistics."""
        latencies = self.extract_latencies()

        if not latencies:
            return {}

        metrics = MetricsCollector.calculate_latency_metrics(latencies)

        # Add additional percentiles
        sorted_latencies = sorted(latencies)
        n = len(sorted_latencies)

        metrics.update({
            "p10": sorted_latencies[int(n * 0.10)] if n > 0 else 0,
            "p25": sorted_latencies[int(n * 0.25)] if n > 0 else 0,
            "p50": metrics["median"],  # Alias for consistency
            "p75": sorted_latencies[int(n * 0.75)] if n > 0 else 0,
            "p90": sorted_latencies[int(n * 0.90)] if n > 0 else 0,
            "count": n,
        })

        return metrics

    def print_distribution_report(self):
        """Print formatted latency distribution report."""
        dist = self.calculate_distribution()

        if not dist:
            print("❌ No latency data found in results")
            return

        print("\n" + "="*70)
        print("📊 LATENCY DISTRIBUTION REPORT - Dev Environment")
        print("="*70)
        print(f"\n📅 Analysis Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"📁 Results File: {self.results_file}")
        print(f"📈 Sample Size: {dist['count']} requests")
        print("\n" + "-"*70)
        print("LATENCY STATISTICS (seconds)")
        print("-"*70)
        print(f"  Minimum:          {dist['min']:.3f}s")
        print(f"  Maximum:          {dist['max']:.3f}s")
        print(f"  Mean (Average):   {dist['mean']:.3f}s")
        print(f"  Std Deviation:    {dist['stdev']:.3f}s")
        print("\n" + "-"*70)
        print("PERCENTILE DISTRIBUTION")
        print("-"*70)
        print(f"  P10 (10th):       {dist['p10']:.3f}s")
        print(f"  P25 (25th):       {dist['p25']:.3f}s")
        print(f"  P50 (Median):     {dist['p50']:.3f}s")
        print(f"  P75 (75th):       {dist['p75']:.3f}s")
        print(f"  P90 (90th):       {dist['p90']:.3f}s")
        print(f"  P95 (95th):       {dist['p95']:.3f}s")
        print(f"  P99 (99th):       {dist['p99']:.3f}s")
        print("\n" + "-"*70)
        print("LATENCY SPREAD ANALYSIS")
        print("-"*70)

        # Calculate spreads
        p50_p95_gap = dist['p95'] - dist['p50']
        p95_p99_gap = dist['p99'] - dist['p95']

        print(f"  P50-P95 Gap:      {p50_p95_gap:.3f}s ({p50_p95_gap/dist['p50']*100:.1f}% of P50)")
        print(f"  P95-P99 Gap:      {p95_p99_gap:.3f}s ({p95_p99_gap/dist['p95']*100:.1f}% of P95)")
        print(f"  Max-P99 Gap:      {dist['max'] - dist['p99']:.3f}s")

        # Health assessment
        print("\n" + "-"*70)
        print("HEALTH ASSESSMENT")
        print("-"*70)

        if p50_p95_gap / dist['p50'] < 0.5:
            print("  ✅ Low tail latency variance (P50-P95 gap < 50%)")
        elif p50_p95_gap / dist['p50'] < 1.0:
            print("  ⚠️  Moderate tail latency variance (P50-P95 gap < 100%)")
        else:
            print("  🚨 High tail latency variance (P50-P95 gap > 100%)")

        # Compare with known baselines
        if dist['p95'] < 5.0:
            print(f"  ✅ P95 latency under safe threshold (< 5.0s)")
        elif dist['p95'] < 10.0:
            print(f"  ⚠️  P95 latency in degraded zone (5-10s)")
        else:
            print(f"  🚨 P95 latency exceeds safe limits (> 10s)")

        print("\n" + "="*70)
        print("\n📝 Reference: Safe dev limits = 10 users @ 10 RPS → P95 ~4.85s")
        print("   See: DEV_CAPACITY_CONFIGURATION.md for full baseline data")
        print("\n")


def run_latency_test(test_type: str = "sustained", n_users: int = 10):
    """
    Run a performance test and analyze latency distribution.

    Args:
        test_type: Type of test (baseline, concurrent, sustained)
        n_users: Number of concurrent users (default: 10 for dev safe limit)
    """
    print(f"\n🚀 Starting Latency Analysis Test")
    print(f"   Test Type: {test_type}")
    print(f"   Users: {n_users}")
    print(f"   Environment: dev")
    print(f"   Bot: external_cs")
    print("\n" + "="*70)

    # Map test type to test file
    test_files = {
        "baseline": "load_sequential_endpoint.py",
        "concurrent": "load_concurrent_endpoint.py",
        "sustained": "load_sustained_endpoint.py",
    }

    test_file = test_files.get(test_type, "load_sustained_endpoint.py")
    test_path = f"tdi_ai_testing/performance/pytest_tests/{test_file}"

    # Generate timestamp for reports
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_report = f"test_reports/latency_analysis_{test_type}_{timestamp}.html"
    json_report = f"test_reports/latency_analysis_{test_type}_{timestamp}.json"

    # Build pytest command
    cmd = [
        "pytest",
        test_path,
        "--bot=external_cs",
        "--env=dev",
        "-v",
        "--tb=short",
        f"--html={html_report}",
        "--self-contained-html",
    ]

    print(f"\n📝 Running: {' '.join(cmd)}\n")

    try:
        # Run test from project root
        result = subprocess.run(
            cmd,
            cwd=project_root,
            capture_output=True,
            text=True,
            timeout=1200  # 20 minute timeout
        )

        print(result.stdout)

        if result.returncode != 0:
            print("\n⚠️  Test completed with errors:")
            print(result.stderr)
        else:
            print(f"\n✅ Test completed successfully!")

        print(f"\n📄 HTML Report: {html_report}")

        # Try to analyze results if JSON exists
        if Path(json_report).exists():
            print(f"📊 Analyzing results from: {json_report}")
            analyzer = LatencyAnalyzer(json_report)
            analyzer.print_distribution_report()
        else:
            print(f"\n⚠️  JSON report not found at: {json_report}")
            print("   Check HTML report for results")

        return result.returncode == 0

    except subprocess.TimeoutExpired:
        print("\n❌ Test timed out after 20 minutes")
        return False
    except Exception as e:
        print(f"\n❌ Error running test: {e}")
        return False


def analyze_existing_results(results_file: str):
    """Analyze an existing results file."""
    print(f"\n🔍 Analyzing existing results: {results_file}\n")

    if not Path(results_file).exists():
        print(f"❌ File not found: {results_file}")
        return False

    analyzer = LatencyAnalyzer(results_file)
    analyzer.print_distribution_report()
    return True


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Run latency distribution analysis for dev environment"
    )
    parser.add_argument(
        "--test-type",
        choices=["baseline", "concurrent", "sustained"],
        default="sustained",
        help="Type of performance test to run (default: sustained)"
    )
    parser.add_argument(
        "--users",
        type=int,
        default=10,
        help="Number of concurrent users (default: 10, dev safe limit)"
    )
    parser.add_argument(
        "--analyze-only",
        type=str,
        metavar="RESULTS_FILE",
        help="Only analyze an existing results JSON file, don't run tests"
    )

    args = parser.parse_args()

    if args.analyze_only:
        success = analyze_existing_results(args.analyze_only)
    else:
        success = run_latency_test(args.test_type, args.users)

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
