"""
Ramp-Up Load Test for Deployed Endpoint.

Gradually increases concurrent requests to test endpoint scaling behavior.
Starts with 1 concurrent request and ramps up to max_concurrent in stages.

Works with both v1 API (external_cs) and LangGraph SDK (ask_bt) endpoints.

Generic: agent details and queries are resolved from ``agents_config.json``
via the ``--bot`` / ``--env`` CLI flags (see conftest.py).

Usage
-----
    # Works with external_cs (v1 API)
    pytest tdi_ai_testing/performance/pytest_tests/load_rampup_endpoint.py --bot=external_cs --env=dev -v

    # Works with ask_bt (LangGraph SDK)
    pytest tdi_ai_testing/performance/pytest_tests/load_rampup_endpoint.py --bot=ask_bt --env=uat -v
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
from tdi_ai_testing.performance.core.api_helpers import execute_request

# Import shared test utilities
from .test_utils import DEFAULT_TEST_QUERIES, build_test_config, get_test_queries

# pytest-html extra for embedding HTML in reports
try:
    from pytest_html import extras as pytest_html_extras
except ImportError:
    pytest_html_extras = None

# Import centralized HTML report generator
from tdi_ai_testing.utils.html_report_generator import generate_rampup_html_report, generate_rampup_json_report


def build_test_config(perf_params: dict, **extra) -> dict:
    """Build a config dict for the HTML report from perf_params."""
    cfg = {
        "Agent": perf_params.get("agent_key", ""),
        "Endpoint": perf_params.get("endpoint", ""),
        "Assistant ID": perf_params.get("assistant_id", ""),
    }
    cfg.update(extra)
    return cfg


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Fallback queries used only when no dataset is available
DEFAULT_TEST_QUERIES: list[str] = [
    "How to request new Okta Service Account For Test Automation User?",
    "What are the security best practices for authentication?",
    "How does OAuth 2.0 work?",
    "What is MFA and how to enable it?",
    "How to configure SSO for my application?",
    "What are Okta policies and how to create them?",
    "How to troubleshoot login issues?",
    "What is SAML and how does it work with Okta?",
    "How to integrate Okta with AWS?",
    "What are Okta groups and how to manage them?",
]


@dataclass
class RequestResult:
    """Result of a single request with rampup-specific fields."""
    query_id: int
    query: str
    success: bool
    latency: float
    stage: int  # Which rampup stage this request belongs to
    concurrency: int  # Concurrency level at this stage
    response: str | None = None
    error: str | None = None

    @classmethod
    def from_base_result(cls, base_result, stage: int, concurrency: int):
        """Create RampUp RequestResult from base API RequestResult."""
        return cls(
            query_id=base_result.query_id,
            query=base_result.query,
            success=base_result.success,
            latency=base_result.latency,
            stage=stage,
            concurrency=concurrency,
            response=base_result.response,
            error=base_result.error,
        )


@dataclass
class StageResults:
    """Results for a single rampup stage."""
    stage: int
    concurrency: int
    requests: int
    successful: int
    failed: int
    total_time: float
    latencies: list[float] = field(default_factory=list)
    
    @property
    def success_rate(self) -> float:
        return (self.successful / self.requests * 100) if self.requests else 0
    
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
    def throughput(self) -> float:
        return self.requests / self.total_time if self.total_time > 0 else 0


@dataclass
class RampUpTestResults:
    """Aggregated results from rampup load test."""
    stages: list[StageResults] = field(default_factory=list)
    total_requests: int = 0
    successful: int = 0
    failed: int = 0
    total_time: float = 0.0
    all_results: list[RequestResult] = field(default_factory=list)
    
    @property
    def success_rate(self) -> float:
        return (self.successful / self.total_requests * 100) if self.total_requests else 0
    
    @property
    def all_latencies(self) -> list[float]:
        return [r.latency for r in self.all_results if r.success]
    
    @property
    def avg_latency(self) -> float:
        latencies = self.all_latencies
        return sum(latencies) / len(latencies) if latencies else 0
    
    @property
    def min_latency(self) -> float:
        latencies = self.all_latencies
        return min(latencies) if latencies else 0
    
    @property
    def max_latency(self) -> float:
        latencies = self.all_latencies
        return max(latencies) if latencies else 0
    
    @property
    def p95_latency(self) -> float:
        latencies = self.all_latencies
        if not latencies:
            return 0
        sorted_latencies = sorted(latencies)
        idx = int(len(sorted_latencies) * 0.95)
        return sorted_latencies[min(idx, len(sorted_latencies) - 1)]
    
    @property
    def throughput(self) -> float:
        return self.total_requests / self.total_time if self.total_time > 0 else 0


async def execute_rampup_request(
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    query: str,
    query_id: int,
    stage: int,
    concurrency: int,
) -> RequestResult:
    """Execute a single request with rampup-specific logging.

    Uses the unified execute_request and adds rampup metadata.
    """
    logger.info(f"[Stage {stage}][Query {query_id}] 📤 REQUEST (concurrency={concurrency})")
    logger.info(f"    Message: {query[:60]}...")

    # Use unified API request
    base_result = await execute_request(
        endpoint=endpoint,
        agent_id=agent_id,
        assistant_id=assistant_id,
        query=query,
        query_id=query_id,
    )

    # Convert to rampup RequestResult with stage info
    result = RequestResult.from_base_result(base_result, stage, concurrency)

    if result.success:
        logger.info(f"[Stage {stage}][Query {query_id}] ✓ SUCCESS ({result.latency:.2f}s)")
    else:
        logger.error(f"[Stage {stage}][Query {query_id}] ✗ FAILED ({result.latency:.2f}s)")

    return result


async def run_rampup_stage(
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    stage: int,
    concurrency: int,
    requests_per_stage: int,
    queries: list[str] | None = None,
) -> StageResults:
    """Run a single stage of the rampup test.

    Works with both v1 API and LangGraph SDK endpoints.
    """
    logger.info(f"\n{'='*60}")
    logger.info(f"📈 STAGE {stage}: Concurrency = {concurrency}")
    logger.info(f"   Requests: {requests_per_stage}")
    logger.info(f"{'='*60}")

    semaphore = asyncio.Semaphore(concurrency)

    async def bounded_request(query_id: int, query: str) -> RequestResult:
        async with semaphore:
            return await execute_rampup_request(
                endpoint=endpoint,
                agent_id=agent_id,
                assistant_id=assistant_id,
                query=query,
                query_id=query_id,
                stage=stage,
                concurrency=concurrency,
            )

    start_time = time.time()

    _queries = queries or DEFAULT_TEST_QUERIES
    tasks = [
        bounded_request(i + 1, _queries[i % len(_queries)])
        for i in range(requests_per_stage)
    ]

    results = await asyncio.gather(*tasks)
    total_time = time.time() - start_time
    
    # Aggregate stage results
    stage_results = StageResults(
        stage=stage,
        concurrency=concurrency,
        requests=len(results),
        successful=sum(1 for r in results if r.success),
        failed=sum(1 for r in results if not r.success),
        total_time=total_time,
        latencies=[r.latency for r in results if r.success],
    )
    
    logger.info(f"\n📊 Stage {stage} Results:")
    logger.info(f"   Success: {stage_results.successful}/{stage_results.requests} ({stage_results.success_rate:.1f}%)")
    logger.info(f"   Time: {stage_results.total_time:.2f}s")
    logger.info(f"   Avg Latency: {stage_results.avg_latency:.2f}s")
    logger.info(f"   Throughput: {stage_results.throughput:.2f} req/s")
    
    return stage_results, results


async def run_rampup_load_test(
    start_concurrency: int = 1,
    max_concurrency: int = 5,
    step: int = 1,
    requests_per_stage: int = 3,
    agent_id: str = "",
    endpoint: str = "",
    assistant_id: str = "react_agent",
    agent_key: str = "",
    queries: list[str] | None = None,
) -> RampUpTestResults:
    """
    Run a ramp-up load test that gradually increases concurrency.

    Works with both v1 API (external_cs) and LangGraph SDK (ask_bt) endpoints.

    Args:
        start_concurrency: Starting number of concurrent requests
        max_concurrency: Maximum concurrent requests to reach
        step: Increase in concurrency per stage
        requests_per_stage: Number of requests to send at each concurrency level
        agent_id: Agent ID for the bot
        endpoint: API endpoint URL
        assistant_id: Assistant ID
        agent_key: Bot name/key
        queries: Custom list of queries
    """
    results = RampUpTestResults()

    logger.info("=" * 60)
    logger.info("🚀 Starting Ramp-Up Load Test")
    logger.info(f"   Endpoint: {endpoint[:60]}...")
    logger.info(f"   Agent Key: {agent_key}")
    logger.info(f"   Agent ID: {agent_id}")
    logger.info(f"   Start Concurrency: {start_concurrency}")
    logger.info(f"   Max Concurrency: {max_concurrency}")
    logger.info(f"   Step: {step}")
    logger.info(f"   Requests per Stage: {requests_per_stage}")
    logger.info("=" * 60)
    
    overall_start = time.time()
    stage = 1

    for concurrency in range(start_concurrency, max_concurrency + 1, step):
        stage_results, stage_request_results = await run_rampup_stage(
            endpoint=endpoint,
            agent_id=agent_id,
            assistant_id=assistant_id,
            stage=stage,
            concurrency=concurrency,
            requests_per_stage=requests_per_stage,
            queries=queries,
        )
        
        results.stages.append(stage_results)
        results.all_results.extend(stage_request_results)
        results.total_requests += stage_results.requests
        results.successful += stage_results.successful
        results.failed += stage_results.failed
        
        stage += 1
        
        # Small delay between stages
        if concurrency < max_concurrency:
            logger.info(f"\n⏳ Waiting 2s before next stage...")
            await asyncio.sleep(2)
    
    results.total_time = time.time() - overall_start
    
    # Print final summary
    logger.info("\n" + "=" * 60)
    logger.info("📊 RAMP-UP TEST FINAL RESULTS")
    logger.info("=" * 60)
    logger.info(f"Total Stages:      {len(results.stages)}")
    logger.info(f"Total Requests:    {results.total_requests}")
    logger.info(f"Successful:        {results.successful} ({results.success_rate:.1f}%)")
    logger.info(f"Failed:            {results.failed}")
    logger.info(f"Total Time:        {results.total_time:.2f}s")
    logger.info(f"Overall Throughput: {results.throughput:.2f} req/s")
    logger.info("")
    logger.info("Latency Metrics (all successful requests):")
    logger.info(f"  Min:    {results.min_latency:.2f}s")
    logger.info(f"  Max:    {results.max_latency:.2f}s")
    logger.info(f"  Avg:    {results.avg_latency:.2f}s")
    logger.info(f"  P95:    {results.p95_latency:.2f}s")
    logger.info("")
    logger.info("Per-Stage Summary:")
    for stage in results.stages:
        logger.info(f"  Stage {stage.stage} (C={stage.concurrency}): "
                   f"{stage.successful}/{stage.requests} success, "
                   f"avg={stage.avg_latency:.2f}s, "
                   f"throughput={stage.throughput:.2f} req/s")
    logger.info("=" * 60)
    
    return results


# =============================================================================
# PYTEST TEST CASES
# =============================================================================

@pytest.mark.asyncio
async def test_rampup_1_to_3(request, perf_params):
    """Ramp-up test from 1 to 3 concurrent requests."""
    results = await run_rampup_load_test(
        start_concurrency=1,
        max_concurrency=3,
        step=1,
        requests_per_stage=2,
        **perf_params,
    )
    
    # Generate pretty HTML report and embed in pytest-html
    if pytest_html_extras and hasattr(request.node, 'user_properties'):
        html_report = generate_rampup_html_report(results, "Ramp-Up Test (1\u21923 Concurrent)", build_test_config(perf_params, Start="1", Max="3", Step="1"))
        request.node.user_properties.append(("html", html_report))

    test_config = build_test_config(perf_params, Start="1", Max="3", Step="1")
    publish_named_json_report(
        "rampup_1_to_3_report.json",
        generate_rampup_json_report(results, "Ramp-Up Test (1\u21923 Concurrent)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate {results.success_rate}% is below 80%"
    assert results.total_requests > 0, "No requests were made"


@pytest.mark.asyncio
async def test_rampup_1_to_5(request, perf_params):
    """Ramp-up test from 1 to 5 concurrent requests."""
    results = await run_rampup_load_test(
        start_concurrency=1,
        max_concurrency=5,
        step=1,
        requests_per_stage=2,
        **perf_params,
    )
    
    # Generate pretty HTML report and embed in pytest-html
    if pytest_html_extras and hasattr(request.node, 'user_properties'):
        html_report = generate_rampup_html_report(results, "Ramp-Up Test (1\u21925 Concurrent)", build_test_config(perf_params, Start="1", Max="5", Step="1"))
        request.node.user_properties.append(("html", html_report))

    test_config = build_test_config(perf_params, Start="1", Max="5", Step="1")
    publish_named_json_report(
        "rampup_1_to_5_report.json",
        generate_rampup_json_report(results, "Ramp-Up Test (1\u21925 Concurrent)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate {results.success_rate}% is below 80%"
    assert results.total_requests > 0, "No requests were made"


@pytest.mark.asyncio
async def test_rampup_2_to_6_step2(request, perf_params):
    """Ramp-up test from 2 to 6 concurrent requests, step 2."""
    results = await run_rampup_load_test(
        start_concurrency=2,
        max_concurrency=6,
        step=2,
        requests_per_stage=3,
        **perf_params,
    )
    
    # Generate pretty HTML report and embed in pytest-html
    if pytest_html_extras and hasattr(request.node, 'user_properties'):
        html_report = generate_rampup_html_report(results, "Ramp-Up Test (2\u21926 Concurrent, Step=2)", build_test_config(perf_params, Start="2", Max="6", Step="2"))
        request.node.user_properties.append(("html", html_report))

    test_config = build_test_config(perf_params, Start="2", Max="6", Step="2")
    publish_named_json_report(
        "rampup_2_to_6_step2_report.json",
        generate_rampup_json_report(results, "Ramp-Up Test (2\u21926 Concurrent, Step=2)", test_config),
        category="load-tests",
    )

    assert results.success_rate >= 80, f"Success rate {results.success_rate}% is below 80%"
    assert results.total_requests > 0, "No requests were made"


if __name__ == "__main__":
    import argparse
    from tdi_ai_testing.openevals.tests.conftest import build_bot_config, load_bot_dataset

    parser = argparse.ArgumentParser(description="Ramp-Up Load Test for Deployed Endpoint")
    parser.add_argument("--bot", "-b", type=str, default="test_agent", help="Bot name from agents_config.json")
    parser.add_argument("--env", "-e", type=str, default="dev", help="Environment (dev/uat/prod)")
    parser.add_argument("--start", type=int, default=1, help="Start concurrency")
    parser.add_argument("--max", type=int, default=3, help="Max concurrency")
    parser.add_argument("--step", type=int, default=1, help="Concurrency step")
    parser.add_argument("--per-stage", type=int, default=2, help="Requests per stage")
    args = parser.parse_args()

    cfg = build_bot_config(args.bot, args.env)
    try:
        rows = load_bot_dataset(args.bot, "golden")
        _cli_queries = [r["question"] for r in rows if "question" in r] or None
    except (FileNotFoundError, KeyError):
        _cli_queries = None

    asyncio.run(run_rampup_load_test(
        start_concurrency=args.start,
        max_concurrency=args.max,
        step=args.step,
        requests_per_stage=args.per_stage,
        agent_id=cfg.agent_id,
        endpoint=cfg.get_endpoint(),
        assistant_id=cfg.assistant_id,
        agent_key=cfg.bot_name,
        queries=_cli_queries,
    ))
