#!/usr/bin/env python3
"""
Run comparative performance tests across environments.
Generates side-by-side comparison reports.
"""

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def run_test(environment: str, output_file: str):
    """Run performance test against specified environment."""
    print(f"\n{'='*60}")
    print(f"Running test against {environment.upper()} environment")
    print(f"{'='*60}")
    
    cmd = [
        "python", "-m", "testing.cli", "load",
        "--mode", "concurrent",
        "--num-queries", "20",
        "--workers", "5",
        "--output", output_file,
        "--format", "json"
    ]
    
    env_vars = {"TEST_ENV": environment}
    
    result = subprocess.run(
        cmd,
        env={**subprocess.os.environ, **env_vars},
        capture_output=True,
        text=True
    )
    
    if result.returncode != 0:
        print(f"❌ Test failed for {environment}")
        print(result.stderr)
        return None
    
    print(f"✅ Test completed for {environment}")
    
    with open(output_file, 'r') as f:
        return json.load(f)


def compare_results(prod_results, test_results):
    """Generate comparison report."""
    print("\n" + "="*60)
    print("PERFORMANCE COMPARISON: PROD vs TEST")
    print("="*60 + "\n")
    
    # Extract metrics
    prod_perf = prod_results["load_performance"]
    test_perf = test_results["load_performance"]
    
    prod_latency = prod_perf["latency_stats"]
    test_latency = test_perf["latency_stats"]
    
    # Success Rate
    print("SUCCESS RATE:")
    print(f"  Production: {prod_perf['success_rate']:.1f}%")
    print(f"  Test:       {test_perf['success_rate']:.1f}%")
    print()
    
    # Latency Comparison
    print("LATENCY METRICS:")
    print(f"  Mean:")
    print(f"    Production: {prod_latency['mean']:.2f}s")
    print(f"    Test:       {test_latency['mean']:.2f}s")
    print(f"    Difference: {test_latency['mean'] - prod_latency['mean']:+.2f}s")
    print()
    
    print(f"  P95:")
    print(f"    Production: {prod_latency['p95']:.2f}s")
    print(f"    Test:       {test_latency['p95']:.2f}s")
    print(f"    Difference: {test_latency['p95'] - prod_latency['p95']:+.2f}s")
    print()
    
    print(f"  P99:")
    print(f"    Production: {prod_latency['p99']:.2f}s")
    print(f"    Test:       {test_latency['p99']:.2f}s")
    print(f"    Difference: {test_latency['p99'] - prod_latency['p99']:+.2f}s")
    print()
    
    # Throughput
    print("THROUGHPUT:")
    prod_qps = prod_perf["throughput"]["queries_per_second"]
    test_qps = test_perf["throughput"]["queries_per_second"]
    print(f"  Production: {prod_qps:.2f} qps")
    print(f"  Test:       {test_qps:.2f} qps")
    print(f"  Difference: {test_qps - prod_qps:+.2f} qps")
    print()
    
    # Memory
    prod_mem = prod_results["resource_monitoring"]["process_memory"]
    test_mem = test_results["resource_monitoring"]["process_memory"]
    
    print("MEMORY USAGE:")
    print(f"  Production Growth: {prod_mem['trend']:+.1f}%")
    print(f"  Test Growth:       {test_mem['trend']:+.1f}%")
    
    if prod_mem.get("potential_leak"):
        print(f"  ⚠️  Production shows potential memory leak")
    if test_mem.get("potential_leak"):
        print(f"  ⚠️  Test shows potential memory leak")
    
    print("\n" + "="*60)


def main():
    """Run comparative tests."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = Path("testing/data/results/comparison")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    prod_file = output_dir / f"prod_{timestamp}.json"
    test_file = output_dir / f"test_{timestamp}.json"
    
    print("\n🧪 Starting Comparative Performance Test")
    print(f"Timestamp: {timestamp}")
    
    # Run tests
    prod_results = run_test("prod", str(prod_file))
    if prod_results is None:
        sys.exit(1)
    
    test_results = run_test("test", str(test_file))
    if test_results is None:
        sys.exit(1)
    
    # Compare
    compare_results(prod_results, test_results)
    
    print(f"\n✅ Comparison complete!")
    print(f"   Production results: {prod_file}")
    print(f"   Test results:       {test_file}")


if __name__ == "__main__":
    main()
