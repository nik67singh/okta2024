"""
Concurrent Load Test for Deployed Endpoint.

Runs multiple concurrent requests against any deployed endpoint
(both v1 API and LangGraph SDK endpoints supported).

Generic: agent details and queries are resolved from ``agents_config.json``
via the ``--bot`` / ``--env`` CLI flags (see conftest.py).

Usage
-----
    # Works with external_cs (v1 API)
    pytest tdi_ai_testing/performance/pytest_tests/load_concurrent_endpoint.py --bot=external_cs --env=dev -v

    # Works with ask_bt (LangGraph SDK)
    pytest tdi_ai_testing/performance/pytest_tests/load_concurrent_endpoint.py --bot=ask_bt --env=uat -v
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
from tdi_ai_testing.utils.html_report_generator import generate_concurrent_html_report, generate_concurrent_json_report

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@dataclass
class LoadTestResults:
    """Aggregated results from load test."""
    total_requests: int = 0
    successful: int = 0
    failed: int = 0
    total_time: float = 0.0
    latencies: list[float] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    results: list[RequestResult] = field(default_factory=list)
    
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
    
    @property
    def throughput(self) -> float:
        return self.total_requests / self.total_time if self.total_time > 0 else 0


# Note: execute_single_request is now replaced by the unified execute_request function
# from tdi_ai_testing.performance.core.api_helpers


async def run_concurrent_load_test(
    num_requests: int = 5,
    max_concurrent: int = 3,
    agent_id: str = "",
    endpoint: str = "",
    assistant_id: str = "react_agent",
    agent_key: str = "",
    queries: list[str] | None = None,
) -> LoadTestResults:
    """
    Run concurrent load test against the deployed endpoint.

    Works with both v1 API (external_cs) and LangGraph SDK (ask_bt) endpoints.

    Args:
        num_requests: Total number of requests to make
        max_concurrent: Maximum concurrent requests (semaphore limit)
        agent_id: Agent ID for the bot
        endpoint: API endpoint URL
        assistant_id: Assistant ID
        agent_key: Bot name/key
        queries: Custom list of queries. Falls back to built-in defaults.
    """
    results = LoadTestResults()
    semaphore = asyncio.Semaphore(max_concurrent)

    async def bounded_request(query_id: int, query: str) -> RequestResult:
        async with semaphore:
            return await execute_request(
                endpoint=endpoint,
                agent_id=agent_id,
                assistant_id=assistant_id,
                query=query,
                query_id=query_id,
            )
    
    logger.info("=" * 60)
    logger.info(f"🚀 Starting Concurrent Load Test")
    logger.info(f"   Endpoint: {endpoint[:60]}...")
    logger.info(f"   Agent Key: {agent_key}")
    logger.info(f"   Agent ID: {agent_id}")
    logger.info(f"   Total Requests: {num_requests}")
    logger.info(f"   Max Concurrent: {max_concurrent}")
    logger.info("=" * 60)
    
    start_time = time.time()
    
    # Create tasks for all requests
    _queries = get_test_queries(queries)
    tasks = [
        bounded_request(i + 1, _queries[i % len(_queries)])
        for i in range(num_requests)
    ]
    
    # Execute all concurrently
    request_results = await asyncio.gather(*tasks)
    
    total_time = time.time() - start_time
    
    # Aggregate results
    results.total_time = total_time
    for result in request_results:
        results.results.append(result)
        results.total_requests += 1
        if result.success:
            results.successful += 1
            results.latencies.append(result.latency)
        else:
            results.failed += 1
            if result.error:
                results.errors.append(result.error)
    
    # Print summary
    logger.info("")
    logger.info("=" * 60)
    logger.info("📊 LOAD TEST RESULTS")
    logger.info("=" * 60)
    logger.info(f"Total Requests:    {results.total_requests}")
    logger.info(f"Successful:        {results.successful} ({results.success_rate:.1f}%)")
    logger.info(f"Failed:            {results.failed}")
    logger.info(f"Total Time:        {total_time:.2f}s")
    logger.info(f"Throughput:        {results.total_requests / total_time:.2f} req/s")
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

@pytest.mark.asyncio
async def test_concurrent_3_requests(request, perf_params):
    """Test with 3 concurrent requests."""
    results = await run_concurrent_load_test(num_requests=3, max_concurrent=3, **perf_params)
    
    # Add HTML report to pytest-html extras
    if pytest_html_extras:
        html_content = generate_concurrent_html_report(results, "Concurrent Load Test (3 Requests)", build_test_config(perf_params, Requests="3", Concurrency="3"))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params, Requests="3", Concurrency="3")
    publish_named_json_report(
        "concurrent_3_report.json",
        generate_concurrent_json_report(results, "Concurrent Load Test (3 Requests)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


@pytest.mark.asyncio
async def test_concurrent_5_requests(request, perf_params):
    """Test with 5 requests, max 3 concurrent."""
    results = await run_concurrent_load_test(num_requests=5, max_concurrent=3, **perf_params)
    
    if pytest_html_extras:
        html_content = generate_concurrent_html_report(results, "Concurrent Load Test (5 Requests)", build_test_config(perf_params, Requests="5", Concurrency="3"))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params, Requests="5", Concurrency="3")
    publish_named_json_report(
        "concurrent_5_report.json",
        generate_concurrent_json_report(results, "Concurrent Load Test (5 Requests)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


@pytest.mark.asyncio
async def test_concurrent_10_requests(request, perf_params):
    """Test with 10 requests, max 5 concurrent."""
    results = await run_concurrent_load_test(num_requests=10, max_concurrent=5, **perf_params)
    
    if pytest_html_extras:
        html_content = generate_concurrent_html_report(results, "Concurrent Load Test (10 Requests)", build_test_config(perf_params, Requests="10", Concurrency="5"))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params, Requests="10", Concurrency="5")
    publish_named_json_report(
        "concurrent_10_report.json",
        generate_concurrent_json_report(results, "Concurrent Load Test (10 Requests)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 70, f"Success rate too low: {results.success_rate}%"


@pytest.mark.asyncio
async def test_latency_threshold(request, perf_params):
    """Test that average latency is within acceptable range."""
    results = await run_concurrent_load_test(num_requests=3, max_concurrent=3, **perf_params)
    
    if pytest_html_extras:
        html_content = generate_concurrent_html_report(results, "Latency Threshold Test", build_test_config(perf_params, Requests="3", Concurrency="3", Type="Latency Threshold"))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params, Requests="3", Concurrency="3", Type="Latency Threshold")
    publish_named_json_report(
        "latency_threshold_report.json",
        generate_concurrent_json_report(results, "Latency Threshold Test", test_config),
        category="load-tests",
    )

    assert results.avg_latency < 120, f"Average latency too high: {results.avg_latency}s"


# ============================================================
# Standalone Script Entry Point
# ============================================================

if __name__ == "__main__":
    import argparse
    from tdi_ai_testing.openevals.tests.conftest import build_bot_config, load_bot_dataset

    parser = argparse.ArgumentParser(description="Concurrent Load Test for Deployed Endpoint")
    parser.add_argument("--bot", "-b", type=str, default="test_agent", help="Bot name from agents_config.json")
    parser.add_argument("--env", "-e", type=str, default="dev", help="Environment (dev/uat/prod)")
    parser.add_argument("--requests", "-n", type=int, default=5, help="Number of requests")
    parser.add_argument("--concurrent", "-c", type=int, default=3, help="Max concurrent requests")
    args = parser.parse_args()

    cfg = build_bot_config(args.bot, args.env)
    try:
        rows = load_bot_dataset(args.bot, "golden")
        _cli_queries = [r["question"] for r in rows if "question" in r] or None
    except (FileNotFoundError, KeyError):
        _cli_queries = None

    asyncio.run(run_concurrent_load_test(
        num_requests=args.requests,
        max_concurrent=args.concurrent,
        agent_id=cfg.agent_id,
        endpoint=cfg.get_endpoint(),
        assistant_id=cfg.assistant_id,
        agent_key=cfg.bot_name,
        queries=_cli_queries,
    ))
