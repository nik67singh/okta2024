"""
Sustained Load Testing for Deployed Endpoint.

This module provides sustained load tests that run for extended periods
to evaluate endpoint stability, memory behavior, and consistent performance
under prolonged usage.

Works with both v1 API (external_cs) and LangGraph SDK (ask_bt) endpoints.

Generic: agent details and queries are resolved from ``agents_config.json``
via the ``--bot`` / ``--env`` CLI flags (see conftest.py).

Usage:
    # Run with external_cs (v1 API)
    pytest tdi_ai_testing/performance/pytest_tests/load_sustained_endpoint.py::test_sustained_1_minute --bot=external_cs --env=dev -s -v
    pytest tdi_ai_testing/performance/pytest_tests/load_sustained_endpoint.py::test_sustained_5_minutes --bot=external_cs --env=dev -s -v

    # Run with ask_bt (LangGraph SDK)
    pytest tdi_ai_testing/performance/pytest_tests/load_sustained_endpoint.py::test_sustained_1_minute --bot=ask_bt -s -v

    # Run with HTML report
    pytest tdi_ai_testing/performance/pytest_tests/load_sustained_endpoint.py::test_sustained_10_minutes --bot=external_cs -s -v \
        --html=testing/data/results/sustained_10min_report.html --self-contained-html

    # Run all sustained tests
    pytest tdi_ai_testing/performance/pytest_tests/load_sustained_endpoint.py --bot=external_cs -s -v
"""

import asyncio
import time
import logging
import statistics
from dataclasses import dataclass, field
from typing import List, Optional
from datetime import datetime

import pytest
from dotenv import load_dotenv
from tdi_ai_testing.utils.report_publisher import publish_named_json_report

# Import unified API helper
from tdi_ai_testing.performance.core.api_helpers import execute_request

# Import shared test utilities
from .test_utils import DEFAULT_TEST_QUERIES, build_test_config, get_test_queries

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Try to import pytest-html extras
try:
    from pytest_html import extras as pytest_html_extras
except ImportError:
    pytest_html_extras = None

# Import centralized HTML report generator
from tdi_ai_testing.utils.html_report_generator import generate_sustained_html_report, generate_sustained_json_report


def build_test_config(perf_params: dict, **extra) -> dict:
    """Build a config dict for the HTML report from perf_params."""
    cfg = {
        "Agent": perf_params.get("agent_key", ""),
        "Endpoint": perf_params.get("endpoint", ""),
        "Assistant ID": perf_params.get("assistant_id", ""),
    }
    cfg.update(extra)
    return cfg

REQUEST_TIMEOUT = 120  # seconds

# Fallback queries used only when no dataset is available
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


# ============================================================
# Data Classes
# ============================================================

@dataclass
class SustainedTestResult:
    """Result from a single request in sustained test."""
    query_number: int
    query: str
    success: bool
    latency: float
    response_length: int
    error: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class SustainedTestSummary:
    """Summary of sustained load test results."""
    test_name: str
    duration_minutes: float
    actual_duration_seconds: float
    total_requests: int
    successful_requests: int
    failed_requests: int
    success_rate: float
    throughput: float  # requests per second
    latencies: List[float] = field(default_factory=list)
    results: List[SustainedTestResult] = field(default_factory=list)
    
    @property
    def min_latency(self) -> float:
        return min(self.latencies) if self.latencies else 0
    
    @property
    def max_latency(self) -> float:
        return max(self.latencies) if self.latencies else 0
    
    @property
    def avg_latency(self) -> float:
        return statistics.mean(self.latencies) if self.latencies else 0
    
    @property
    def p50_latency(self) -> float:
        return statistics.median(self.latencies) if self.latencies else 0
    
    @property
    def p95_latency(self) -> float:
        if not self.latencies:
            return 0
        sorted_latencies = sorted(self.latencies)
        idx = int(len(sorted_latencies) * 0.95)
        return sorted_latencies[min(idx, len(sorted_latencies) - 1)]
    
    @property
    def p99_latency(self) -> float:
        if not self.latencies:
            return 0
        sorted_latencies = sorted(self.latencies)
        idx = int(len(sorted_latencies) * 0.99)
        return sorted_latencies[min(idx, len(sorted_latencies) - 1)]


# ============================================================
# Core Sustained Test Logic
# ============================================================

async def send_sustained_request(
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    query: str,
    query_number: int,
) -> SustainedTestResult:
    """Send a single request and track timing.

    Uses the unified execute_request to work with both bot types.
    """
    logger.info(f"[Query {query_number}] 📤 REQUEST:")
    logger.info(f"    Agent ID: {agent_id}")
    logger.info(f"    Message: {query}")

    # Use unified API request
    base_result = await execute_request(
        endpoint=endpoint,
        agent_id=agent_id,
        assistant_id=assistant_id,
        query=query,
        query_id=query_number,
    )

    # Convert to SustainedTestResult
    result = SustainedTestResult(
        query_number=query_number,
        query=query,
        success=base_result.success,
        latency=base_result.latency,
        response_length=len(base_result.response) if base_result.response else 0,
        error=base_result.error,
    )

    if result.success:
        logger.info(f"[Query {query_number}] 📥 RESPONSE ({result.latency:.2f}s):")
        logger.info(f"    Status: SUCCESS")
        logger.info(f"    Response length: {result.response_length} chars")
        logger.info(f"✓ Query {query_number}: {result.latency:.2f}s - {query[:50]}...")
    else:
        logger.error(f"[Query {query_number}] ✗ FAILED ({result.latency:.2f}s): {result.error}")

    return result


async def run_sustained_load_test(
    duration_minutes: float,
    agent_id: str = "",
    endpoint: str = "",
    assistant_id: str = "react_agent",
    agent_key: str = "",
    queries: list[str] | None = None,
) -> SustainedTestSummary:
    """
    Run sustained load test for specified duration.

    Works with both v1 API (external_cs) and LangGraph SDK (ask_bt) endpoints.

    Sends sequential requests continuously for the specified duration,
    measuring response times and tracking success/failure rates.
    """
    duration_seconds = duration_minutes * 60
    start_time = time.time()
    results: List[SustainedTestResult] = []
    query_index = 0
    _queries = queries or DEFAULT_TEST_QUERIES

    logger.info("=" * 70)
    logger.info("🚀 Starting Sustained Load Test")
    logger.info(f"   Endpoint: {endpoint[:60]}...")
    logger.info(f"   Agent Key: {agent_key}")
    logger.info(f"   Agent ID: {agent_id}")
    logger.info(f"   Duration: {duration_minutes} minutes ({duration_seconds}s)")
    logger.info(f"   Mode: Sustained (sequential requests)")
    logger.info("=" * 70)

    while True:
        elapsed = time.time() - start_time
        remaining = duration_seconds - elapsed

        # Check if we should continue
        if elapsed >= duration_seconds:
            break

        logger.info(f"\n⏱️  Elapsed: {int(elapsed)}s / {int(duration_seconds)}s (Remaining: {int(remaining)}s)")

        # Get next query (cycle through available queries)
        query = _queries[query_index % len(_queries)]
        query_index += 1

        # Send request using unified API
        result = await send_sustained_request(
            endpoint=endpoint,
            agent_id=agent_id,
            assistant_id=assistant_id,
            query=query,
            query_number=query_index,
        )
        results.append(result)
    
    # Calculate summary
    end_time = time.time()
    actual_duration = end_time - start_time
    successful = [r for r in results if r.success]
    failed = [r for r in results if not r.success]
    
    summary = SustainedTestSummary(
        test_name=f"sustained_{int(duration_minutes)}min",
        duration_minutes=duration_minutes,
        actual_duration_seconds=actual_duration,
        total_requests=len(results),
        successful_requests=len(successful),
        failed_requests=len(failed),
        success_rate=(len(successful) / len(results) * 100) if results else 0,
        throughput=len(results) / actual_duration if actual_duration > 0 else 0,
        latencies=[r.latency for r in successful],
        results=results
    )
    
    # Log summary
    logger.info("")
    logger.info("=" * 70)
    logger.info("📊 SUSTAINED LOAD TEST RESULTS")
    logger.info("=" * 70)
    logger.info(f"Test Duration:     {actual_duration:.2f}s ({actual_duration/60:.1f} min)")
    logger.info(f"Total Requests:    {summary.total_requests}")
    logger.info(f"Successful:        {summary.successful_requests} ({summary.success_rate:.1f}%)")
    logger.info(f"Failed:            {summary.failed_requests}")
    logger.info(f"Throughput:        {summary.throughput:.3f} req/s")
    logger.info("")
    logger.info("Latency Metrics (successful requests):")
    logger.info(f"  Min:    {summary.min_latency:.2f}s")
    logger.info(f"  Max:    {summary.max_latency:.2f}s")
    logger.info(f"  Avg:    {summary.avg_latency:.2f}s")
    logger.info(f"  P50:    {summary.p50_latency:.2f}s")
    logger.info(f"  P95:    {summary.p95_latency:.2f}s")
    logger.info(f"  P99:    {summary.p99_latency:.2f}s")
    logger.info("=" * 70)
    
    return summary


# ============================================================
# Pytest Test Cases - Different Durations
# ============================================================

@pytest.fixture
def extra(request):
    """Fixture for pytest-html extras."""
    extras_list = []
    yield extras_list
    if hasattr(request.node, 'stash'):
        request.node.stash['extras'] = extras_list


@pytest.mark.asyncio
async def test_sustained_1_minute(request, perf_params):
    """Sustained test for 1 minute."""
    results = await run_sustained_load_test(duration_minutes=1, **perf_params)
    
    if pytest_html_extras:
        html_content = generate_sustained_html_report(results, "Sustained Load Test", build_test_config(perf_params))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params)
    publish_named_json_report(
        "sustained_1min_report.json",
        generate_sustained_json_report(results, "Sustained Load Test (1 min)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


@pytest.mark.asyncio
async def test_sustained_2_minutes(request, perf_params):
    """Sustained test for 2 minutes."""
    results = await run_sustained_load_test(duration_minutes=2, **perf_params)

    if pytest_html_extras:
        html_content = generate_sustained_html_report(results, "Sustained Load Test", build_test_config(perf_params))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params)
    publish_named_json_report(
        "sustained_2min_report.json",
        generate_sustained_json_report(results, "Sustained Load Test (2 min)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


@pytest.mark.asyncio
async def test_sustained_3_minutes(request, perf_params):
    """Sustained test for 3 minutes."""
    results = await run_sustained_load_test(duration_minutes=3, **perf_params)

    if pytest_html_extras:
        html_content = generate_sustained_html_report(results, "Sustained Load Test", build_test_config(perf_params))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params)
    publish_named_json_report(
        "sustained_3min_report.json",
        generate_sustained_json_report(results, "Sustained Load Test (3 min)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


@pytest.mark.asyncio
async def test_sustained_5_minutes(request, perf_params):
    """Sustained test for 5 minutes."""
    results = await run_sustained_load_test(duration_minutes=5, **perf_params)

    if pytest_html_extras:
        html_content = generate_sustained_html_report(results, "Sustained Load Test", build_test_config(perf_params))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params)
    publish_named_json_report(
        "sustained_5min_report.json",
        generate_sustained_json_report(results, "Sustained Load Test (5 min)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


@pytest.mark.asyncio
async def test_sustained_10_minutes(request, perf_params):
    """Sustained test for 10 minutes."""
    results = await run_sustained_load_test(duration_minutes=10, **perf_params)
    
    if pytest_html_extras:
        html_content = generate_sustained_html_report(results, "Sustained Load Test", build_test_config(perf_params))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params)
    publish_named_json_report(
        "sustained_10min_report.json",
        generate_sustained_json_report(results, "Sustained Load Test (10 min)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


@pytest.mark.asyncio
async def test_sustained_15_minutes(request, perf_params):
    """Sustained test for 15 minutes."""
    results = await run_sustained_load_test(duration_minutes=15, **perf_params)

    if pytest_html_extras:
        html_content = generate_sustained_html_report(results, "Sustained Load Test", build_test_config(perf_params))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params)
    publish_named_json_report(
        "sustained_15min_report.json",
        generate_sustained_json_report(results, "Sustained Load Test (15 min)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


@pytest.mark.asyncio
async def test_sustained_30_minutes(request, perf_params):
    """Sustained test for 30 minutes."""
    results = await run_sustained_load_test(duration_minutes=30, **perf_params)

    if pytest_html_extras:
        html_content = generate_sustained_html_report(results, "Sustained Load Test", build_test_config(perf_params))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params)
    publish_named_json_report(
        "sustained_30min_report.json",
        generate_sustained_json_report(results, "Sustained Load Test (30 min)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


@pytest.mark.asyncio
async def test_sustained_60_minutes(request, perf_params):
    """Sustained test for 60 minutes (1 hour)."""
    results = await run_sustained_load_test(duration_minutes=60, **perf_params)

    if pytest_html_extras:
        html_content = generate_sustained_html_report(results, "Sustained Load Test", build_test_config(perf_params))
        request.node.user_properties.append(('html', html_content))

    test_config = build_test_config(perf_params)
    publish_named_json_report(
        "sustained_60min_report.json",
        generate_sustained_json_report(results, "Sustained Load Test (60 min)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate too low: {results.success_rate}%"


# ============================================================
# Standalone Script Entry Point
# ============================================================

if __name__ == "__main__":
    import argparse
    from tdi_ai_testing.openevals.tests.conftest import build_bot_config, load_bot_dataset

    parser = argparse.ArgumentParser(description="Sustained Load Test for Deployed Endpoint")
    parser.add_argument("--bot", "-b", type=str, default="test_agent", help="Bot name from agents_config.json")
    parser.add_argument("--env", "-e", type=str, default="dev", help="Environment (dev/uat/prod)")
    parser.add_argument("--duration", "-d", type=float, default=5, help="Duration in minutes (default: 5)")
    args = parser.parse_args()

    cfg = build_bot_config(args.bot, args.env)
    try:
        rows = load_bot_dataset(args.bot, "golden")
        _cli_queries = [r["question"] for r in rows if "question" in r] or None
    except (FileNotFoundError, KeyError):
        _cli_queries = None

    print(f"Running sustained load test for {args.duration} minutes against bot '{args.bot}'...")
    asyncio.run(run_sustained_load_test(
        duration_minutes=args.duration,
        agent_id=cfg.agent_id,
        endpoint=cfg.get_endpoint(),
        assistant_id=cfg.assistant_id,
        agent_key=cfg.bot_name,
        queries=_cli_queries,
    ))
