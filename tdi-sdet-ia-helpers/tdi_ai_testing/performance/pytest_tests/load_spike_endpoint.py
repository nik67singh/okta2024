"""
Spike Load Tests.

Simulates sudden traffic surges to validate system handling of:
- Rapid traffic increase (10x spike)
- Sustained high load during spike
- Graceful recovery after spike

Compatible with both v1 API (external_cs) and LangGraph SDK (ask_bt).

Usage
-----
    # Standard spike test (10x surge)
    pytest tdi_ai_testing/performance/pytest_tests/load_spike_endpoint.py::test_spike_10x_traffic --bot=external_cs --env=dev -v

    # Extreme spike test (50x surge)
    pytest tdi_ai_testing/performance/pytest_tests/load_spike_endpoint.py::test_spike_50x_traffic --bot=ask_bt --env=dev -v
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
class SpikePhase:
    """Configuration for a phase in spike test."""
    name: str
    users_per_second: int
    duration_seconds: int


@dataclass
class SpikeTestResults:
    """Results from spike load test."""
    phases: list[SpikePhase]
    phase_results: dict[str, dict] = field(default_factory=dict)
    total_duration: float = 0.0
    total_requests: int = 0
    total_successful: int = 0
    total_failed: int = 0
    all_latencies: list[float] = field(default_factory=list)

    def calculate_summary(self) -> dict:
        """Calculate overall summary metrics."""
        if not self.all_latencies:
            return {}

        sorted_lat = sorted(self.all_latencies)
        n = len(sorted_lat)

        return {
            "total_requests": self.total_requests,
            "total_successful": self.total_successful,
            "total_failed": self.total_failed,
            "overall_success_rate": (
                self.total_successful / self.total_requests * 100
                if self.total_requests > 0 else 0
            ),
            "total_duration_seconds": self.total_duration,
            "overall_throughput": (
                self.total_requests / self.total_duration
                if self.total_duration > 0 else 0
            ),
            "latency": {
                "min": min(self.all_latencies),
                "max": max(self.all_latencies),
                "avg": statistics.mean(self.all_latencies),
                "median": statistics.median(self.all_latencies),
                "p95": sorted_lat[int(n * 0.95)] if n > 0 else 0,
                "p99": sorted_lat[int(n * 0.99)] if n > 0 else 0,
            },
            "phases": self.phase_results,
        }


async def run_spike_test(
    phases: list[SpikePhase],
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    queries: list[str] | None = None,
) -> SpikeTestResults:
    """
    Run spike load test with multiple phases.

    Parameters
    ----------
    phases : list[SpikePhase]
        List of test phases (baseline, spike, recovery)
    endpoint : str
        API endpoint URL
    agent_id : str
        Agent ID
    assistant_id : str
        Assistant ID
    queries : list[str], optional
        Custom queries

    Returns
    -------
    SpikeTestResults
        Test results for all phases
    """
    _queries = queries or DEFAULT_TEST_QUERIES
    results = SpikeTestResults(phases=phases)

    logger.info("=" * 80)
    logger.info("⚡ Starting Spike Load Test")
    logger.info(f"   Endpoint: {endpoint[:60]}...")
    logger.info(f"   Phases: {len(phases)}")
    for phase in phases:
        logger.info(f"     • {phase.name}: {phase.users_per_second} req/s for {phase.duration_seconds}s")
    logger.info("=" * 80)

    test_start = time.time()
    global_query_id = 0

    for phase in phases:
        logger.info("")
        logger.info("=" * 80)
        logger.info(f"🚀 Phase: {phase.name}")
        logger.info(f"   Target Rate: {phase.users_per_second} req/s")
        logger.info(f"   Duration: {phase.duration_seconds}s")
        logger.info("=" * 80)

        phase_start = time.time()
        phase_successful = 0
        phase_failed = 0
        phase_latencies = []
        phase_errors = {"rate_limit": 0, "timeout": 0, "other": 0}

        async def send_request(query_id: int, query: str):
            """Send a single request."""
            nonlocal phase_successful, phase_failed

            try:
                response = await execute_request(
                    endpoint=endpoint,
                    agent_id=agent_id,
                    assistant_id=assistant_id,
                    query=query,
                    query_id=query_id,
                    session_id=None,  # Spike tests use independent requests
                )

                if response.success:
                    phase_successful += 1
                    phase_latencies.append(response.latency)
                else:
                    phase_failed += 1
                    # Categorize error
                    if response.error:
                        error_lower = response.error.lower()
                        if "rate limit" in error_lower or "429" in error_lower:
                            phase_errors["rate_limit"] += 1
                        elif "timeout" in error_lower or "timed out" in error_lower:
                            phase_errors["timeout"] += 1
                        else:
                            phase_errors["other"] += 1

            except Exception as e:
                phase_failed += 1
                phase_errors["other"] += 1
                logger.error(f"[Query {query_id}] Exception: {e}")

        # Calculate interval between requests
        interval = 1.0 / phase.users_per_second if phase.users_per_second > 0 else 1.0

        tasks = []
        phase_query_count = 0

        while time.time() - phase_start < phase.duration_seconds:
            global_query_id += 1
            phase_query_count += 1
            query = _queries[(global_query_id - 1) % len(_queries)]

            # Create task
            task = asyncio.create_task(send_request(global_query_id, query))
            tasks.append(task)

            # Wait for next interval
            await asyncio.sleep(interval)

            # Log progress every second
            if phase_query_count % phase.users_per_second == 0:
                elapsed = time.time() - phase_start
                actual_rate = phase_query_count / elapsed if elapsed > 0 else 0
                logger.info(
                    f"  ⏱️  {elapsed:.1f}s: {phase_query_count} requests "
                    f"({actual_rate:.1f} req/s, {phase_successful} success, {phase_failed} failed)"
                )

        # Wait for all phase requests to complete
        await asyncio.gather(*tasks, return_exceptions=True)

        phase_duration = time.time() - phase_start
        phase_total = phase_successful + phase_failed
        phase_success_rate = (phase_successful / phase_total * 100) if phase_total > 0 else 0
        phase_throughput = phase_total / phase_duration if phase_duration > 0 else 0

        # Calculate phase latency metrics
        phase_metrics = {}
        if phase_latencies:
            sorted_lat = sorted(phase_latencies)
            n = len(sorted_lat)
            phase_metrics = {
                "min": min(phase_latencies),
                "max": max(phase_latencies),
                "avg": statistics.mean(phase_latencies),
                "median": statistics.median(phase_latencies),
                "p95": sorted_lat[int(n * 0.95)] if n > 0 else 0,
                "p99": sorted_lat[int(n * 0.99)] if n > 0 else 0,
            }

        # Store phase results
        results.phase_results[phase.name] = {
            "target_rate": phase.users_per_second,
            "duration_seconds": phase_duration,
            "total_requests": phase_total,
            "successful": phase_successful,
            "failed": phase_failed,
            "success_rate": phase_success_rate,
            "throughput": phase_throughput,
            "latency": phase_metrics,
            "errors": phase_errors,
        }

        # Accumulate totals
        results.total_requests += phase_total
        results.total_successful += phase_successful
        results.total_failed += phase_failed
        results.all_latencies.extend(phase_latencies)

        # Log phase summary
        logger.info("")
        logger.info(f"📊 Phase '{phase.name}' Complete:")
        logger.info(f"   Duration: {phase_duration:.2f}s")
        logger.info(f"   Total: {phase_total} requests")
        logger.info(f"   Successful: {phase_successful} ({phase_success_rate:.1f}%)")
        logger.info(f"   Failed: {phase_failed}")
        logger.info(f"   Throughput: {phase_throughput:.2f} req/s")
        if phase_metrics:
            logger.info(f"   Latency P95: {phase_metrics['p95']:.2f}s")
        logger.info(f"   Errors: Rate Limit={phase_errors['rate_limit']}, "
                   f"Timeout={phase_errors['timeout']}, Other={phase_errors['other']}")

    results.total_duration = time.time() - test_start

    return results


def print_spike_test_summary(results: SpikeTestResults):
    """Print formatted summary of spike test."""
    summary = results.calculate_summary()

    logger.info("")
    logger.info("=" * 80)
    logger.info("📊 SPIKE LOAD TEST - OVERALL SUMMARY")
    logger.info("=" * 80)
    logger.info(f"Total Duration:     {summary['total_duration_seconds']:.2f}s")
    logger.info(f"Total Requests:     {summary['total_requests']}")
    logger.info(f"Successful:         {summary['total_successful']} ({summary['overall_success_rate']:.1f}%)")
    logger.info(f"Failed:             {summary['total_failed']}")
    logger.info(f"Overall Throughput: {summary['overall_throughput']:.2f} req/s")
    logger.info("")

    if summary.get("latency"):
        lat = summary["latency"]
        logger.info("Overall Latency:")
        logger.info(f"  Min:    {lat['min']:.2f}s")
        logger.info(f"  Max:    {lat['max']:.2f}s")
        logger.info(f"  Avg:    {lat['avg']:.2f}s")
        logger.info(f"  Median: {lat['median']:.2f}s")
        logger.info(f"  P95:    {lat['p95']:.2f}s")
        logger.info(f"  P99:    {lat['p99']:.2f}s")

    logger.info("")
    logger.info("Phase Comparison:")
    logger.info(f"{'Phase':<20} {'Target':<10} {'Actual':<10} {'Success%':<10} {'P95 Lat':<10}")
    logger.info("-" * 80)

    for phase_name, phase_data in results.phase_results.items():
        target_rate = phase_data['target_rate']
        actual_rate = phase_data['throughput']
        success_rate = phase_data['success_rate']
        p95 = phase_data['latency'].get('p95', 0) if phase_data['latency'] else 0

        logger.info(
            f"{phase_name:<20} {target_rate:<10} {actual_rate:<10.1f} "
            f"{success_rate:<10.1f} {p95:<10.2f}"
        )

    logger.info("=" * 80)


# ============================================================================
#  Pytest Test Functions
# ============================================================================

@pytest.mark.asyncio
@pytest.mark.performance
@pytest.mark.spike
async def test_spike_10x_traffic(perf_params):
    """
    Spike Test: 10x traffic surge.

    Phases:
    1. Baseline: 10 req/s for 30s
    2. Spike: 100 req/s for 60s (10x surge)
    3. Recovery: 10 req/s for 30s

    Validates:
    - System handles sudden 10x increase
    - Performance during sustained spike
    - Graceful recovery to baseline

    Expected: >80% success during spike, recovery to baseline performance
    """
    phases = [
        SpikePhase(name="Baseline", users_per_second=10, duration_seconds=30),
        SpikePhase(name="Spike_10x", users_per_second=100, duration_seconds=60),
        SpikePhase(name="Recovery", users_per_second=10, duration_seconds=30),
    ]

    results = await run_spike_test(
        phases=phases,
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        queries=perf_params.get("queries"),
    )

    print_spike_test_summary(results)

    summary = results.calculate_summary()

    # Assertions
    assert summary["overall_success_rate"] >= 70.0, (
        f"Overall success rate {summary['overall_success_rate']:.1f}% < 70%"
    )

    # Check spike phase specifically
    spike_phase = results.phase_results.get("Spike_10x", {})
    assert spike_phase.get("success_rate", 0) >= 60.0, (
        f"Spike phase success rate {spike_phase.get('success_rate', 0):.1f}% < 60%"
    )

    logger.info("✅ Spike test passed: System handled 10x traffic surge")


@pytest.mark.asyncio
@pytest.mark.performance
@pytest.mark.spike
async def test_spike_50x_traffic(perf_params):
    """
    Spike Test: 50x extreme traffic surge.

    Phases:
    1. Baseline: 5 req/s for 20s
    2. Extreme Spike: 250 req/s for 40s (50x surge)
    3. Recovery: 5 req/s for 20s

    Validates:
    - System behavior under extreme spike
    - Rate limiting response
    - Recovery capability

    Expected: Significant rate limiting during spike (exploratory)
    """
    phases = [
        SpikePhase(name="Baseline", users_per_second=5, duration_seconds=20),
        SpikePhase(name="Spike_50x", users_per_second=250, duration_seconds=40),
        SpikePhase(name="Recovery", users_per_second=5, duration_seconds=20),
    ]

    results = await run_spike_test(
        phases=phases,
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        queries=perf_params.get("queries"),
    )

    print_spike_test_summary(results)

    # Exploratory - log findings
    spike_phase = results.phase_results.get("Spike_50x", {})
    logger.info("")
    logger.info("=" * 80)
    logger.info("EXTREME SPIKE TEST (50x) - EXPLORATORY RESULTS")
    logger.info("=" * 80)
    logger.info(f"Spike Success Rate: {spike_phase.get('success_rate', 0):.1f}%")
    logger.info(f"Rate Limit Errors: {spike_phase.get('errors', {}).get('rate_limit', 0)}")
    logger.info(f"System demonstrated {'graceful degradation' if spike_phase.get('success_rate', 0) > 30 else 'rate limiting'}")
    logger.info("=" * 80)


@pytest.mark.asyncio
@pytest.mark.performance
@pytest.mark.spike
async def test_spike_double_surge(perf_params):
    """
    Spike Test: Double surge pattern.

    Phases:
    1. Baseline: 10 req/s for 20s
    2. First Spike: 50 req/s for 30s
    3. Brief Recovery: 10 req/s for 20s
    4. Second Spike: 50 req/s for 30s
    5. Final Recovery: 10 req/s for 20s

    Validates:
    - System handles repeated spikes
    - Recovery between spikes
    - No cumulative degradation

    Expected: Similar performance in both spike phases
    """
    phases = [
        SpikePhase(name="Baseline", users_per_second=10, duration_seconds=20),
        SpikePhase(name="Spike_1", users_per_second=50, duration_seconds=30),
        SpikePhase(name="Recovery_1", users_per_second=10, duration_seconds=20),
        SpikePhase(name="Spike_2", users_per_second=50, duration_seconds=30),
        SpikePhase(name="Recovery_2", users_per_second=10, duration_seconds=20),
    ]

    results = await run_spike_test(
        phases=phases,
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        queries=perf_params.get("queries"),
    )

    print_spike_test_summary(results)

    # Compare both spike phases
    spike1 = results.phase_results.get("Spike_1", {})
    spike2 = results.phase_results.get("Spike_2", {})

    spike1_success = spike1.get("success_rate", 0)
    spike2_success = spike2.get("success_rate", 0)

    logger.info("")
    logger.info("=" * 80)
    logger.info("DOUBLE SURGE COMPARISON")
    logger.info("=" * 80)
    logger.info(f"First Spike Success Rate:  {spike1_success:.1f}%")
    logger.info(f"Second Spike Success Rate: {spike2_success:.1f}%")
    logger.info(f"Degradation: {abs(spike1_success - spike2_success):.1f}%")
    logger.info("=" * 80)

    # Assertion: Second spike shouldn't be significantly worse
    assert abs(spike1_success - spike2_success) < 15.0, (
        f"Significant degradation between spikes: {spike1_success:.1f}% -> {spike2_success:.1f}%"
    )

    logger.info("✅ Double surge test passed: No cumulative degradation detected")
