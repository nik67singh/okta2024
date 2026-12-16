"""
Rapid Turn Rate Load Tests.

Implements burst load testing with minimal inter-turn delay to test the bot's
ability to handle rapid successive requests from users.

These tests validate:
- High request rate handling (users per second)
- Minimal inter-turn delay tolerance
- Burst traffic resilience
- Rate limiting behavior

Compatible with both v1 API (external_cs) and LangGraph SDK (ask_bt).

Usage
-----
    # Rapid burst: 50 users/second
    pytest tdi_ai_testing/performance/pytest_tests/load_rapid_turn_endpoint.py::test_rapid_burst_50_users_per_second --bot=external_cs --env=dev -v

    # Maximum burst: 100 users/second
    pytest tdi_ai_testing/performance/pytest_tests/load_rapid_turn_endpoint.py::test_rapid_burst_100_users_per_second --bot=ask_bt --env=dev -v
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
    build_test_config,
)

logger = logging.getLogger(__name__)


@dataclass
class RapidBurstResults:
    """Results from rapid burst load test."""
    target_users_per_second: int = 0
    total_users: int = 0
    test_duration: float = 0.0
    successful_requests: int = 0
    failed_requests: int = 0
    rate_limit_errors: int = 0
    timeout_errors: int = 0
    latencies: list[float] = field(default_factory=list)
    actual_throughput: float = 0.0

    def calculate_metrics(self):
        """Calculate aggregate metrics."""
        if not self.latencies:
            return {}

        sorted_latencies = sorted(self.latencies)
        n = len(sorted_latencies)

        return {
            "target_users_per_second": self.target_users_per_second,
            "total_users": self.total_users,
            "test_duration_seconds": self.test_duration,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "success_rate": (
                self.successful_requests / (self.successful_requests + self.failed_requests) * 100
                if (self.successful_requests + self.failed_requests) > 0 else 0
            ),
            "rate_limit_errors": self.rate_limit_errors,
            "timeout_errors": self.timeout_errors,
            "actual_throughput": self.actual_throughput,
            "latency": {
                "min": min(self.latencies),
                "max": max(self.latencies),
                "avg": statistics.mean(self.latencies),
                "median": statistics.median(self.latencies),
                "p95": sorted_latencies[int(n * 0.95)] if n > 0 else 0,
                "p99": sorted_latencies[int(n * 0.99)] if n > 0 else 0,
            },
        }


async def run_rapid_burst_test(
    users_per_second: int,
    duration_seconds: int,
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    agent_key: str,
    queries: list[str] | None = None,
) -> RapidBurstResults:
    """
    Run rapid burst load test.

    Sends requests at specified rate (users/second) for given duration.

    Parameters
    ----------
    users_per_second : int
        Target request rate (users/s)
    duration_seconds : int
        Test duration in seconds
    endpoint : str
        API endpoint URL
    agent_id : str
        Agent ID
    assistant_id : str
        Assistant ID
    agent_key : str
        Bot name/key
    queries : list[str], optional
        Custom queries

    Returns
    -------
    RapidBurstResults
        Test results
    """
    results = RapidBurstResults(
        target_users_per_second=users_per_second,
    )

    _queries = queries or DEFAULT_TEST_QUERIES

    logger.info("=" * 80)
    logger.info("🚀 Starting Rapid Burst Load Test")
    logger.info(f"   Endpoint: {endpoint[:60]}...")
    logger.info(f"   Agent Key: {agent_key}")
    logger.info(f"   Target Rate: {users_per_second} users/second")
    logger.info(f"   Duration: {duration_seconds} seconds")
    logger.info(f"   Expected Total: ~{users_per_second * duration_seconds} requests")
    logger.info("=" * 80)

    start_time = time.time()
    request_count = 0

    async def send_burst_request(query_id: int, query: str):
        """Send a single burst request and collect results."""
        try:
            response = await execute_request(
                endpoint=endpoint,
                agent_id=agent_id,
                assistant_id=assistant_id,
                query=query,
                query_id=query_id,
                session_id=None,  # Burst tests use independent requests
            )

            if response.success:
                results.successful_requests += 1
                results.latencies.append(response.latency)
            else:
                results.failed_requests += 1

                # Categorize errors
                if response.error:
                    error_lower = response.error.lower()
                    if "rate limit" in error_lower or "429" in error_lower:
                        results.rate_limit_errors += 1
                    elif "timeout" in error_lower or "timed out" in error_lower:
                        results.timeout_errors += 1

        except Exception as e:
            results.failed_requests += 1
            logger.error(f"[Query {query_id}] Exception: {e}")

    # Calculate interval between requests to achieve target rate
    interval = 1.0 / users_per_second

    tasks = []
    query_id = 0

    while time.time() - start_time < duration_seconds:
        query_id += 1
        query = _queries[(query_id - 1) % len(_queries)]

        # Create task for this request
        task = asyncio.create_task(send_burst_request(query_id, query))
        tasks.append(task)

        # Wait for next burst interval
        await asyncio.sleep(interval)

        # Log progress every second
        if query_id % users_per_second == 0:
            elapsed = time.time() - start_time
            logger.info(
                f"⏱️  {elapsed:.1f}s: Sent {query_id} requests "
                f"({query_id / elapsed:.1f} req/s actual)"
            )

    # Wait for all requests to complete
    await asyncio.gather(*tasks, return_exceptions=True)

    results.test_duration = time.time() - start_time
    results.total_users = query_id
    results.actual_throughput = query_id / results.test_duration

    return results


def print_rapid_burst_results(results: RapidBurstResults):
    """Print formatted results from rapid burst test."""
    metrics = results.calculate_metrics()

    logger.info("")
    logger.info("=" * 80)
    logger.info("📊 RAPID BURST LOAD TEST RESULTS")
    logger.info("=" * 80)
    logger.info(f"Configuration:")
    logger.info(f"  Target Rate:            {metrics['target_users_per_second']} req/s")
    logger.info(f"  Test Duration:          {metrics['test_duration_seconds']:.2f}s")
    logger.info("")
    logger.info(f"Throughput:")
    logger.info(f"  Total Requests:         {metrics['total_users']}")
    logger.info(f"  Actual Throughput:      {metrics['actual_throughput']:.2f} req/s")
    logger.info(f"  Rate Achievement:       {(metrics['actual_throughput'] / metrics['target_users_per_second']) * 100:.1f}%")
    logger.info("")
    logger.info(f"Results:")
    logger.info(f"  Successful:             {metrics['successful_requests']} ({metrics['success_rate']:.1f}%)")
    logger.info(f"  Failed:                 {metrics['failed_requests']}")
    logger.info(f"  Rate Limit Errors:      {metrics['rate_limit_errors']}")
    logger.info(f"  Timeout Errors:         {metrics['timeout_errors']}")
    logger.info("")

    if metrics.get("latency"):
        lat = metrics["latency"]
        logger.info(f"Latency (successful requests):")
        logger.info(f"  Min:    {lat['min']:.2f}s")
        logger.info(f"  Max:    {lat['max']:.2f}s")
        logger.info(f"  Avg:    {lat['avg']:.2f}s")
        logger.info(f"  Median: {lat['median']:.2f}s")
        logger.info(f"  P95:    {lat['p95']:.2f}s")
        logger.info(f"  P99:    {lat['p99']:.2f}s")

    logger.info("=" * 80)


# ============================================================================
#  Pytest Test Functions
# ============================================================================

@pytest.mark.asyncio
@pytest.mark.performance
async def test_rapid_burst_10_users_per_second(perf_params):
    """
    Rapid Burst Test: 10 users/second for 30 seconds.

    Validates:
    - Moderate burst handling
    - No rate limiting at low rates
    - Baseline for burst capacity

    Expected: >95% success rate, minimal rate limit errors
    """
    results = await run_rapid_burst_test(
        users_per_second=10,
        duration_seconds=30,
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        agent_key=perf_params["agent_key"],
        queries=perf_params.get("queries"),
    )

    print_rapid_burst_results(results)

    metrics = results.calculate_metrics()

    # Assertions
    assert metrics["success_rate"] >= 95.0, (
        f"Success rate {metrics['success_rate']:.1f}% < 95%"
    )

    assert metrics["rate_limit_errors"] == 0, (
        f"Rate limit errors detected at only 10 req/s"
    )


@pytest.mark.asyncio
@pytest.mark.performance
async def test_rapid_burst_50_users_per_second(perf_params):
    """
    Rapid Burst Test: 50 users/second for 30 seconds.

    Validates:
    - High burst handling
    - Rate limiting behavior
    - System capacity under burst

    Expected: >80% success rate, some rate limiting acceptable
    """
    results = await run_rapid_burst_test(
        users_per_second=50,
        duration_seconds=30,
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        agent_key=perf_params["agent_key"],
        queries=perf_params.get("queries"),
    )

    print_rapid_burst_results(results)

    metrics = results.calculate_metrics()

    # More lenient for high rate
    assert metrics["success_rate"] >= 80.0, (
        f"Success rate {metrics['success_rate']:.1f}% < 80%"
    )

    # Rate limiting is acceptable at this rate
    logger.info(f"Rate limit error rate: {(metrics['rate_limit_errors'] / metrics['total_users']) * 100:.1f}%")


@pytest.mark.asyncio
@pytest.mark.performance
@pytest.mark.slow
async def test_rapid_burst_100_users_per_second(perf_params):
    """
    Rapid Burst Test: 100 users/second for 30 seconds.

    Validates:
    - Maximum burst capacity
    - Rate limiting threshold discovery
    - System behavior under extreme burst

    Expected: May hit rate limits - exploratory test
    Total: ~3000 requests
    """
    results = await run_rapid_burst_test(
        users_per_second=100,
        duration_seconds=30,
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        agent_key=perf_params["agent_key"],
        queries=perf_params.get("queries"),
    )

    print_rapid_burst_results(results)

    metrics = results.calculate_metrics()

    # Very lenient - exploratory
    logger.info("")
    logger.info("=" * 80)
    logger.info("EXTREME BURST TEST SUMMARY")
    logger.info("=" * 80)
    logger.info(f"Target rate: {metrics['target_users_per_second']} req/s")
    logger.info(f"Achieved rate: {metrics['actual_throughput']:.2f} req/s")
    logger.info(f"Success rate: {metrics['success_rate']:.1f}%")
    logger.info(f"Rate limit errors: {metrics['rate_limit_errors']} ({(metrics['rate_limit_errors'] / metrics['total_users']) * 100:.1f}%)")
    logger.info("=" * 80)


@pytest.mark.asyncio
@pytest.mark.performance
async def test_rapid_minimal_inter_turn_delay(perf_params):
    """
    Rapid Turn Rate Test: 10 users, 10 turns each, minimal delay between turns.

    Tests multi-turn conversations with rapid successive turns from the same user.

    Validates:
    - Same-user burst handling
    - Context switching speed
    - Session handling under rapid turns

    Expected: >90% success rate
    """
    NUM_USERS = 10
    TURNS_PER_USER = 10
    INTER_TURN_DELAY = 0.1  # 100ms between turns

    logger.info("=" * 80)
    logger.info("🚀 Starting Rapid Minimal Inter-Turn Delay Test")
    logger.info(f"   Users: {NUM_USERS}")
    logger.info(f"   Turns per User: {TURNS_PER_USER}")
    logger.info(f"   Inter-Turn Delay: {INTER_TURN_DELAY}s")
    logger.info("=" * 80)

    successful = 0
    failed = 0
    latencies = []

    async def rapid_user_conversation(user_id: int):
        """Run rapid conversation for one user."""
        nonlocal successful, failed

        session_id = None
        queries = perf_params.get("queries") or DEFAULT_TEST_QUERIES

        for turn in range(1, TURNS_PER_USER + 1):
            query = queries[(turn - 1) % len(queries)]

            try:
                response = await execute_request(
                    endpoint=perf_params["endpoint"],
                    agent_id=perf_params["agent_id"],
                    assistant_id=perf_params["assistant_id"],
                    query=query,
                    query_id=turn,
                    session_id=session_id,
                )

                if turn == 1 and hasattr(response, 'session_id'):
                    session_id = response.session_id

                if response.success:
                    successful += 1
                    latencies.append(response.latency)
                else:
                    failed += 1

                # Minimal delay between turns
                await asyncio.sleep(INTER_TURN_DELAY)

            except Exception as e:
                failed += 1
                logger.error(f"[User {user_id} Turn {turn}] Exception: {e}")

    start_time = time.time()

    # Run all users concurrently
    tasks = [rapid_user_conversation(i) for i in range(NUM_USERS)]
    await asyncio.gather(*tasks)

    duration = time.time() - start_time

    # Results
    total = successful + failed
    success_rate = (successful / total * 100) if total > 0 else 0

    logger.info("")
    logger.info("=" * 80)
    logger.info("📊 RAPID INTER-TURN DELAY TEST RESULTS")
    logger.info("=" * 80)
    logger.info(f"Total Turns:     {total}")
    logger.info(f"Successful:      {successful} ({success_rate:.1f}%)")
    logger.info(f"Failed:          {failed}")
    logger.info(f"Duration:        {duration:.2f}s")

    if latencies:
        logger.info(f"Avg Latency:     {statistics.mean(latencies):.2f}s")
        logger.info(f"P95 Latency:     {sorted(latencies)[int(len(latencies) * 0.95)]:.2f}s")

    logger.info("=" * 80)

    # Assertion
    assert success_rate >= 90.0, f"Success rate {success_rate:.1f}% < 90%"
