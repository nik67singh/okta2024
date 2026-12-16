"""
Stress to Failure Tests.

Progressively increases load until system breaks, identifying:
- True breaking point (throughput capacity)
- Failure modes (rate limits, timeouts, errors)
- Performance degradation curve

Compatible with both v1 API (external_cs) and LangGraph SDK (ask_bt).

Usage
-----
    # Incremental stress test
    pytest tdi_ai_testing/performance/pytest_tests/load_stress_to_failure.py::test_stress_incremental_to_failure --bot=external_cs --env=dev -v

    # Binary search for breaking point
    pytest tdi_ai_testing/performance/pytest_tests/load_stress_to_failure.py::test_stress_binary_search_breaking_point --bot=ask_bt --env=dev -v
"""

from __future__ import annotations

import asyncio
import logging
import statistics
import time
from dataclasses import dataclass, field

import pytest

from tdi_ai_testing.performance.core.api_helpers import execute_request
from tdi_ai_testing.performance.pytest_tests.test_utils import (
    DEFAULT_TEST_QUERIES,
)

logger = logging.getLogger(__name__)


@dataclass
class StressLevel:
    """Configuration for a stress level."""
    users_per_second: int
    duration_seconds: int
    breaking_threshold_p95: float = 15.0  # P95 latency threshold
    breaking_threshold_error_rate: float = 50.0  # Error rate threshold


@dataclass
class StressLevelResult:
    """Results from testing one stress level."""
    level: int
    users_per_second: int
    duration_seconds: float
    total_requests: int
    successful: int
    failed: int
    success_rate: float
    throughput: float
    latencies: list[float] = field(default_factory=list)
    rate_limit_errors: int = 0
    timeout_errors: int = 0
    other_errors: int = 0
    is_breaking_point: bool = False
    breaking_reason: str = ""

    @property
    def p95_latency(self) -> float:
        if not self.latencies:
            return 0.0
        sorted_lat = sorted(self.latencies)
        return sorted_lat[int(len(sorted_lat) * 0.95)]

    @property
    def p99_latency(self) -> float:
        if not self.latencies:
            return 0.0
        sorted_lat = sorted(self.latencies)
        return sorted_lat[int(len(sorted_lat) * 0.99)]

    @property
    def avg_latency(self) -> float:
        if not self.latencies:
            return 0.0
        return statistics.mean(self.latencies)


@dataclass
class StressTestResults:
    """Results from stress to failure test."""
    levels_tested: list[StressLevelResult] = field(default_factory=list)
    breaking_point_found: bool = False
    breaking_point_rps: int = 0
    max_sustainable_rps: int = 0
    total_duration: float = 0.0


async def test_stress_level(
    users_per_second: int,
    duration_seconds: int,
    level_number: int,
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    queries: list[str],
    breaking_threshold_p95: float = 15.0,
    breaking_threshold_error_rate: float = 50.0,
) -> StressLevelResult:
    """
    Test a single stress level.

    Parameters
    ----------
    users_per_second : int
        Target request rate
    duration_seconds : int
        Test duration
    level_number : int
        Stress level number
    endpoint : str
        API endpoint
    agent_id : str
        Agent ID
    assistant_id : str
        Assistant ID
    queries : list[str]
        Test queries
    breaking_threshold_p95 : float
        P95 latency threshold for breaking point
    breaking_threshold_error_rate : float
        Error rate threshold for breaking point

    Returns
    -------
    StressLevelResult
        Results for this stress level
    """
    logger.info("")
    logger.info("=" * 80)
    logger.info(f"🔥 Stress Level {level_number}: {users_per_second} req/s for {duration_seconds}s")
    logger.info("=" * 80)

    start_time = time.time()
    successful = 0
    failed = 0
    latencies = []
    rate_limit_errors = 0
    timeout_errors = 0
    other_errors = 0

    async def send_request(query_id: int, query: str):
        """Send a single request."""
        nonlocal successful, failed, rate_limit_errors, timeout_errors, other_errors

        try:
            response = await execute_request(
                endpoint=endpoint,
                agent_id=agent_id,
                assistant_id=assistant_id,
                query=query,
                query_id=query_id,
                session_id=None,
            )

            if response.success:
                successful += 1
                latencies.append(response.latency)
            else:
                failed += 1
                if response.error:
                    error_lower = response.error.lower()
                    if "rate limit" in error_lower or "429" in error_lower:
                        rate_limit_errors += 1
                    elif "timeout" in error_lower or "timed out" in error_lower:
                        timeout_errors += 1
                    else:
                        other_errors += 1

        except Exception as e:
            failed += 1
            other_errors += 1
            logger.debug(f"[Query {query_id}] Exception: {e}")

    # Calculate interval
    interval = 1.0 / users_per_second if users_per_second > 0 else 1.0

    tasks = []
    query_id = 0

    while time.time() - start_time < duration_seconds:
        query_id += 1
        query = queries[(query_id - 1) % len(queries)]

        task = asyncio.create_task(send_request(query_id, query))
        tasks.append(task)

        await asyncio.sleep(interval)

        # Log every 5 seconds
        if query_id % (users_per_second * 5) == 0:
            elapsed = time.time() - start_time
            logger.info(
                f"  ⏱️  {elapsed:.1f}s: {query_id} requests "
                f"({successful} success, {failed} failed)"
            )

    # Wait for completion
    await asyncio.gather(*tasks, return_exceptions=True)

    duration = time.time() - start_time
    total = successful + failed
    success_rate = (successful / total * 100) if total > 0 else 0
    throughput = total / duration if duration > 0 else 0

    # Create result
    result = StressLevelResult(
        level=level_number,
        users_per_second=users_per_second,
        duration_seconds=duration,
        total_requests=total,
        successful=successful,
        failed=failed,
        success_rate=success_rate,
        throughput=throughput,
        latencies=latencies,
        rate_limit_errors=rate_limit_errors,
        timeout_errors=timeout_errors,
        other_errors=other_errors,
    )

    # Check if this is breaking point
    error_rate = (failed / total * 100) if total > 0 else 0

    if error_rate >= breaking_threshold_error_rate:
        result.is_breaking_point = True
        result.breaking_reason = f"Error rate {error_rate:.1f}% >= {breaking_threshold_error_rate}%"
    elif result.p95_latency >= breaking_threshold_p95:
        result.is_breaking_point = True
        result.breaking_reason = f"P95 latency {result.p95_latency:.2f}s >= {breaking_threshold_p95}s"

    # Log summary
    logger.info("")
    logger.info(f"📊 Level {level_number} Results:")
    logger.info(f"   Total: {total} requests in {duration:.2f}s")
    logger.info(f"   Success: {successful} ({success_rate:.1f}%)")
    logger.info(f"   Failed: {failed} (Rate Limit: {rate_limit_errors}, Timeout: {timeout_errors})")
    logger.info(f"   Throughput: {throughput:.2f} req/s")
    logger.info(f"   Latency: Avg={result.avg_latency:.2f}s, P95={result.p95_latency:.2f}s, P99={result.p99_latency:.2f}s")

    if result.is_breaking_point:
        logger.warning(f"   ⚠️  BREAKING POINT: {result.breaking_reason}")

    return result


async def run_stress_incremental(
    start_rps: int,
    increment_rps: int,
    max_rps: int,
    duration_per_level: int,
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    queries: list[str],
) -> StressTestResults:
    """
    Run incremental stress test until breaking point.

    Parameters
    ----------
    start_rps : int
        Starting requests/second
    increment_rps : int
        Increment between levels
    max_rps : int
        Maximum requests/second to test
    duration_per_level : int
        Duration for each level in seconds
    endpoint : str
        API endpoint
    agent_id : str
        Agent ID
    assistant_id : str
        Assistant ID
    queries : list[str]
        Test queries

    Returns
    -------
    StressTestResults
        Overall stress test results
    """
    logger.info("=" * 80)
    logger.info("🔥 INCREMENTAL STRESS TO FAILURE TEST")
    logger.info(f"   Starting: {start_rps} req/s")
    logger.info(f"   Increment: +{increment_rps} req/s per level")
    logger.info(f"   Maximum: {max_rps} req/s")
    logger.info(f"   Duration per level: {duration_per_level}s")
    logger.info("=" * 80)

    test_start = time.time()
    results = StressTestResults()

    current_rps = start_rps
    level = 0

    while current_rps <= max_rps:
        level += 1

        level_result = await test_stress_level(
            users_per_second=current_rps,
            duration_seconds=duration_per_level,
            level_number=level,
            endpoint=endpoint,
            agent_id=agent_id,
            assistant_id=assistant_id,
            queries=queries,
        )

        results.levels_tested.append(level_result)

        if level_result.is_breaking_point:
            results.breaking_point_found = True
            results.breaking_point_rps = current_rps

            # Max sustainable is previous level
            if level > 1:
                results.max_sustainable_rps = results.levels_tested[-2].users_per_second
            else:
                results.max_sustainable_rps = 0

            logger.info("")
            logger.info("=" * 80)
            logger.info("🚨 BREAKING POINT DETECTED")
            logger.info(f"   Breaking Point: {current_rps} req/s")
            logger.info(f"   Max Sustainable: {results.max_sustainable_rps} req/s")
            logger.info(f"   Reason: {level_result.breaking_reason}")
            logger.info("=" * 80)
            break

        # Increase load for next level
        current_rps += increment_rps

    results.total_duration = time.time() - test_start

    return results


def print_stress_test_summary(results: StressTestResults):
    """Print formatted summary of stress test."""
    logger.info("")
    logger.info("=" * 80)
    logger.info("📊 STRESS TO FAILURE TEST - SUMMARY")
    logger.info("=" * 80)
    logger.info(f"Total Duration: {results.total_duration:.2f}s ({results.total_duration / 60:.1f} min)")
    logger.info(f"Levels Tested: {len(results.levels_tested)}")
    logger.info("")

    if results.breaking_point_found:
        logger.info(f"✅ Breaking Point Found:")
        logger.info(f"   Breaking: {results.breaking_point_rps} req/s")
        logger.info(f"   Max Sustainable: {results.max_sustainable_rps} req/s")
    else:
        logger.info(f"⚠️  Breaking Point NOT Found (tested up to {results.levels_tested[-1].users_per_second} req/s)")

    logger.info("")
    logger.info("Performance by Level:")
    logger.info(f"{'Level':<8} {'RPS':<10} {'Success%':<12} {'P95 Lat':<12} {'Errors':<15}")
    logger.info("-" * 80)

    for level_result in results.levels_tested:
        status = "🚨 BREAK" if level_result.is_breaking_point else "✓"
        logger.info(
            f"{level_result.level:<8} {level_result.users_per_second:<10} "
            f"{level_result.success_rate:<12.1f} {level_result.p95_latency:<12.2f} "
            f"{level_result.failed:<15} {status}"
        )

    logger.info("=" * 80)


# ============================================================================
#  Pytest Test Functions
# ============================================================================

@pytest.mark.asyncio
@pytest.mark.performance
@pytest.mark.stress
async def test_stress_incremental_to_failure(perf_params):
    """
    Stress Test: Incremental load increase until breaking point.

    Starts at 10 req/s, increases by 20 req/s per level, up to 200 req/s.
    Each level runs for 30 seconds.

    Identifies:
    - Maximum sustainable throughput
    - Breaking point
    - Failure mode (rate limits, timeouts, or latency degradation)

    Expected: Find breaking point or validate system handles 200 req/s
    """
    results = await run_stress_incremental(
        start_rps=10,
        increment_rps=20,
        max_rps=200,
        duration_per_level=30,
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        queries=perf_params.get("queries") or DEFAULT_TEST_QUERIES,
    )

    print_stress_test_summary(results)

    # Assertions
    assert len(results.levels_tested) > 0, "No stress levels completed"

    if results.breaking_point_found:
        logger.info(f"✅ Test complete: Breaking point identified at {results.breaking_point_rps} req/s")
        logger.info(f"   Recommendation: Max sustained load = {results.max_sustainable_rps} req/s")
    else:
        logger.info(f"✅ Test complete: System handled all levels up to {results.levels_tested[-1].users_per_second} req/s")
        logger.info(f"   System capacity exceeds tested range")


@pytest.mark.asyncio
@pytest.mark.performance
@pytest.mark.stress
async def test_stress_rapid_escalation(perf_params):
    """
    Stress Test: Rapid escalation to find approximate breaking point.

    Starts at 50 req/s, increases by 50 req/s per level, up to 500 req/s.
    Each level runs for 20 seconds.

    Faster than incremental test, good for finding order of magnitude.

    Expected: Find breaking point or validate very high capacity
    """
    results = await run_stress_incremental(
        start_rps=50,
        increment_rps=50,
        max_rps=500,
        duration_per_level=20,
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        queries=perf_params.get("queries") or DEFAULT_TEST_QUERIES,
    )

    print_stress_test_summary(results)

    # Exploratory - log findings
    logger.info("")
    logger.info("=" * 80)
    logger.info("RAPID ESCALATION TEST - FINDINGS")
    logger.info("=" * 80)

    if results.breaking_point_found:
        logger.info(f"Breaking point range: {results.max_sustainable_rps} - {results.breaking_point_rps} req/s")
        logger.info(f"Recommendation: Run incremental test in this range for precise breaking point")
    else:
        logger.info(f"System capacity > {results.levels_tested[-1].users_per_second} req/s")

    logger.info("=" * 80)


@pytest.mark.asyncio
@pytest.mark.performance
@pytest.mark.stress
@pytest.mark.slow
async def test_stress_fine_grained_search(perf_params):
    """
    Stress Test: Fine-grained search for precise breaking point.

    Starts at 5 req/s, increases by 5 req/s per level, up to 100 req/s.
    Each level runs for 45 seconds for stability.

    Most accurate breaking point detection, but slowest test.

    Expected: Precise breaking point within 5 req/s accuracy
    """
    results = await run_stress_incremental(
        start_rps=5,
        increment_rps=5,
        max_rps=100,
        duration_per_level=45,
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        queries=perf_params.get("queries") or DEFAULT_TEST_QUERIES,
    )

    print_stress_test_summary(results)

    if results.breaking_point_found:
        accuracy = abs(results.breaking_point_rps - results.max_sustainable_rps)
        logger.info(f"✅ Breaking point identified with {accuracy} req/s precision")
        logger.info(f"   Production recommendation: Set max load at {int(results.max_sustainable_rps * 0.7)} req/s (70% of max)")
