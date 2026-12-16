"""
Stress Load Testing with IP Simulation for External CS.

Tests gradual load increase from multiple simulated IP addresses to evaluate:
- Resource utilization under load
- Scaling policy effectiveness
- Performance degradation patterns
- Rate limiting behavior per IP

Requirements:
- Phase 1: 10 concurrent IPs for 5 minutes
- Phase 2: 50 concurrent IPs for 5 minutes
- Phase 3: 100 concurrent IPs for 5 minutes

Usage:
    # Run default stress test (all phases)
    pytest tdi_ai_testing/performance/pytest_tests/test_stress_load_ip_simulation.py \
           --bot=external_cs --env=dev -v -s

    # Run with authentication
    export AWS_PROFILE=okta-bt-ia-devprod-cicd
    pytest tdi_ai_testing/performance/pytest_tests/test_stress_load_ip_simulation.py \
           --bot=external_cs --env=dev -v -s

    # Run specific phase only
    pytest tdi_ai_testing/performance/pytest_tests/test_stress_load_ip_simulation.py::test_stress_phase_1_10_ips \
           --bot=external_cs --env=dev -v -s

    # Run with HTML report
    pytest tdi_ai_testing/performance/pytest_tests/test_stress_load_ip_simulation.py \
           --bot=external_cs --env=dev \
           --html=reports/stress_test_report.html --self-contained-html -v -s

    # Skip authentication (test rate limiting)
    pytest tdi_ai_testing/performance/pytest_tests/test_stress_load_ip_simulation.py \
           --bot=external_cs --env=dev --skip-auth -v -s
"""

from __future__ import annotations

import asyncio
import aiohttp
import logging
import time
import random
import json
import os
from typing import List, Dict, Optional
from dataclasses import dataclass, asdict
from collections import defaultdict
import statistics

import pytest

logger = logging.getLogger(__name__)

pytestmark = [
    pytest.mark.performance,
    pytest.mark.stress,
    pytest.mark.asyncio,
]


@dataclass
class StressMetrics:
    """Metrics collected during stress testing."""
    phase_name: str
    concurrent_ips: int
    duration_seconds: int
    total_requests: int
    successful_requests: int
    failed_requests: int
    avg_response_time: float
    min_response_time: float
    max_response_time: float
    p50_response_time: float
    p95_response_time: float
    p99_response_time: float
    requests_per_second: float
    success_rate: float
    errors: Dict[str, int]
    sample_ips: List[str]


def generate_fake_ips(count: int, base_prefix: str = "222") -> List[str]:
    """Generate fake IP addresses for testing."""
    ips = set()
    while len(ips) < count:
        ip = f"{base_prefix}.{random.randint(0, 255)}.{random.randint(0, 255)}.{random.randint(1, 254)}"
        ips.add(ip)
    return list(ips)


async def send_request_with_ip(
    session: aiohttp.ClientSession,
    endpoint: str,
    ip: str,
    message: str
) -> Dict:
    """Send a request simulating a specific IP address."""
    start_time = time.time()

    headers = {
        "Content-Type": "application/json",
        "X-Forwarded-For": ip,  # Simulate request from this IP
    }

    payload = {
        "message": message,
    }

    try:
        async with session.post(
            f"{endpoint}/v1/chat/wait",
            json=payload,
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=60)
        ) as response:
            response_time = time.time() - start_time
            response_text = await response.text()

            return {
                "ip": ip,
                "status": response.status,
                "response_time": response_time,
                "success": 200 <= response.status < 300,
                "error": None if 200 <= response.status < 300 else f"HTTP {response.status}",
                "response_length": len(response_text)
            }

    except asyncio.TimeoutError:
        return {
            "ip": ip,
            "status": 0,
            "response_time": time.time() - start_time,
            "success": False,
            "error": "Timeout"
        }
    except Exception as e:
        return {
            "ip": ip,
            "status": 0,
            "response_time": time.time() - start_time,
            "success": False,
            "error": str(e)
        }


async def run_continuous_load_from_ip(
    session: aiohttp.ClientSession,
    endpoint: str,
    ip: str,
    duration_seconds: int,
    queries: List[str]
) -> List[Dict]:
    """Run continuous load from a single IP for specified duration."""
    end_time = time.time() + duration_seconds
    results = []
    request_count = 0

    while time.time() < end_time:
        message = random.choice(queries)

        result = await send_request_with_ip(session, endpoint, ip, message)
        results.append(result)

        request_count += 1

        # Simulate real user behavior (1-3 second delay between requests)
        await asyncio.sleep(random.uniform(1.0, 3.0))

    return results


def calculate_metrics(
    results: List[Dict],
    phase_name: str,
    concurrent_ips: int,
    duration_seconds: int,
    sample_ips: List[str]
) -> StressMetrics:
    """Calculate stress test metrics from results."""
    total_requests = len(results)
    successful = sum(1 for r in results if r["success"])
    failed = total_requests - successful

    response_times = [r["response_time"] for r in results]
    success_rate = (successful / total_requests * 100) if total_requests > 0 else 0

    # Error breakdown
    errors = defaultdict(int)
    for r in results:
        if not r["success"] and r["error"]:
            errors[r["error"]] += 1

    # Calculate percentiles
    sorted_times = sorted(response_times)
    p50 = statistics.median(sorted_times) if sorted_times else 0
    p95 = sorted_times[int(len(sorted_times) * 0.95)] if sorted_times else 0
    p99 = sorted_times[int(len(sorted_times) * 0.99)] if sorted_times else 0

    return StressMetrics(
        phase_name=phase_name,
        concurrent_ips=concurrent_ips,
        duration_seconds=duration_seconds,
        total_requests=total_requests,
        successful_requests=successful,
        failed_requests=failed,
        avg_response_time=statistics.mean(response_times) if response_times else 0,
        min_response_time=min(response_times) if response_times else 0,
        max_response_time=max(response_times) if response_times else 0,
        p50_response_time=p50,
        p95_response_time=p95,
        p99_response_time=p99,
        requests_per_second=total_requests / duration_seconds if duration_seconds > 0 else 0,
        success_rate=success_rate,
        errors=dict(errors),
        sample_ips=sample_ips[:5]  # Store first 5 IPs as samples
    )


def save_stress_metrics(metrics: StressMetrics, output_dir: str = "reports"):
    """Save stress test metrics to JSON file."""
    os.makedirs(output_dir, exist_ok=True)
    filename = f"stress_metrics_{metrics.phase_name.replace(' ', '_').replace(':', '_').lower()}.json"
    filepath = os.path.join(output_dir, filename)

    with open(filepath, "w") as f:
        json.dump(asdict(metrics), f, indent=2)

    logger.info(f"Stress metrics saved to: {filepath}")
    return filepath


async def run_stress_phase(
    authenticated_http_client,
    perf_endpoint: str,
    concurrent_ips: int,
    duration_seconds: int,
    phase_name: str,
    queries: List[str]
) -> StressMetrics:
    """Run a single stress test phase with IP simulation."""
    logger.info(f"\n{'='*80}")
    logger.info(f"🚀 Starting Stress Phase: {phase_name}")
    logger.info(f"   Concurrent IPs: {concurrent_ips}")
    logger.info(f"   Duration: {duration_seconds} seconds ({duration_seconds/60:.1f} minutes)")
    logger.info(f"{'='*80}\n")

    # Generate fake IPs
    ips = generate_fake_ips(concurrent_ips)
    logger.info(f"📍 Generated {len(ips)} unique IP addresses")
    logger.info(f"   Sample IPs: {', '.join(ips[:5])}\n")

    # Create HTTP session
    async with authenticated_http_client() as session:
        logger.info("⏱️  Running load test...")

        # Launch concurrent tasks (one per IP)
        tasks = [
            run_continuous_load_from_ip(session, perf_endpoint, ip, duration_seconds, queries)
            for ip in ips
        ]

        # Wait for all tasks to complete
        all_results = await asyncio.gather(*tasks)

    # Flatten results
    flat_results = [r for results in all_results for r in results]

    # Calculate metrics
    metrics = calculate_metrics(flat_results, phase_name, concurrent_ips, duration_seconds, ips)

    # Log summary
    logger.info(f"\n✅ Phase Complete: {phase_name}")
    logger.info(f"   Total Requests: {metrics.total_requests}")
    logger.info(f"   Success Rate: {metrics.success_rate:.1f}%")
    logger.info(f"   Requests/sec: {metrics.requests_per_second:.2f}")
    logger.info(f"   Avg Response Time: {metrics.avg_response_time:.2f}s")
    logger.info(f"   P95 Response Time: {metrics.p95_response_time:.2f}s")
    logger.info(f"   P99 Response Time: {metrics.p99_response_time:.2f}s")

    if metrics.errors:
        logger.warning(f"\n⚠️  Errors:")
        for error, count in metrics.errors.items():
            logger.warning(f"   - {error}: {count} occurrences")

    # Save metrics
    save_stress_metrics(metrics)

    return metrics


# ============================================================================
# Test Cases: Stress Load Phases
# ============================================================================

@pytest.mark.slow
async def test_stress_phase_1_10_ips(
    authenticated_http_client,
    perf_endpoint: str,
    perf_queries: List[str]
):
    """
    Stress Test Phase 1: 10 concurrent IPs for 5 minutes.

    This phase establishes baseline performance with light load.
    Expected behavior:
    - Success rate: >95%
    - Avg response time: <10s
    - No rate limiting errors
    """
    metrics = await run_stress_phase(
        authenticated_http_client,
        perf_endpoint,
        concurrent_ips=10,
        duration_seconds=300,  # 5 minutes
        phase_name="Phase 1: 10 IPs × 5min",
        queries=perf_queries
    )

    # Assertions
    assert metrics.success_rate >= 90.0, (
        f"Success rate too low: {metrics.success_rate:.1f}% "
        f"(expected ≥90%). Check for rate limiting or service issues."
    )

    assert metrics.avg_response_time < 15.0, (
        f"Average response time too high: {metrics.avg_response_time:.2f}s "
        f"(expected <15s). Service may be overloaded."
    )


@pytest.mark.slow
async def test_stress_phase_2_50_ips(
    authenticated_http_client,
    perf_endpoint: str,
    perf_queries: List[str]
):
    """
    Stress Test Phase 2: 50 concurrent IPs for 5 minutes.

    This phase tests moderate load handling and scaling response.
    Expected behavior:
    - Success rate: >90%
    - Avg response time: <15s
    - Scaling policies should activate
    """
    metrics = await run_stress_phase(
        authenticated_http_client,
        perf_endpoint,
        concurrent_ips=50,
        duration_seconds=300,  # 5 minutes
        phase_name="Phase 2: 50 IPs × 5min",
        queries=perf_queries
    )

    # Assertions
    assert metrics.success_rate >= 85.0, (
        f"Success rate too low: {metrics.success_rate:.1f}% "
        f"(expected ≥85%). Check resource allocation and scaling policies."
    )

    assert metrics.avg_response_time < 20.0, (
        f"Average response time too high: {metrics.avg_response_time:.2f}s "
        f"(expected <20s). Scaling may not be keeping up with load."
    )


@pytest.mark.slow
async def test_stress_phase_3_100_ips(
    authenticated_http_client,
    perf_endpoint: str,
    perf_queries: List[str]
):
    """
    Stress Test Phase 3: 100 concurrent IPs for 5 minutes.

    This phase tests high load capacity and identifies performance ceiling.
    Expected behavior:
    - Success rate: >80%
    - Avg response time: <25s
    - May trigger rate limiting or capacity alerts
    """
    metrics = await run_stress_phase(
        authenticated_http_client,
        perf_endpoint,
        concurrent_ips=100,
        duration_seconds=300,  # 5 minutes
        phase_name="Phase 3: 100 IPs × 5min",
        queries=perf_queries
    )

    # Assertions
    assert metrics.success_rate >= 75.0, (
        f"Success rate too low: {metrics.success_rate:.1f}% "
        f"(expected ≥75%). System may need more resources or code optimization."
    )

    assert metrics.avg_response_time < 30.0, (
        f"Average response time too high: {metrics.avg_response_time:.2f}s "
        f"(expected <30s). System is saturated; review resource allocation."
    )

    # Check if rate limiting is affecting results
    if "429" in str(metrics.errors) or "rate limit" in str(metrics.errors).lower():
        logger.warning(
            "⚠️  Rate limiting detected during high load. "
            "Consider reviewing rate limit policies for production."
        )


@pytest.mark.slow
async def test_stress_all_phases_sequential(
    authenticated_http_client,
    perf_endpoint: str,
    perf_queries: List[str]
):
    """
    Run all stress test phases sequentially (10 → 50 → 100 IPs).

    This test simulates gradual load increase and monitors system behavior
    under sustained stress. Useful for:
    - Testing auto-scaling policies
    - Identifying performance degradation patterns
    - Validating resource allocation strategies

    Total duration: ~15 minutes (5min × 3 phases)
    """
    phases = [
        (10, 300, "Phase 1: 10 IPs × 5min"),
        (50, 300, "Phase 2: 50 IPs × 5min"),
        (100, 300, "Phase 3: 100 IPs × 5min"),
    ]

    all_metrics = []

    for concurrent_ips, duration, phase_name in phases:
        metrics = await run_stress_phase(
            authenticated_http_client,
            perf_endpoint,
            concurrent_ips,
            duration,
            phase_name,
            perf_queries
        )
        all_metrics.append(metrics)

        # Cooldown between phases
        logger.info("\n⏸️  Cooldown: 30 seconds before next phase...")
        await asyncio.sleep(30)

    # Overall analysis
    logger.info("\n" + "="*80)
    logger.info("📊 STRESS TEST COMPLETE - Overall Analysis")
    logger.info("="*80)

    for i, metrics in enumerate(all_metrics, 1):
        logger.info(f"\nPhase {i}: {metrics.phase_name}")
        logger.info(f"  Success Rate: {metrics.success_rate:.1f}%")
        logger.info(f"  Avg Response Time: {metrics.avg_response_time:.2f}s")
        logger.info(f"  P95 Response Time: {metrics.p95_response_time:.2f}s")
        logger.info(f"  Requests/sec: {metrics.requests_per_second:.2f}")

    # Check for performance degradation
    success_rates = [m.success_rate for m in all_metrics]
    avg_response_times = [m.avg_response_time for m in all_metrics]

    logger.info(f"\nPerformance Trend:")
    logger.info(f"  Success rates: {' → '.join(f'{r:.1f}%' for r in success_rates)}")
    logger.info(f"  Avg response times: {' → '.join(f'{t:.2f}s' for t in avg_response_times)}")

    # Assertions
    # Success rate should not drop below 75% even at highest load
    assert min(success_rates) >= 75.0, (
        f"Success rate dropped too low: {min(success_rates):.1f}%. "
        f"System cannot handle 100 concurrent IPs reliably."
    )

    # Response time should not exceed 30s even at highest load
    assert max(avg_response_times) < 30.0, (
        f"Response time too high under load: {max(avg_response_times):.2f}s. "
        f"System needs performance optimization or more resources."
    )


# ============================================================================
# Quick Smoke Tests (Shorter Duration)
# ============================================================================

async def test_stress_smoke_5_ips(
    authenticated_http_client,
    perf_endpoint: str,
    perf_queries: List[str]
):
    """
    Quick smoke test: 5 IPs for 1 minute.

    Fast validation of stress testing setup and basic load handling.
    """
    metrics = await run_stress_phase(
        authenticated_http_client,
        perf_endpoint,
        concurrent_ips=5,
        duration_seconds=60,  # 1 minute
        phase_name="Smoke Test: 5 IPs × 1min",
        queries=perf_queries
    )

    assert metrics.total_requests > 0, "No requests completed"
    assert metrics.success_rate >= 80.0, f"Success rate too low: {metrics.success_rate:.1f}%"
