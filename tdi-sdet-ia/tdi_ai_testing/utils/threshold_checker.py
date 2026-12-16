#!/usr/bin/env python3
"""
Threshold checker for CI/CD pipelines.
Validates performance test results against defined thresholds.
Exit code 0 = pass, non-zero = fail
"""

import json
import sys
import argparse
from typing import Dict, Any


class ThresholdChecker:
    """Check test results against performance thresholds."""
    
    def __init__(self, results: Dict[str, Any]):
        self.results = results
        self.failures = []
        
    def check_latency(self, max_p95: float = None, max_mean: float = None) -> bool:
        """Check latency thresholds."""
        load_perf = self.results.get("load_performance", {})
        latency = load_perf.get("latency_stats", {})
        
        if max_p95 is not None:
            p95 = latency.get("p95", 0)
            if p95 > max_p95:
                self.failures.append(
                    f"❌ P95 latency {p95:.2f}s exceeds threshold {max_p95:.2f}s"
                )
            else:
                print(f"✅ P95 latency {p95:.2f}s within threshold {max_p95:.2f}s")
                
        if max_mean is not None:
            mean = latency.get("mean", 0)
            if mean > max_mean:
                self.failures.append(
                    f"❌ Mean latency {mean:.2f}s exceeds threshold {max_mean:.2f}s"
                )
            else:
                print(f"✅ Mean latency {mean:.2f}s within threshold {max_mean:.2f}s")
                
        return len(self.failures) == 0
        
    def check_success_rate(self, min_rate: float = 100.0) -> bool:
        """Check minimum success rate."""
        load_perf = self.results.get("load_performance", {})
        success_rate = load_perf.get("success_rate", 0)
        
        if success_rate < min_rate:
            self.failures.append(
                f"❌ Success rate {success_rate:.1f}% below threshold {min_rate:.1f}%"
            )
        else:
            print(f"✅ Success rate {success_rate:.1f}% meets threshold {min_rate:.1f}%")
            
        return len(self.failures) == 0
        
    def check_memory_growth(self, max_growth: float = 50.0) -> bool:
        """Check memory growth threshold."""
        resource_summary = self.results.get("resource_monitoring", {})
        process_mem = resource_summary.get("process_memory", {})
        trend = process_mem.get("trend", 0)
        
        if trend > max_growth:
            self.failures.append(
                f"⚠️  Memory growth {trend:+.1f}% exceeds threshold {max_growth:.1f}%"
            )
        else:
            print(f"✅ Memory growth {trend:+.1f}% within threshold {max_growth:.1f}%")
            
        return len(self.failures) == 0
        
    def check_throughput(self, min_qps: float = None) -> bool:
        """Check minimum throughput."""
        if min_qps is None:
            return True
            
        load_perf = self.results.get("load_performance", {})
        throughput = load_perf.get("throughput", {}).get("queries_per_second", 0)
        
        if throughput < min_qps:
            self.failures.append(
                f"❌ Throughput {throughput:.2f} qps below threshold {min_qps:.2f} qps"
            )
        else:
            print(f"✅ Throughput {throughput:.2f} qps meets threshold {min_qps:.2f} qps")
            
        return len(self.failures) == 0
        
    def print_summary(self) -> bool:
        """Print summary and return overall pass/fail."""
        print("\n" + "="*60)
        if self.failures:
            print("❌ PERFORMANCE TEST FAILED")
            print("="*60)
            for failure in self.failures:
                print(failure)
            return False
        else:
            print("✅ ALL PERFORMANCE THRESHOLDS PASSED")
            print("="*60)
            return True


def main():
    parser = argparse.ArgumentParser(
        description="Check performance test results against thresholds"
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to JSON test results file"
    )
    parser.add_argument(
        "--max-latency-p95",
        type=float,
        help="Maximum allowed P95 latency in seconds"
    )
    parser.add_argument(
        "--max-latency-mean",
        type=float,
        help="Maximum allowed mean latency in seconds"
    )
    parser.add_argument(
        "--min-success-rate",
        type=float,
        default=100.0,
        help="Minimum success rate percentage (default: 100.0)"
    )
    parser.add_argument(
        "--max-memory-growth",
        type=float,
        default=50.0,
        help="Maximum memory growth percentage (default: 50.0)"
    )
    parser.add_argument(
        "--min-throughput",
        type=float,
        help="Minimum queries per second"
    )
    
    args = parser.parse_args()
    
    # Load test results
    try:
        with open(args.input, 'r') as f:
            results = json.load(f)
    except FileNotFoundError:
        print(f"❌ Test results file not found: {args.input}", file=sys.stderr)
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"❌ Invalid JSON in results file: {e}", file=sys.stderr)
        sys.exit(1)
        
    # Run checks
    checker = ThresholdChecker(results)
    
    print("Checking performance thresholds...")
    print("="*60)
    
    checker.check_latency(
        max_p95=args.max_latency_p95,
        max_mean=args.max_latency_mean
    )
    checker.check_success_rate(min_rate=args.min_success_rate)
    checker.check_memory_growth(max_growth=args.max_memory_growth)
    checker.check_throughput(min_qps=args.min_throughput)
    
    # Exit with appropriate code
    passed = checker.print_summary()
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
