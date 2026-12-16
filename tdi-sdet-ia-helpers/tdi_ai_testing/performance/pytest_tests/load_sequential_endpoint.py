"""
Sequential Load Test for Deployed Endpoint.

Runs sequential requests (one at a time) against any deployed endpoint
(both v1 API and LangGraph SDK endpoints supported).
Each request completes before the next one starts.

Generic: agent details and queries are resolved from ``agents_config.json``
via the ``--bot`` / ``--env`` CLI flags (see conftest.py).

Usage
-----
    # Works with external_cs (v1 API)
    pytest tdi_ai_testing/performance/pytest_tests/load_sequential_endpoint.py --bot=external_cs --env=dev -v

    # Works with ask_bt (LangGraph SDK)
    pytest tdi_ai_testing/performance/pytest_tests/load_sequential_endpoint.py --bot=ask_bt --env=uat -v
"""

import asyncio
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any

import pytest
from tdi_ai_testing.utils.report_publisher import publish_named_json_report

# Import unified API helper
from tdi_ai_testing.performance.core.api_helpers import execute_request, RequestResult

# Import shared test utilities
from .test_utils import DEFAULT_TEST_QUERIES, build_test_config, get_test_queries

# pytest-html extra for embedding HTML in reports
try:
    from pytest_html import extras as pytest_html_extras
except ImportError:
    pytest_html_extras = None

# Import centralized HTML report generator
from tdi_ai_testing.utils.html_report_generator import generate_sequential_html_report, generate_sequential_json_report


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@dataclass
class SequentialTestResults:
    """Aggregated results from sequential load test."""
    total_requests: int = 0
    successful: int = 0
    failed: int = 0
    latencies: list[float] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    results: list[RequestResult] = field(default_factory=list)
    duration_seconds: float = 0
    
    @property
    def success_rate(self) -> float:
        return (self.successful / self.total_requests * 100) if self.total_requests else 0
    
    @property
    def avg_latency(self) -> float:
        return sum(self.latencies) / len(self.latencies) if self.latencies else 0
    
    @property
    def min_latency(self) -> float:
        return min(self.latencies) if self.latencies else 0
    
    @property
    def max_latency(self) -> float:
        return max(self.latencies) if self.latencies else 0
    
    @property
    def p95_latency(self) -> float:
        if not self.latencies:
            return 0
        sorted_latencies = sorted(self.latencies)
        idx = int(len(sorted_latencies) * 0.95)
        return sorted_latencies[min(idx, len(sorted_latencies) - 1)]


# Note: execute_single_request is now replaced by the unified execute_request function
# from tdi_ai_testing.performance.core.api_helpers


async def run_sequential_load_test(
    duration_minutes: float = 10,
    agent_id: str = "",
    endpoint: str = "",
    assistant_id: str = "react_agent",
    agent_key: str = "",
    queries: list[str] | None = None,
) -> SequentialTestResults:
    """
    Run sequential load test against the deployed endpoint for specified duration.

    Works with both v1 API (external_cs) and LangGraph SDK (ask_bt) endpoints.

    Args:
        duration_minutes: How long to run the test in minutes
        agent_id: Agent ID for the bot
        endpoint: API endpoint URL
        assistant_id: Assistant ID
        agent_key: Bot name/key
        queries: Custom list of queries. Falls back to built-in defaults.
    """
    results = SequentialTestResults()

    duration_seconds = duration_minutes * 60

    logger.info("=" * 60)
    logger.info(f"🚀 Starting Sequential Load Test")
    logger.info(f"   Endpoint: {endpoint[:60]}...")
    logger.info(f"   Agent Key: {agent_key}")
    logger.info(f"   Agent ID: {agent_id}")
    logger.info(f"   Duration: {duration_minutes} minutes ({duration_seconds}s)")
    logger.info(f"   Mode: Sequential (one request at a time)")
    logger.info("=" * 60)

    start_time = time.time()
    query_id = 0
    _queries = queries or get_test_queries(queries)

    while (time.time() - start_time) < duration_seconds:
        query_id += 1
        query = _queries[(query_id - 1) % len(_queries)]

        elapsed = time.time() - start_time
        remaining = duration_seconds - elapsed
        logger.info(f"\n⏱️  Elapsed: {elapsed:.0f}s / {duration_seconds}s (Remaining: {remaining:.0f}s)")

        result = await execute_request(
            endpoint=endpoint,
            agent_id=agent_id,
            assistant_id=assistant_id,
            query=query,
            query_id=query_id,
        )
        
        results.results.append(result)
        results.total_requests += 1
        if result.success:
            results.successful += 1
            results.latencies.append(result.latency)
        else:
            results.failed += 1
            if result.error:
                results.errors.append(result.error)
    
    results.duration_seconds = time.time() - start_time
    
    # Print summary
    logger.info("")
    logger.info("=" * 60)
    logger.info("📊 SEQUENTIAL LOAD TEST RESULTS")
    logger.info("=" * 60)
    logger.info(f"Test Duration:     {results.duration_seconds:.2f}s ({results.duration_seconds/60:.1f} min)")
    logger.info(f"Total Requests:    {results.total_requests}")
    logger.info(f"Successful:        {results.successful} ({results.success_rate:.1f}%)")
    logger.info(f"Failed:            {results.failed}")
    logger.info(f"Throughput:        {results.total_requests / results.duration_seconds:.3f} req/s")
    logger.info("")
    logger.info("Latency Metrics (successful requests):")
    logger.info(f"  Min:    {results.min_latency:.2f}s")
    logger.info(f"  Max:    {results.max_latency:.2f}s")
    logger.info(f"  Avg:    {results.avg_latency:.2f}s")
    logger.info(f"  P95:    {results.p95_latency:.2f}s")
    logger.info("=" * 60)
    
    if results.errors:
        logger.info("")
        logger.info("Sample Errors:")
        for err in results.errors[:3]:
            logger.info(f"  - {err[:100]}...")
    
    return results


# ============================================================
# Pytest Test Cases
# ============================================================

@pytest.fixture
def extra(request):
    """Fixture to add extra HTML to the report."""
    extras_list = []
    yield extras_list
    if hasattr(request.node, 'stash'):
        request.node.stash['extras'] = extras_list


@pytest.mark.asyncio
async def test_sequential_1_minute(request, perf_params):
    """Sequential test for 1 minute."""
    results = await run_sequential_load_test(duration_minutes=1, **perf_params)
    
    # Add HTML report to pytest-html extras
    if pytest_html_extras:
        html_content = generate_sequential_html_report(results, "Sequential Load Test", build_test_config(perf_params))
        # Use pytest-html's extra mechanism via user_properties
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params)
    publish_named_json_report(
        "sequential_1min_report.json",
        generate_sequential_json_report(results, "Sequential Load Test (1 min)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


@pytest.mark.asyncio
async def test_sequential_5_minutes(request, perf_params):
    """Sequential test for 5 minutes."""
    results = await run_sequential_load_test(duration_minutes=5, **perf_params)

    # Add HTML report to pytest-html extras
    if pytest_html_extras:
        html_content = generate_sequential_html_report(results, "Sequential Load Test", build_test_config(perf_params))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params)
    publish_named_json_report(
        "sequential_5min_report.json",
        generate_sequential_json_report(results, "Sequential Load Test (5 min)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


@pytest.mark.asyncio
async def test_sequential_10_minutes(request, perf_params):
    """Sequential test for 10 minutes."""
    results = await run_sequential_load_test(duration_minutes=10, **perf_params)

    # Add HTML report to pytest-html extras
    if pytest_html_extras:
        html_content = generate_sequential_html_report(results, "Sequential Load Test", build_test_config(perf_params))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params)
    publish_named_json_report(
        "sequential_10min_report.json",
        generate_sequential_json_report(results, "Sequential Load Test (10 min)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


@pytest.mark.asyncio
async def test_sequential_2_minutes(request, perf_params):
    """Sequential test for 2 minutes."""
    results = await run_sequential_load_test(duration_minutes=2, **perf_params)

    # Add HTML report to pytest-html extras
    if pytest_html_extras:
        html_content = generate_sequential_html_report(results, "Sequential Load Test", build_test_config(perf_params))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params)
    publish_named_json_report(
        "sequential_2min_report.json",
        generate_sequential_json_report(results, "Sequential Load Test (2 min)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


@pytest.mark.asyncio
async def test_sequential_3_minutes(request, perf_params):
    """Sequential test for 3 minutes."""
    results = await run_sequential_load_test(duration_minutes=3, **perf_params)

    # Add HTML report to pytest-html extras
    if pytest_html_extras:
        html_content = generate_sequential_html_report(results, "Sequential Load Test", build_test_config(perf_params))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params)
    publish_named_json_report(
        "sequential_3min_report.json",
        generate_sequential_json_report(results, "Sequential Load Test (3 min)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


@pytest.mark.asyncio
async def test_sequential_15_minutes(request, perf_params):
    """Sequential test for 15 minutes."""
    results = await run_sequential_load_test(duration_minutes=15, **perf_params)

    # Add HTML report to pytest-html extras
    if pytest_html_extras:
        html_content = generate_sequential_html_report(results, "Sequential Load Test", build_test_config(perf_params))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params)
    publish_named_json_report(
        "sequential_15min_report.json",
        generate_sequential_json_report(results, "Sequential Load Test (15 min)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


@pytest.mark.asyncio
async def test_sequential_30_minutes(request, perf_params):
    """Sequential test for 30 minutes."""
    results = await run_sequential_load_test(duration_minutes=30, **perf_params)

    # Add HTML report to pytest-html extras
    if pytest_html_extras:
        html_content = generate_sequential_html_report(results, "Sequential Load Test", build_test_config(perf_params))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params)
    publish_named_json_report(
        "sequential_30min_report.json",
        generate_sequential_json_report(results, "Sequential Load Test (30 min)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


@pytest.mark.asyncio
async def test_sequential_60_minutes(request, perf_params):
    """Sequential test for 60 minutes (1 hour)."""
    results = await run_sequential_load_test(duration_minutes=60, **perf_params)

    # Add HTML report to pytest-html extras
    if pytest_html_extras:
        html_content = generate_sequential_html_report(results, "Sequential Load Test", build_test_config(perf_params))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params)
    publish_named_json_report(
        "sequential_60min_report.json",
        generate_sequential_json_report(results, "Sequential Load Test (60 min)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


# ============================================================
# Standalone Script Entry Point
# ============================================================

if __name__ == "__main__":
    import argparse
    from tdi_ai_testing.openevals.tests.conftest import build_bot_config, load_bot_dataset

    parser = argparse.ArgumentParser(description="Sequential Load Test for Deployed Endpoint")
    parser.add_argument("--bot", "-b", type=str, default="test_agent", help="Bot name from agents_config.json")
    parser.add_argument("--env", "-e", type=str, default="dev", help="Environment (dev/uat/prod)")
    parser.add_argument("--duration", "-d", type=float, default=10, help="Duration in minutes")
    args = parser.parse_args()

    cfg = build_bot_config(args.bot, args.env)
    try:
        rows = load_bot_dataset(args.bot, "golden")
        _cli_queries = [r["question"] for r in rows if "question" in r] or None
    except (FileNotFoundError, KeyError):
        _cli_queries = None

    asyncio.run(run_sequential_load_test(
        duration_minutes=args.duration,
        agent_id=cfg.agent_id,
        endpoint=cfg.get_endpoint(),
        assistant_id=cfg.assistant_id,
        agent_key=cfg.bot_name,
        queries=_cli_queries,
    ))
