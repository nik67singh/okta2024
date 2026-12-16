"""
Load Testing with Authentication via Pytest Fixture.

This test uses the same authenticated_http_client fixture as security tests
to avoid AWS permissions issues.

Usage:
    pytest tdi_ai_testing/performance/test_load_testing_authenticated.py \
        --bot=external_cs --env=dev -v -s
"""

import pytest
import asyncio
import aiohttp
from datetime import datetime, timezone
import random
import json
from pathlib import Path
from typing import List, Dict, Any
from dataclasses import dataclass, asdict
import time

pytestmark = [
    pytest.mark.performance,
    pytest.mark.cs_external
]


@dataclass
class RequestMetrics:
    """Metrics for a single request."""
    timestamp: float
    ip_address: str
    query: str
    status_code: int
    latency_ms: float
    success: bool
    error_type: str = ""


@dataclass
class PhaseMetrics:
    """Aggregated metrics for a test phase."""
    phase_name: str
    concurrent_ips: int
    duration_seconds: int
    total_requests: int
    successful_requests: int
    failed_requests: int
    success_rate: float
    requests_per_second: float
    avg_latency_ms: float
    p50_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    errors_by_type: Dict[str, int]


class IPGenerator:
    """Generate unique fake IP addresses for testing."""

    def __init__(self, base_prefix: str = "222"):
        self.base_prefix = base_prefix
        self.used_ips = set()

    def generate(self, count: int) -> List[str]:
        """Generate unique fake IP addresses."""
        ips = []
        while len(ips) < count:
            ip = f"{self.base_prefix}.{random.randint(0, 255)}.{random.randint(0, 255)}.{random.randint(1, 254)}"
            if ip not in self.used_ips:
                self.used_ips.add(ip)
                ips.append(ip)
        return ips


class LoadTester:
    """Load tester using authenticated session."""

    def __init__(
        self,
        endpoint: str,
        queries: List[str] = None
    ):
        self.endpoint = endpoint
        self.queries = queries or self._default_queries()
        self.ip_generator = IPGenerator()
        self.all_metrics: List[RequestMetrics] = []

    def _default_queries(self) -> List[str]:
        """Default test queries."""
        return [
            "How do I reset my Okta password?",
            "What is MFA and how do I enable it?",
            "How do I set up SSO for my application?",
            "What are Okta groups and how do I manage them?",
            "How do I troubleshoot login issues?",
            "What is SAML and how does it work?",
            "How do I integrate Okta with AWS?",
            "What are the security best practices?",
            "How do I create a new Okta service account?",
            "What is OAuth 2.0 and how do I configure it?",
        ]

    async def _send_request(
        self,
        session: aiohttp.ClientSession,
        ip_address: str,
        query: str
    ) -> RequestMetrics:
        """Send single request and record metrics."""
        start_time = time.time()

        headers = {
            "X-Forwarded-For": ip_address,
            "X-Real-IP": ip_address
        }

        try:
            async with session.post(
                f"{self.endpoint}/v1/chat/wait",
                json={"message": query},
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=60)
            ) as resp:
                latency_ms = (time.time() - start_time) * 1000

                return RequestMetrics(
                    timestamp=start_time,
                    ip_address=ip_address,
                    query=query,
                    status_code=resp.status,
                    latency_ms=latency_ms,
                    success=(200 <= resp.status < 300),
                    error_type="" if 200 <= resp.status < 300 else f"HTTP {resp.status}"
                )

        except asyncio.TimeoutError:
            latency_ms = (time.time() - start_time) * 1000
            return RequestMetrics(
                timestamp=start_time,
                ip_address=ip_address,
                query=query,
                status_code=0,
                latency_ms=latency_ms,
                success=False,
                error_type="Timeout"
            )

        except Exception as e:
            latency_ms = (time.time() - start_time) * 1000
            return RequestMetrics(
                timestamp=start_time,
                ip_address=ip_address,
                query=query,
                status_code=0,
                latency_ms=latency_ms,
                success=False,
                error_type=str(type(e).__name__)
            )

    async def _ip_worker(
        self,
        session: aiohttp.ClientSession,
        ip_address: str,
        end_time: float
    ):
        """Worker that sends requests from a single IP until time expires."""
        request_count = 0

        while time.time() < end_time:
            query = random.choice(self.queries)
            metrics = await self._send_request(session, ip_address, query)
            self.all_metrics.append(metrics)
            request_count += 1

            # Small delay between requests from same IP
            await asyncio.sleep(random.uniform(2, 5))

        return request_count

    async def run_phase(
        self,
        session: aiohttp.ClientSession,
        concurrent_ips: int,
        duration_seconds: int,
        phase_name: str
    ) -> PhaseMetrics:
        """Run a single test phase."""
        print(f"\n{'=' * 80}")
        print(f"🚀 Starting Phase: {phase_name}")
        print(f"   Concurrent IPs: {concurrent_ips}")
        print(f"   Duration: {duration_seconds} seconds ({duration_seconds/60:.1f} minutes)")
        print(f"{'=' * 80}\n")

        # Generate IPs
        ips = self.ip_generator.generate(concurrent_ips)
        print(f"📍 Generated {len(ips)} unique IP addresses")
        print(f"   Sample IPs: {', '.join(ips[:5])}...\n")

        # Track phase start
        phase_start_idx = len(self.all_metrics)
        start_time = time.time()
        end_time = start_time + duration_seconds

        # Launch IP workers
        tasks = [
            self._ip_worker(session, ip, end_time)
            for ip in ips
        ]

        print(f"⏳ Running for {duration_seconds}s...")
        await asyncio.gather(*tasks)

        # Calculate metrics for this phase
        phase_metrics = self.all_metrics[phase_start_idx:]
        duration = time.time() - start_time

        total = len(phase_metrics)
        successful = sum(1 for m in phase_metrics if m.success)
        failed = total - successful

        latencies = [m.latency_ms for m in phase_metrics]
        latencies.sort()

        errors_by_type = {}
        for m in phase_metrics:
            if not m.success and m.error_type:
                errors_by_type[m.error_type] = errors_by_type.get(m.error_type, 0) + 1

        result = PhaseMetrics(
            phase_name=phase_name,
            concurrent_ips=concurrent_ips,
            duration_seconds=int(duration),
            total_requests=total,
            successful_requests=successful,
            failed_requests=failed,
            success_rate=successful / total if total > 0 else 0,
            requests_per_second=total / duration if duration > 0 else 0,
            avg_latency_ms=sum(latencies) / len(latencies) if latencies else 0,
            p50_latency_ms=latencies[int(len(latencies) * 0.50)] if latencies else 0,
            p95_latency_ms=latencies[int(len(latencies) * 0.95)] if latencies else 0,
            p99_latency_ms=latencies[int(len(latencies) * 0.99)] if latencies else 0,
            errors_by_type=errors_by_type
        )

        print(f"\n✅ Phase Complete")
        print(f"   Total requests: {total}")
        print(f"   Success rate: {result.success_rate * 100:.1f}%")
        print(f"   RPS: {result.requests_per_second:.2f}")
        print(f"   Avg latency: {result.avg_latency_ms:.1f}ms")
        print(f"   P95 latency: {result.p95_latency_ms:.1f}ms")

        if errors_by_type:
            print(f"\n   Errors:")
            for error_type, count in sorted(errors_by_type.items(), key=lambda x: -x[1]):
                pct = (count / total) * 100
                print(f"      {error_type}: {count} ({pct:.1f}%)")

        return result


@pytest.mark.asyncio
async def test_load_testing_with_auth(
    integration_params,
    authenticated_http_client
):
    """
    Test: Load testing with authenticated session.

    Phases:
    - Phase 1: 10 concurrent IPs for 5 minutes
    - Phase 2: 50 concurrent IPs for 5 minutes
    """
    print(f"\n{'=' * 80}")
    print(f"🔥 LOAD TEST - AUTHENTICATED")
    print(f"{'=' * 80}")

    test_start = datetime.now(timezone.utc)
    test_run_id = f"load-test-{test_start.strftime('%Y%m%d-%H%M%S')}"

    endpoint = integration_params['endpoint']
    print(f"Endpoint: {endpoint}")
    print(f"Test ID: {test_run_id}")

    # Define phases
    phases = [
        (10, 300, "Phase 1: 10 IPs × 5min"),
        (50, 300, "Phase 2: 50 IPs × 5min"),
    ]

    print(f"Total Phases: {len(phases)}")
    print(f"Estimated Duration: {sum(p[1] for p in phases) / 60:.1f} minutes")
    print(f"{'=' * 80}\n")

    tester = LoadTester(endpoint=endpoint)
    phase_results = []

    async with authenticated_http_client() as session:
        for concurrent_ips, duration, phase_name in phases:
            result = await tester.run_phase(
                session,
                concurrent_ips,
                duration,
                phase_name
            )
            phase_results.append(result)

    # Generate summary
    print(f"\n{'=' * 80}")
    print(f"📊 LOAD TEST SUMMARY")
    print(f"{'=' * 80}\n")

    for result in phase_results:
        print(f"{result.phase_name}:")
        print(f"   RPS: {result.requests_per_second:.2f}")
        print(f"   Success: {result.success_rate * 100:.1f}%")
        print(f"   Latency: {result.avg_latency_ms:.1f}ms avg, {result.p95_latency_ms:.1f}ms p95")
        print()

    # Save detailed report
    report_dir = Path("reports/load_tests")
    report_dir.mkdir(parents=True, exist_ok=True)

    report_data = {
        'test_run_id': test_run_id,
        'timestamp': test_start.isoformat(),
        'endpoint': endpoint,
        'phases': [asdict(r) for r in phase_results],
        'all_metrics': [asdict(m) for m in tester.all_metrics]
    }

    json_file = report_dir / f"{test_run_id}.json"
    with open(json_file, 'w') as f:
        json.dump(report_data, f, indent=2)

    print(f"📄 Report saved: {json_file}")

    # Generate RPS vs Latency chart data
    chart_data = []
    for result in phase_results:
        chart_data.append({
            'rps': result.requests_per_second,
            'avg_latency': result.avg_latency_ms,
            'p50_latency': result.p50_latency_ms,
            'p95_latency': result.p95_latency_ms,
            'p99_latency': result.p99_latency_ms,
            'success_rate': result.success_rate,
            'concurrent_ips': result.concurrent_ips
        })

    chart_file = report_dir / f"{test_run_id}_rps_latency.json"
    with open(chart_file, 'w') as f:
        json.dump(chart_data, f, indent=2)

    print(f"📊 Chart data saved: {chart_file}")
    print(f"\n✅ Load test complete!")
