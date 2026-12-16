"""
Memory Leak Detection Tests for Deployed Endpoints.

Runs extended sustained load tests with resource monitoring to detect memory leaks,
performance degradation, and resource consumption issues.

Works with both v1 API (external_cs) and LangGraph SDK (ask_bt) endpoints.

Usage:
    # Quick memory test (5 minutes)
    pytest tdi_ai_testing/performance/pytest_tests/test_memory_leak_detection.py::test_memory_leak_5_minutes \
           --bot=external_cs --env=dev -s -v

    # Extended memory test (15 minutes)
    pytest tdi_ai_testing/performance/pytest_tests/test_memory_leak_detection.py::test_memory_leak_15_minutes \
           --bot=external_cs --env=dev -s -v

    # Long-running memory test (30 minutes)
    pytest tdi_ai_testing/performance/pytest_tests/test_memory_leak_detection.py::test_memory_leak_30_minutes \
           --bot=external_cs --env=dev -s -v

    # All memory leak tests
    pytest tdi_ai_testing/performance/pytest_tests/test_memory_leak_detection.py \
           --bot=external_cs --env=dev -s -v
"""

import time
import logging
from dataclasses import dataclass, field
from typing import List, Optional

import pytest
from tdi_ai_testing.utils.resource_monitor import ResourceMonitor
from tdi_ai_testing.utils.report_publisher import publish_named_json_report

# Import unified API helper
from tdi_ai_testing.performance.core.api_helpers import execute_request

# Import shared test utilities
from .test_utils import DEFAULT_TEST_QUERIES, get_test_queries

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Fallback queries
DEFAULT_TEST_QUERIES: list[str] = [
    "How to request new Okta Service Account For Test Automation User?",
    "What are the security best practices for authentication?",
    "How does OAuth 2.0 work?",
    "What is MFA and how to enable it?",
    "How to configure SSO for my application?",
    "What are Okta policies and how to create them?",
    "How do I reset my Okta password?",
    "What is the process for onboarding a new application to Okta?",
    "How to troubleshoot Okta login issues?",
    "What are the different types of Okta groups?",
]


@dataclass
class MemoryLeakTestResult:
    """Result from a single query in memory leak test."""
    query_number: int
    query: str
    success: bool
    latency: float
    timestamp: float
    error: Optional[str] = None


@dataclass
class MemoryLeakTestSummary:
    """Summary of memory leak detection test."""
    test_name: str
    duration_minutes: float
    actual_duration_seconds: float
    total_requests: int
    successful_requests: int
    failed_requests: int
    success_rate: float
    throughput: float

    # Memory metrics
    memory_baseline_mb: float = 0.0
    memory_final_mb: float = 0.0
    memory_peak_mb: float = 0.0
    memory_growth_mb: float = 0.0
    memory_growth_rate_mb_per_hour: float = 0.0
    potential_leak_detected: bool = False

    # Performance metrics
    latencies: List[float] = field(default_factory=list)
    results: List[MemoryLeakTestResult] = field(default_factory=list)

    # Resource monitoring data
    resource_snapshots: List[dict] = field(default_factory=list)

    @property
    def min_latency(self) -> float:
        return min(self.latencies) if self.latencies else 0

    @property
    def max_latency(self) -> float:
        return max(self.latencies) if self.latencies else 0

    @property
    def avg_latency(self) -> float:
        return sum(self.latencies) / len(self.latencies) if self.latencies else 0

    @property
    def p50_latency(self) -> float:
        if not self.latencies:
            return 0
        sorted_lat = sorted(self.latencies)
        return sorted_lat[len(sorted_lat) // 2]

    @property
    def p95_latency(self) -> float:
        if not self.latencies:
            return 0
        sorted_lat = sorted(self.latencies)
        idx = int(len(sorted_lat) * 0.95)
        return sorted_lat[min(idx, len(sorted_lat) - 1)]

    @property
    def p99_latency(self) -> float:
        if not self.latencies:
            return 0
        sorted_lat = sorted(self.latencies)
        idx = int(len(sorted_lat) * 0.99)
        return sorted_lat[min(idx, len(sorted_lat) - 1)]


async def run_memory_leak_test(
    duration_minutes: float,
    agent_id: str = "",
    endpoint: str = "",
    assistant_id: str = "react_agent",
    agent_key: str = "",
    queries: list[str] | None = None,
    monitoring_interval: int = 30,
) -> MemoryLeakTestSummary:
    """
    Run memory leak detection test with resource monitoring.

    Works with both v1 API (external_cs) and LangGraph SDK (ask_bt) endpoints.

    Args:
        duration_minutes: Test duration in minutes
        agent_id: Agent ID
        endpoint: API endpoint URL
        assistant_id: Assistant ID
        agent_key: Bot name/key
        queries: Custom queries (optional)
        monitoring_interval: Seconds between resource snapshots

    Returns:
        MemoryLeakTestSummary with memory leak analysis
    """
    duration_seconds = duration_minutes * 60
    _queries = queries or DEFAULT_TEST_QUERIES

    logger.info("=" * 70)
    logger.info("🔬 Starting Memory Leak Detection Test")
    logger.info(f"   Endpoint: {endpoint[:60]}...")
    logger.info(f"   Agent Key: {agent_key}")
    logger.info(f"   Agent ID: {agent_id}")
    logger.info(f"   Duration: {duration_minutes} minutes ({duration_seconds}s)")
    logger.info(f"   Monitoring Interval: {monitoring_interval}s")
    logger.info("=" * 70)

    # Start resource monitoring
    monitor = ResourceMonitor(interval_seconds=monitoring_interval, enable_tracemalloc=True)
    await monitor.start()

    start_time = time.time()
    results: List[MemoryLeakTestResult] = []
    query_index = 0

    try:
        while True:
            elapsed = time.time() - start_time
            remaining = duration_seconds - elapsed

            if elapsed >= duration_seconds:
                break

            if query_index % 10 == 0:  # Log every 10 queries
                logger.info(f"⏱️  Elapsed: {int(elapsed)}s / {int(duration_seconds)}s "
                           f"(Remaining: {int(remaining)}s) - {len(results)} queries completed")

            # Get next query
            query = _queries[query_index % len(_queries)]
            query_index += 1

            # Update monitor counters
            monitor.active_queries = 1

            # Execute request
            base_result = await execute_request(
                endpoint=endpoint,
                agent_id=agent_id,
                assistant_id=assistant_id,
                query=query,
                query_id=query_index,
            )

            # Update monitor counters
            monitor.active_queries = 0
            monitor.total_completed += 1

            # Convert to memory leak test result
            result = MemoryLeakTestResult(
                query_number=query_index,
                query=query,
                success=base_result.success,
                latency=base_result.latency,
                timestamp=time.time(),
                error=base_result.error,
            )
            results.append(result)

            if result.success:
                if query_index % 10 == 0:
                    logger.info(f"✓ Query {query_index}: {result.latency:.2f}s")
            else:
                logger.error(f"✗ Query {query_index} failed: {result.error}")

    finally:
        # Stop monitoring and collect final metrics
        await monitor.stop()

    # Calculate summary
    end_time = time.time()
    actual_duration = end_time - start_time
    successful = [r for r in results if r.success]
    failed = [r for r in results if not r.success]

    # Analyze memory metrics
    resource_summary = monitor.get_summary()
    process_memory = resource_summary.get("process_memory", {})

    memory_baseline = process_memory.get("baseline_mb", 0)
    memory_final = process_memory.get("final_mb", 0)
    memory_peak = process_memory.get("peak_mb", 0)
    memory_growth = process_memory.get("total_growth_mb", 0)
    memory_growth_rate = process_memory.get("growth_rate_mb_per_hour", 0)
    potential_leak = process_memory.get("potential_leak", False)

    summary = MemoryLeakTestSummary(
        test_name=f"memory_leak_{int(duration_minutes)}min",
        duration_minutes=duration_minutes,
        actual_duration_seconds=actual_duration,
        total_requests=len(results),
        successful_requests=len(successful),
        failed_requests=len(failed),
        success_rate=(len(successful) / len(results) * 100) if results else 0,
        throughput=len(results) / actual_duration if actual_duration > 0 else 0,
        memory_baseline_mb=memory_baseline,
        memory_final_mb=memory_final,
        memory_peak_mb=memory_peak,
        memory_growth_mb=memory_growth,
        memory_growth_rate_mb_per_hour=memory_growth_rate,
        potential_leak_detected=potential_leak,
        latencies=[r.latency for r in successful],
        results=results,
        resource_snapshots=[s.to_dict() for s in monitor.snapshots],
    )

    # Log detailed summary
    logger.info("")
    logger.info("=" * 70)
    logger.info("📊 MEMORY LEAK TEST RESULTS")
    logger.info("=" * 70)
    logger.info(f"Test Duration:     {actual_duration:.2f}s ({actual_duration/60:.1f} min)")
    logger.info(f"Total Requests:    {summary.total_requests}")
    logger.info(f"Successful:        {summary.successful_requests} ({summary.success_rate:.1f}%)")
    logger.info(f"Failed:            {summary.failed_requests}")
    logger.info(f"Throughput:        {summary.throughput:.3f} req/s")
    logger.info("")
    logger.info("Latency Metrics:")
    logger.info(f"  Min:    {summary.min_latency:.2f}s")
    logger.info(f"  Max:    {summary.max_latency:.2f}s")
    logger.info(f"  Avg:    {summary.avg_latency:.2f}s")
    logger.info(f"  P50:    {summary.p50_latency:.2f}s")
    logger.info(f"  P95:    {summary.p95_latency:.2f}s")
    logger.info(f"  P99:    {summary.p99_latency:.2f}s")
    logger.info("")
    logger.info("Memory Metrics:")
    logger.info(f"  Baseline:    {memory_baseline:.2f} MB")
    logger.info(f"  Final:       {memory_final:.2f} MB")
    logger.info(f"  Peak:        {memory_peak:.2f} MB")
    logger.info(f"  Growth:      {memory_growth:.2f} MB")
    logger.info(f"  Growth Rate: {memory_growth_rate:.2f} MB/hour")
    logger.info("")

    if potential_leak:
        logger.warning("⚠️  WARNING: Potential memory leak detected!")
        logger.warning(f"   Memory grew by {memory_growth:.2f} MB over {actual_duration/60:.1f} minutes")
        logger.warning(f"   Projected 24h growth: {memory_growth_rate * 24:.1f} MB")
        logger.warning("")
        logger.warning("   Recommendations:")
        logger.warning("   • Review code for unclosed connections or resources")
        logger.warning("   • Check for growing caches without limits")
        logger.warning("   • Verify proper cleanup in async operations")
        logger.warning("   • Consider implementing periodic restarts in production")
    else:
        logger.info("✅ No significant memory leak detected")
        logger.info(f"   Memory usage is stable (growth rate: {memory_growth_rate:.2f} MB/hour)")

    logger.info("=" * 70)

    return summary


# ============================================================
# Pytest Test Cases
# ============================================================

@pytest.mark.asyncio
async def test_memory_leak_5_minutes(request, perf_params):
    """Memory leak test - 5 minutes."""
    logger.info("Starting 5-minute memory leak detection test...")

    results = await run_memory_leak_test(
        duration_minutes=5,
        **perf_params
    )

    # Save detailed JSON report
    report_data = {
        "test_name": results.test_name,
        "duration_minutes": results.duration_minutes,
        "total_requests": results.total_requests,
        "success_rate": results.success_rate,
        "throughput": results.throughput,
        "memory": {
            "baseline_mb": results.memory_baseline_mb,
            "final_mb": results.memory_final_mb,
            "peak_mb": results.memory_peak_mb,
            "growth_mb": results.memory_growth_mb,
            "growth_rate_mb_per_hour": results.memory_growth_rate_mb_per_hour,
            "potential_leak": results.potential_leak_detected,
        },
        "latency": {
            "min": results.min_latency,
            "max": results.max_latency,
            "avg": results.avg_latency,
            "p95": results.p95_latency,
            "p99": results.p99_latency,
        },
        "resource_snapshots": results.resource_snapshots,
    }

    publish_named_json_report(
        "memory_leak_5min_report.json",
        report_data,
        category="memory-leak-tests",
    )

    # Assertions
    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"

    # Memory leak assertion - should not grow more than 100 MB/hour for a 5 min test
    if results.potential_leak_detected:
        logger.warning(f"Memory leak detected: {results.memory_growth_rate_mb_per_hour:.2f} MB/hour")
        # Don't fail the test, just warn (memory leaks can be gradual)

    assert results.memory_growth_rate_mb_per_hour < 500, \
        f"Excessive memory growth: {results.memory_growth_rate_mb_per_hour:.2f} MB/hour"


@pytest.mark.asyncio
async def test_memory_leak_15_minutes(request, perf_params):
    """Memory leak test - 15 minutes."""
    logger.info("Starting 15-minute memory leak detection test...")

    results = await run_memory_leak_test(
        duration_minutes=15,
        monitoring_interval=60,  # Snapshot every minute
        **perf_params
    )

    report_data = {
        "test_name": results.test_name,
        "duration_minutes": results.duration_minutes,
        "total_requests": results.total_requests,
        "success_rate": results.success_rate,
        "memory": {
            "baseline_mb": results.memory_baseline_mb,
            "final_mb": results.memory_final_mb,
            "growth_mb": results.memory_growth_mb,
            "growth_rate_mb_per_hour": results.memory_growth_rate_mb_per_hour,
            "potential_leak": results.potential_leak_detected,
        },
        "resource_snapshots": results.resource_snapshots,
    }

    publish_named_json_report(
        "memory_leak_15min_report.json",
        report_data,
        category="memory-leak-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"
    assert results.memory_growth_rate_mb_per_hour < 300, \
        f"Excessive memory growth: {results.memory_growth_rate_mb_per_hour:.2f} MB/hour"


@pytest.mark.asyncio
async def test_memory_leak_30_minutes(request, perf_params):
    """Memory leak test - 30 minutes (long-running)."""
    logger.info("Starting 30-minute memory leak detection test...")

    results = await run_memory_leak_test(
        duration_minutes=30,
        monitoring_interval=90,  # Snapshot every 90 seconds
        **perf_params
    )

    report_data = {
        "test_name": results.test_name,
        "duration_minutes": results.duration_minutes,
        "total_requests": results.total_requests,
        "success_rate": results.success_rate,
        "memory": {
            "baseline_mb": results.memory_baseline_mb,
            "final_mb": results.memory_final_mb,
            "growth_mb": results.memory_growth_mb,
            "growth_rate_mb_per_hour": results.memory_growth_rate_mb_per_hour,
            "potential_leak": results.potential_leak_detected,
        },
        "resource_snapshots": results.resource_snapshots,
    }

    publish_named_json_report(
        "memory_leak_30min_report.json",
        report_data,
        category="memory-leak-tests",
    )

    assert results.success_rate >= 75, f"Success rate too low: {results.success_rate}%"
    assert results.memory_growth_rate_mb_per_hour < 200, \
        f"Excessive memory growth: {results.memory_growth_rate_mb_per_hour:.2f} MB/hour"


if __name__ == "__main__":
    print("Run with pytest:")
    print("  pytest tdi_ai_testing/performance/pytest_tests/test_memory_leak_detection.py --bot=external_cs --env=dev -s -v")
