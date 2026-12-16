"""
Stress Testing Framework for External CS with IP Simulation.

This script simulates multiple concurrent users from different IP addresses,
gradually increases load, monitors resource utilization, and collects metrics.

Requirements from Dev Team:
- Run 10 chats from different IPs for 5 mins
- Increase load to 50 different IPs
- Then increase to 100 IPs
- Monitor resource utilization and collect data points

Usage:
    # Run with default phases (10 → 50 → 100 IPs)
    python tdi_ai_testing/performance/stress_test_external_cs.py

    # Run with custom phases
    python tdi_ai_testing/performance/stress_test_external_cs.py --phases "5:2,10:3,20:5"

    # Run with authentication
    export AWS_PROFILE=okta-bt-ia-devprod-cicd
    python tdi_ai_testing/performance/stress_test_external_cs.py --auth

    # Run specific phase only
    python tdi_ai_testing/performance/stress_test_external_cs.py --phases "100:5"

Output:
    - Console progress with real-time metrics
    - JSON metrics file: reports/stress_test_metrics_{timestamp}.json
    - HTML report: reports/stress_test_report_{timestamp}.html
    - CSV data points: reports/stress_test_data_{timestamp}.csv
"""

import asyncio
import aiohttp
import time
import random
import argparse
import json
import os
import sys
from datetime import datetime
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, asdict
from collections import defaultdict
import statistics

# Add project root to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))


@dataclass
class RequestMetrics:
    """Metrics for a single request."""
    ip: str
    status_code: int
    response_time: float
    success: bool
    error: Optional[str] = None
    timestamp: float = 0
    message: str = ""
    response_length: int = 0


@dataclass
class PhaseMetrics:
    """Metrics for a load testing phase."""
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
    start_time: str
    end_time: str


class IPGenerator:
    """Generate fake IP addresses for testing."""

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


class ExternalCSStressTester:
    """Stress tester for External CS with IP simulation."""

    def __init__(
        self,
        endpoint: str,
        use_auth: bool = False,
        queries: Optional[List[str]] = None
    ):
        self.endpoint = endpoint
        self.use_auth = use_auth
        self.queries = queries or self._default_queries()
        self.ip_generator = IPGenerator()
        self.all_metrics: List[RequestMetrics] = []
        self.phase_results: List[PhaseMetrics] = []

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

    async def _get_session(self) -> aiohttp.ClientSession:
        """Create HTTP session with authentication if needed."""
        if self.use_auth:
            from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper
            from tdi_ai_testing.auth import IdgwAuthHelper

            # Load secrets
            SecretManagerHelper.load_secrets_to_env()

            # Get pre-configured cookies
            session_cookie = os.getenv("EXTERNAL_CS_SESSION_COOKIE")
            ref_id = os.getenv("EXTERNAL_CS_REF_ID")

            if session_cookie and ref_id:
                # Use pre-configured session
                jar = aiohttp.CookieJar()
                jar.update_cookies({"sid": session_cookie})
                return aiohttp.ClientSession(cookie_jar=jar)
            else:
                # Try to authenticate
                helper = IdgwAuthHelper()
                auth_ctx = helper.get_auth_context()
                cookies = auth_ctx.get("cookies", {})

                jar = aiohttp.CookieJar()
                for name, value in cookies.items():
                    jar.update_cookies({name: value})

                return aiohttp.ClientSession(cookie_jar=jar)
        else:
            # Unauthenticated session
            return aiohttp.ClientSession()

    async def _send_request(
        self,
        session: aiohttp.ClientSession,
        ip: str,
        message: str,
        request_id: int
    ) -> RequestMetrics:
        """Send a single request with fake IP."""
        start_time = time.time()
        timestamp = start_time

        headers = {
            "Content-Type": "application/json",
            "X-Forwarded-For": ip,  # Simulate request from this IP
        }

        payload = {
            "message": message,
        }

        try:
            async with session.post(
                f"{self.endpoint}/v1/chat/wait",
                json=payload,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=60)
            ) as response:
                response_time = time.time() - start_time
                response_text = await response.text()

                success = 200 <= response.status < 300
                error = None if success else f"HTTP {response.status}"

                return RequestMetrics(
                    ip=ip,
                    status_code=response.status,
                    response_time=response_time,
                    success=success,
                    error=error,
                    timestamp=timestamp,
                    message=message,
                    response_length=len(response_text)
                )

        except asyncio.TimeoutError:
            return RequestMetrics(
                ip=ip,
                status_code=0,
                response_time=time.time() - start_time,
                success=False,
                error="Timeout",
                timestamp=timestamp,
                message=message
            )
        except Exception as e:
            return RequestMetrics(
                ip=ip,
                status_code=0,
                response_time=time.time() - start_time,
                success=False,
                error=str(e),
                timestamp=timestamp,
                message=message
            )

    async def _run_ip_load(
        self,
        session: aiohttp.ClientSession,
        ip: str,
        duration_seconds: int,
        phase_metrics: List[RequestMetrics]
    ):
        """Run continuous load from a single IP for specified duration."""
        end_time = time.time() + duration_seconds
        request_id = 0

        while time.time() < end_time:
            message = random.choice(self.queries)
            metrics = await self._send_request(session, ip, message, request_id)
            phase_metrics.append(metrics)
            request_id += 1

            # Small delay between requests from same IP (simulate real user)
            await asyncio.sleep(random.uniform(0.5, 2.0))

    async def run_phase(
        self,
        concurrent_ips: int,
        duration_seconds: int,
        phase_name: str
    ) -> PhaseMetrics:
        """Run a single load testing phase."""
        print(f"\n{'='*80}")
        print(f"🚀 Starting Phase: {phase_name}")
        print(f"   Concurrent IPs: {concurrent_ips}")
        print(f"   Duration: {duration_seconds} seconds ({duration_seconds/60:.1f} minutes)")
        print(f"{'='*80}\n")

        # Generate IPs for this phase
        ips = self.ip_generator.generate(concurrent_ips)
        print(f"📍 Generated {len(ips)} unique IP addresses")
        print(f"   Sample IPs: {', '.join(ips[:5])}{'...' if len(ips) > 5 else ''}\n")

        # Create session
        session = await self._get_session()
        phase_metrics: List[RequestMetrics] = []

        start_time = datetime.now()
        start_timestamp = time.time()

        try:
            # Launch concurrent tasks (one per IP)
            tasks = [
                self._run_ip_load(session, ip, duration_seconds, phase_metrics)
                for ip in ips
            ]

            # Monitor progress
            print("⏱️  Running load test...")
            print(f"   Started at: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")

            # Wait for all tasks to complete
            await asyncio.gather(*tasks)

        finally:
            await session.close()

        end_time = datetime.now()
        end_timestamp = time.time()
        actual_duration = end_timestamp - start_timestamp

        # Calculate metrics
        total_requests = len(phase_metrics)
        successful = sum(1 for m in phase_metrics if m.success)
        failed = total_requests - successful

        response_times = [m.response_time for m in phase_metrics]
        success_rate = (successful / total_requests * 100) if total_requests > 0 else 0
        rps = total_requests / actual_duration if actual_duration > 0 else 0

        # Error breakdown
        errors = defaultdict(int)
        for m in phase_metrics:
            if not m.success and m.error:
                errors[m.error] += 1

        # Calculate percentiles
        sorted_times = sorted(response_times)
        p50 = statistics.median(sorted_times) if sorted_times else 0
        p95 = sorted_times[int(len(sorted_times) * 0.95)] if sorted_times else 0
        p99 = sorted_times[int(len(sorted_times) * 0.99)] if sorted_times else 0

        phase_result = PhaseMetrics(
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
            requests_per_second=rps,
            success_rate=success_rate,
            errors=dict(errors),
            start_time=start_time.isoformat(),
            end_time=end_time.isoformat()
        )

        # Store metrics
        self.all_metrics.extend(phase_metrics)
        self.phase_results.append(phase_result)

        # Print summary
        print(f"\n✅ Phase Complete: {phase_name}")
        print(f"   Duration: {actual_duration:.1f}s")
        print(f"   Total Requests: {total_requests}")
        print(f"   Success Rate: {success_rate:.1f}%")
        print(f"   Requests/sec: {rps:.2f}")
        print(f"   Avg Response Time: {phase_result.avg_response_time:.2f}s")
        print(f"   P95 Response Time: {p95:.2f}s")
        print(f"   P99 Response Time: {p99:.2f}s")

        if errors:
            print(f"\n⚠️  Errors:")
            for error, count in errors.items():
                print(f"   - {error}: {count} occurrences")

        return phase_result

    async def run_stress_test(self, phases: List[tuple]) -> Dict[str, Any]:
        """
        Run complete stress test with multiple phases.

        Args:
            phases: List of (concurrent_ips, duration_seconds) tuples

        Returns:
            Complete test results
        """
        print("\n" + "="*80)
        print("🔥 EXTERNAL CS STRESS TEST")
        print("="*80)
        print(f"Endpoint: {self.endpoint}")
        print(f"Authentication: {'Enabled' if self.use_auth else 'Disabled'}")
        print(f"Total Phases: {len(phases)}")
        print("="*80)

        overall_start = time.time()

        for idx, (concurrent_ips, duration_seconds) in enumerate(phases, 1):
            phase_name = f"Phase {idx}: {concurrent_ips} IPs × {duration_seconds}s"
            await self.run_phase(concurrent_ips, duration_seconds, phase_name)

            # Small break between phases
            if idx < len(phases):
                print(f"\n⏸️  Cooldown: 10 seconds before next phase...")
                await asyncio.sleep(10)

        overall_duration = time.time() - overall_start

        print(f"\n{'='*80}")
        print(f"✅ ALL PHASES COMPLETE")
        print(f"{'='*80}")
        print(f"Total Duration: {overall_duration/60:.1f} minutes")
        print(f"Total Requests: {len(self.all_metrics)}")
        print(f"Total IPs Used: {len(self.ip_generator.used_ips)}")
        print(f"{'='*80}\n")

        return {
            "overall_duration": overall_duration,
            "total_requests": len(self.all_metrics),
            "total_ips": len(self.ip_generator.used_ips),
            "phases": [asdict(p) for p in self.phase_results],
            "all_metrics": [asdict(m) for m in self.all_metrics]
        }

    def save_results(self, results: Dict[str, Any], output_dir: str = "reports"):
        """Save test results to files."""
        os.makedirs(output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # Save JSON metrics
        json_path = os.path.join(output_dir, f"stress_test_metrics_{timestamp}.json")
        with open(json_path, "w") as f:
            json.dump(results, f, indent=2)
        print(f"📊 Metrics saved: {json_path}")

        # Save CSV data points
        csv_path = os.path.join(output_dir, f"stress_test_data_{timestamp}.csv")
        with open(csv_path, "w") as f:
            f.write("timestamp,ip,status_code,response_time,success,error,message\n")
            for m in self.all_metrics:
                f.write(f"{m.timestamp},{m.ip},{m.status_code},{m.response_time},{m.success},{m.error or ''},{m.message[:50]}\n")
        print(f"📈 CSV data saved: {csv_path}")

        # Generate HTML report
        html_path = os.path.join(output_dir, f"stress_test_report_{timestamp}.html")
        self._generate_html_report(results, html_path)
        print(f"📄 HTML report saved: {html_path}")

        return json_path, csv_path, html_path

    def _generate_html_report(self, results: Dict[str, Any], output_path: str):
        """Generate HTML report with metrics and charts."""
        html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>External CS Stress Test Report</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 20px; background: #f5f5f5; }}
        .container {{ max-width: 1200px; margin: 0 auto; background: white; padding: 30px; border-radius: 8px; }}
        h1 {{ color: #333; border-bottom: 3px solid #007bff; padding-bottom: 10px; }}
        h2 {{ color: #555; margin-top: 30px; }}
        .summary {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin: 20px 0; }}
        .metric-card {{ background: #f8f9fa; border-left: 4px solid #007bff; padding: 15px; border-radius: 4px; }}
        .metric-label {{ font-size: 12px; color: #666; text-transform: uppercase; }}
        .metric-value {{ font-size: 24px; font-weight: bold; color: #333; margin-top: 5px; }}
        table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
        th, td {{ padding: 12px; text-align: left; border-bottom: 1px solid #ddd; }}
        th {{ background: #007bff; color: white; }}
        tr:hover {{ background: #f5f5f5; }}
        .success {{ color: #28a745; }}
        .failure {{ color: #dc3545; }}
        .phase-header {{ background: #e9ecef; padding: 15px; margin: 20px 0; border-radius: 4px; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>🔥 External CS Stress Test Report</h1>
        <p><strong>Generated:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        <p><strong>Endpoint:</strong> {self.endpoint}</p>
        <p><strong>Authentication:</strong> {'Enabled' if self.use_auth else 'Disabled'}</p>

        <h2>📊 Overall Summary</h2>
        <div class="summary">
            <div class="metric-card">
                <div class="metric-label">Total Duration</div>
                <div class="metric-value">{results['overall_duration']/60:.1f} min</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Total Requests</div>
                <div class="metric-value">{results['total_requests']:,}</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Unique IPs</div>
                <div class="metric-value">{results['total_ips']}</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Phases</div>
                <div class="metric-value">{len(results['phases'])}</div>
            </div>
        </div>

        <h2>📈 Phase Results</h2>
"""

        for phase in results['phases']:
            html += f"""
        <div class="phase-header">
            <h3>{phase['phase_name']}</h3>
            <p><strong>Concurrent IPs:</strong> {phase['concurrent_ips']} |
               <strong>Duration:</strong> {phase['duration_seconds']}s |
               <strong>Total Requests:</strong> {phase['total_requests']}</p>
        </div>

        <div class="summary">
            <div class="metric-card">
                <div class="metric-label">Success Rate</div>
                <div class="metric-value {'success' if phase['success_rate'] >= 95 else 'failure'}">{phase['success_rate']:.1f}%</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Requests/Second</div>
                <div class="metric-value">{phase['requests_per_second']:.2f}</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Avg Response Time</div>
                <div class="metric-value">{phase['avg_response_time']:.2f}s</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">P95 Response Time</div>
                <div class="metric-value">{phase['p95_response_time']:.2f}s</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">P99 Response Time</div>
                <div class="metric-value">{phase['p99_response_time']:.2f}s</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Max Response Time</div>
                <div class="metric-value">{phase['max_response_time']:.2f}s</div>
            </div>
        </div>
"""

            if phase['errors']:
                html += """
        <h4>⚠️ Errors</h4>
        <table>
            <tr><th>Error Type</th><th>Count</th></tr>
"""
                for error, count in phase['errors'].items():
                    html += f"<tr><td>{error}</td><td>{count}</td></tr>\n"
                html += "</table>\n"

        html += """
    </div>
</body>
</html>
"""

        with open(output_path, "w") as f:
            f.write(html)


def parse_phases(phases_str: str) -> List[tuple]:
    """Parse phases string like '10:5,50:5,100:5' into [(10,5), (50,5), (100,5)]."""
    phases = []
    for phase in phases_str.split(","):
        ips, duration = phase.split(":")
        phases.append((int(ips), int(duration)))
    return phases


async def main():
    parser = argparse.ArgumentParser(
        description="Stress test External CS with IP simulation",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    parser.add_argument(
        "--endpoint",
        default="https://ai-agents.dev.agents.okta.com",
        help="External CS endpoint (default: dev)"
    )

    parser.add_argument(
        "--phases",
        default="10:300,50:300,100:300",  # 10 IPs for 5min, 50 for 5min, 100 for 5min
        help="Load phases as 'ips:duration' (e.g., '10:300,50:300,100:300')"
    )

    parser.add_argument(
        "--auth",
        action="store_true",
        help="Use authenticated session"
    )

    parser.add_argument(
        "--output-dir",
        default="reports",
        help="Output directory for reports (default: reports)"
    )

    args = parser.parse_args()

    # Parse phases
    phases = parse_phases(args.phases)

    print(f"\n📋 Configuration:")
    print(f"   Endpoint: {args.endpoint}")
    print(f"   Authentication: {'Enabled' if args.auth else 'Disabled'}")
    print(f"   Phases: {phases}")
    print(f"   Output Directory: {args.output_dir}\n")

    # Create tester
    tester = ExternalCSStressTester(
        endpoint=args.endpoint,
        use_auth=args.auth
    )

    # Run stress test
    results = await tester.run_stress_test(phases)

    # Save results
    json_path, csv_path, html_path = tester.save_results(results, args.output_dir)

    print(f"\n✅ Stress test complete!")
    print(f"   View HTML report: open {html_path}")
    print(f"   Analyze metrics: {json_path}")
    print(f"   Raw data: {csv_path}\n")


if __name__ == "__main__":
    asyncio.run(main())
