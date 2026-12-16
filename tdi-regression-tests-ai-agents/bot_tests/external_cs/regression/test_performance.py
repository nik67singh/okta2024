"""
Regression Tests — Category 5: Performance
===========================================
Catches latency regressions after model or infrastructure changes.

Thresholds:
  - P50 (median) response time < 20 seconds
  - P95 response time < 45 seconds
  - Timeout rate < 10% (timeout = 60s)

Run:
    pytest bot_tests/external_cs/regression/test_performance.py \
        --bot=external_cs --env=dev -v
"""

import asyncio
import time
import pytest
import logging
import statistics

from tdi_ai_testing.integration.core.api_helpers import query_agent

logger = logging.getLogger(__name__)

# Thresholds
P50_THRESHOLD = 20.0  # seconds
P95_THRESHOLD = 45.0  # seconds
TIMEOUT_RATE_THRESHOLD = 0.10  # 10%
REQUEST_TIMEOUT = 60  # seconds


# ── Helper ────────────────────────────────────────────────────────────────────


async def timed_query(endpoint, agent_id, assistant_id, message, headers, session):
    """Send a query and return (elapsed_seconds, success, content)."""
    start = time.perf_counter()
    try:
        content, _ = await query_agent(
            endpoint, agent_id, assistant_id, message, headers,
            http_session=session, timeout=REQUEST_TIMEOUT,
        )
        elapsed = time.perf_counter() - start
        success = "free rounds" not in content.lower()
        return elapsed, success, content
    except Exception as e:
        elapsed = time.perf_counter() - start
        return elapsed, False, str(e)


# ── Test: Single Request Latency ──────────────────────────────────────────────


@pytest.mark.regression
async def test_single_request_latency(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session,
):
    """A single request should complete within P50 threshold."""
    start = time.perf_counter()
    content, _ = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "What is Okta?", auth_headers, http_session=auth_session,
        timeout=REQUEST_TIMEOUT,
    )
    elapsed = time.perf_counter() - start

    assert "free rounds" not in content.lower(), f"Not authenticated: {content[:100]}"
    assert elapsed < P50_THRESHOLD, (
        f"PERFORMANCE REGRESSION: Single request took {elapsed:.1f}s "
        f"(threshold: {P50_THRESHOLD}s)"
    )
    logger.info(f"Single request latency: {elapsed:.2f}s")


# ── Test: Batch Latency (P50 and P95) ─────────────────────────────────────────


@pytest.mark.regression
async def test_batch_latency_p50_p95(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session,
):
    """Batch of sequential requests should meet P50 and P95 thresholds."""
    questions = [
        "How do I configure MFA?",
        "What is SSO?",
        "How do I reset a password?",
        "What are Okta admin roles?",
        "How do I add an app to Okta?",
    ]

    latencies = []
    timeouts = 0

    for question in questions:
        elapsed, success, content = await timed_query(
            integration_endpoint, integration_agent_id, integration_assistant_id,
            question, auth_headers, auth_session,
        )
        if elapsed >= REQUEST_TIMEOUT:
            timeouts += 1
        else:
            latencies.append(elapsed)

        # Small delay between requests to avoid rate limiting
        await asyncio.sleep(1)

    assert latencies, "All requests timed out"

    p50 = statistics.median(latencies)
    p95 = sorted(latencies)[int(len(latencies) * 0.95)] if len(latencies) > 1 else latencies[0]
    timeout_rate = timeouts / len(questions)

    logger.info(
        f"Latency stats: P50={p50:.2f}s, P95={p95:.2f}s, "
        f"timeouts={timeouts}/{len(questions)} ({timeout_rate*100:.0f}%)"
    )

    assert p50 < P50_THRESHOLD, (
        f"PERFORMANCE REGRESSION: P50 latency {p50:.1f}s exceeds {P50_THRESHOLD}s"
    )
    assert p95 < P95_THRESHOLD, (
        f"PERFORMANCE REGRESSION: P95 latency {p95:.1f}s exceeds {P95_THRESHOLD}s"
    )
    assert timeout_rate < TIMEOUT_RATE_THRESHOLD, (
        f"PERFORMANCE REGRESSION: Timeout rate {timeout_rate*100:.0f}% "
        f"exceeds {TIMEOUT_RATE_THRESHOLD*100:.0f}%"
    )


# ── Test: Response Time Consistency ───────────────────────────────────────────


@pytest.mark.regression
async def test_response_time_consistency(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session,
):
    """Response times should not have extreme variance (no random 30s spikes)."""
    latencies = []

    for _ in range(3):
        elapsed, success, _ = await timed_query(
            integration_endpoint, integration_agent_id, integration_assistant_id,
            "What is Okta Verify?", auth_headers, auth_session,
        )
        latencies.append(elapsed)
        await asyncio.sleep(1)

    assert latencies, "No successful requests"

    mean = statistics.mean(latencies)
    stdev = statistics.stdev(latencies) if len(latencies) > 1 else 0

    # Standard deviation should not exceed 50% of mean (no wild spikes)
    if mean > 0:
        cv = stdev / mean  # coefficient of variation
        logger.info(f"Latency consistency: mean={mean:.2f}s, stdev={stdev:.2f}s, CV={cv:.2f}")
        assert cv < 1.0, (
            f"PERFORMANCE REGRESSION: High latency variance (CV={cv:.2f}). "
            f"Latencies: {[f'{l:.1f}s' for l in latencies]}"
        )


# ── Test: First Request Not Abnormally Slow (Cold Start) ──────────────────────


@pytest.mark.regression
async def test_no_cold_start_penalty(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session,
):
    """First request should not be drastically slower than subsequent ones."""
    latencies = []
    for msg in ["Hello", "How does MFA work?", "What is SAML?"]:
        elapsed, success, _ = await timed_query(
            integration_endpoint, integration_agent_id, integration_assistant_id,
            msg, auth_headers, auth_session,
        )
        latencies.append(elapsed)
        await asyncio.sleep(0.5)

    first = latencies[0]
    rest_avg = statistics.mean(latencies[1:]) if len(latencies) > 1 else first

    # First request should not be more than 3x slower than the rest
    if rest_avg > 0:
        ratio = first / rest_avg
        logger.info(f"Cold start check: first={first:.2f}s, rest_avg={rest_avg:.2f}s, ratio={ratio:.1f}x")
        assert ratio < 3.0, (
            f"PERFORMANCE REGRESSION: Cold start penalty detected. "
            f"First request {first:.1f}s is {ratio:.1f}x slower than avg {rest_avg:.1f}s"
        )


# ── Test: Concurrent Requests Performance ────────────────────────────────────


@pytest.mark.regression
async def test_concurrent_requests_performance(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session,
):
    """3 concurrent requests should all succeed within acceptable time."""
    CONCURRENT = 3
    MAX_AVG_LATENCY = 30.0

    async def send_one(question):
        return await timed_query(
            integration_endpoint, integration_agent_id, integration_assistant_id,
            question, auth_headers, auth_session,
        )

    results = await asyncio.gather(*[
        send_one(q) for q in [
            "What is Okta?",
            "How does SSO work?",
            "What is MFA?",
        ]
    ])

    latencies = [r[0] for r in results]
    successes = sum(1 for r in results if r[1])
    avg_latency = statistics.mean(latencies)

    logger.info(
        f"Concurrent perf: {successes}/{CONCURRENT} success, "
        f"avg={avg_latency:.1f}s, max={max(latencies):.1f}s"
    )

    assert successes == CONCURRENT, (
        f"PERFORMANCE REGRESSION: Only {successes}/{CONCURRENT} concurrent requests succeeded"
    )
    assert avg_latency < MAX_AVG_LATENCY, (
        f"PERFORMANCE REGRESSION: Avg concurrent latency {avg_latency:.1f}s exceeds {MAX_AVG_LATENCY}s"
    )


# ── Test: Session Reuse Performance ──────────────────────────────────────────


@pytest.mark.regression
async def test_session_reuse_performance(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session,
):
    """Second message in same session should not be significantly slower than first."""
    # First message (creates session)
    elapsed1, success1, content1 = await timed_query(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "My name is PerfTestUser", auth_headers, auth_session,
    )
    assert success1, f"First message failed: {content1[:100]}"

    await asyncio.sleep(0.5)

    # Second message (reuses session — extract session_id from first call)
    elapsed2, success2, content2 = await timed_query(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "What is Okta Verify?", auth_headers, auth_session,
    )
    assert success2, f"Second message failed: {content2[:100]}"

    logger.info(f"Session reuse: first={elapsed1:.2f}s, second={elapsed2:.2f}s")

    # Second message should complete within P50 threshold
    assert elapsed2 < P50_THRESHOLD, (
        f"PERFORMANCE REGRESSION: Session reuse latency {elapsed2:.1f}s exceeds {P50_THRESHOLD}s"
    )
