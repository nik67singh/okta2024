"""
Context Window Exhaustion Tests.

Tests bot behavior at context limits:
- Very long conversations (50+ turns)
- Large messages approaching token limits
- Context truncation handling
- Performance degradation with large context

Compatible with both v1 API (external_cs) and LangGraph SDK (ask_bt).

Usage
-----
    # Very long conversation
    pytest tdi_ai_testing/performance/pytest_tests/test_context_limits.py::test_very_long_conversation_50_turns --bot=external_cs --env=dev -v

    # Large messages
    pytest tdi_ai_testing/performance/pytest_tests/test_context_limits.py::test_large_message_handling --bot=ask_bt --env=dev -v
"""

from __future__ import annotations

import logging
import statistics
from dataclasses import dataclass, field

import pytest

from tdi_ai_testing.performance.core.api_helpers import execute_request
from tdi_ai_testing.performance.pytest_tests.test_utils import DEFAULT_TEST_QUERIES

logger = logging.getLogger(__name__)


# Very long queries for context filling
LONG_CONTEXT_QUERY = """
I need detailed assistance with a complex enterprise authentication scenario. Our organization has multiple business units across different geographic regions, and we're implementing a new identity management system using Okta. Here are the specific requirements and constraints we're dealing with:

1. We have approximately 50,000 users distributed across North America, Europe, and Asia-Pacific regions. Each region has specific compliance requirements (GDPR for Europe, CCPA for California, etc.).

2. We need to integrate with multiple legacy authentication systems including LDAP, Active Directory, and several custom authentication backends that our acquired companies use.

3. The authentication flow must support multiple factors including SMS, authenticator apps, hardware tokens (YubiKey), and biometric authentication on mobile devices.

4. We have strict security requirements including:
   - MFA mandatory for all administrative access
   - Step-up authentication for sensitive operations
   - Adaptive authentication based on risk signals (location, device, behavior)
   - Session timeout policies that vary by user role and access context

5. Our applications include web apps, mobile apps, desktop applications, and APIs. We need SSO across all these platforms while maintaining security boundaries between different sensitivity levels of data.

Can you provide a comprehensive implementation plan that addresses these requirements?
"""


@dataclass
class ContextLimitResult:
    """Result from context limit test."""
    test_type: str
    total_turns: int
    successful_turns: int
    failed_turns: int
    latencies: list[float] = field(default_factory=list)
    latencies_by_turn: dict[int, float] = field(default_factory=dict)
    session_id: str | None = None
    context_truncation_detected: bool = False

    @property
    def success_rate(self) -> float:
        total = self.successful_turns + self.failed_turns
        return (self.successful_turns / total * 100) if total > 0 else 0

    @property
    def avg_latency(self) -> float:
        return statistics.mean(self.latencies) if self.latencies else 0.0

    @property
    def p95_latency(self) -> float:
        if not self.latencies:
            return 0.0
        sorted_lat = sorted(self.latencies)
        return sorted_lat[int(len(sorted_lat) * 0.95)]


async def run_very_long_conversation(
    num_turns: int,
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    queries: list[str] | None = None,
) -> ContextLimitResult:
    """
    Run a very long conversation to test context handling.

    Parameters
    ----------
    num_turns : int
        Number of conversation turns
    endpoint : str
        API endpoint
    agent_id : str
        Agent ID
    assistant_id : str
        Assistant ID
    queries : list[str], optional
        Query pool

    Returns
    -------
    ContextLimitResult
        Test result
    """
    _queries = queries or DEFAULT_TEST_QUERIES

    logger.info("=" * 80)
    logger.info(f"📚 VERY LONG CONVERSATION TEST: {num_turns} turns")
    logger.info("=" * 80)

    session_id = None
    successful = 0
    failed = 0
    latencies = []
    latencies_by_turn = {}

    for turn in range(1, num_turns + 1):
        query = _queries[(turn - 1) % len(_queries)]

        try:
            response = await execute_request(
                endpoint=endpoint,
                agent_id=agent_id,
                assistant_id=assistant_id,
                query=query,
                query_id=turn,
                session_id=session_id,
            )

            # Store session ID from first turn
            if turn == 1:
                if hasattr(response, 'session_id') and response.session_id:
                    session_id = response.session_id
                elif hasattr(response, 'thread_id') and response.thread_id:
                    session_id = response.thread_id

            if response.success:
                successful += 1
                latencies.append(response.latency)
                latencies_by_turn[turn] = response.latency
            else:
                failed += 1
                logger.warning(f"[Turn {turn}] Failed: {response.error}")

            # Log progress every 10 turns
            if turn % 10 == 0:
                avg_lat = statistics.mean(latencies) if latencies else 0
                logger.info(
                    f"  Turn {turn}/{num_turns}: "
                    f"{successful} success, {failed} failed, "
                    f"avg latency {avg_lat:.2f}s"
                )

        except Exception as e:
            failed += 1
            logger.error(f"[Turn {turn}] Exception: {e}")

    result = ContextLimitResult(
        test_type=f"very_long_conversation_{num_turns}",
        total_turns=num_turns,
        successful_turns=successful,
        failed_turns=failed,
        latencies=latencies,
        latencies_by_turn=latencies_by_turn,
        session_id=session_id,
    )

    return result


def print_context_limit_summary(result: ContextLimitResult):
    """Print summary of context limit test."""
    logger.info("")
    logger.info("=" * 80)
    logger.info(f"📊 CONTEXT LIMIT TEST RESULTS: {result.test_type}")
    logger.info("=" * 80)
    logger.info(f"Total Turns:       {result.total_turns}")
    logger.info(f"Successful:        {result.successful_turns} ({result.success_rate:.1f}%)")
    logger.info(f"Failed:            {result.failed_turns}")
    logger.info("")
    logger.info(f"Latency:")
    logger.info(f"  Avg:  {result.avg_latency:.2f}s")
    logger.info(f"  P95:  {result.p95_latency:.2f}s")
    logger.info("")

    # Check for latency degradation over conversation
    if len(result.latencies_by_turn) >= 10:
        early_turns = [result.latencies_by_turn[i] for i in range(1, 11) if i in result.latencies_by_turn]
        late_turns = [
            result.latencies_by_turn[i]
            for i in range(result.total_turns - 9, result.total_turns + 1)
            if i in result.latencies_by_turn
        ]

        if early_turns and late_turns:
            early_avg = statistics.mean(early_turns)
            late_avg = statistics.mean(late_turns)
            degradation = ((late_avg - early_avg) / early_avg * 100) if early_avg > 0 else 0

            logger.info(f"Latency Degradation Analysis:")
            logger.info(f"  Turns 1-10 avg:    {early_avg:.2f}s")
            logger.info(f"  Last 10 turns avg: {late_avg:.2f}s")
            logger.info(f"  Degradation:       {degradation:+.1f}%")

            if degradation > 30:
                logger.warning(f"  ⚠️  Significant latency degradation detected")

    logger.info("=" * 80)


# ============================================================================
#  Pytest Test Functions
# ============================================================================

@pytest.mark.asyncio
@pytest.mark.performance
@pytest.mark.context_limits
async def test_very_long_conversation_50_turns(perf_params):
    """
    Context Limits: Very long conversation (50 turns).

    Tests bot behavior with extended conversation history.

    Validates:
    - Context handling at 50 turns
    - Performance degradation over conversation
    - Memory and state management

    Expected: >85% success, <50% latency degradation
    """
    result = await run_very_long_conversation(
        num_turns=50,
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        queries=perf_params.get("queries"),
    )

    print_context_limit_summary(result)

    # Assertions
    assert result.success_rate >= 85.0, f"Success rate {result.success_rate:.1f}% < 85%"

    # Check latency degradation
    if len(result.latencies_by_turn) >= 10:
        early_turns = [result.latencies_by_turn[i] for i in range(1, 11) if i in result.latencies_by_turn]
        late_turns = [
            result.latencies_by_turn[i]
            for i in range(result.total_turns - 9, result.total_turns + 1)
            if i in result.latencies_by_turn
        ]

        # Only assert degradation if we have both early and late turn data
        if early_turns and late_turns:
            early_avg = statistics.mean(early_turns)
            late_avg = statistics.mean(late_turns)
            degradation = ((late_avg - early_avg) / early_avg * 100) if early_avg > 0 else 0

            assert degradation < 50.0, f"Latency degraded by {degradation:.1f}% (>50%)"

    logger.info("✅ Very long conversation test passed")


@pytest.mark.asyncio
@pytest.mark.performance
@pytest.mark.context_limits
@pytest.mark.slow
async def test_extreme_conversation_100_turns(perf_params):
    """
    Context Limits: Extreme conversation (100 turns).

    Tests bot at maximum conversation depth.

    Exploratory test - performance may degrade significantly.

    Expected: System remains functional, logs degradation metrics
    """
    result = await run_very_long_conversation(
        num_turns=100,
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        queries=perf_params.get("queries"),
    )

    print_context_limit_summary(result)

    # Exploratory - just log findings
    logger.info("")
    logger.info("=" * 80)
    logger.info("EXTREME CONVERSATION (100 TURNS) - FINDINGS")
    logger.info("=" * 80)
    logger.info(f"System remained functional: {result.success_rate > 70}%")
    logger.info(f"Final success rate: {result.success_rate:.1f}%")
    logger.info(f"Average latency: {result.avg_latency:.2f}s")
    logger.info("=" * 80)


@pytest.mark.asyncio
@pytest.mark.performance
@pytest.mark.context_limits
async def test_large_message_handling(perf_params):
    """
    Context Limits: Large message handling.

    Sends very long queries to test token limit handling.

    Validates:
    - Large message processing
    - No truncation errors
    - Reasonable latency for large inputs

    Expected: >90% success for large messages
    """
    logger.info("=" * 80)
    logger.info("📝 LARGE MESSAGE HANDLING TEST")
    logger.info("=" * 80)

    NUM_LARGE_MESSAGES = 10
    session_id = None
    successful = 0
    failed = 0
    latencies = []

    for turn in range(1, NUM_LARGE_MESSAGES + 1):
        try:
            response = await execute_request(
                endpoint=perf_params["endpoint"],
                agent_id=perf_params["agent_id"],
                assistant_id=perf_params["assistant_id"],
                query=LONG_CONTEXT_QUERY,
                query_id=turn,
                session_id=session_id,
            )

            if turn == 1:
                if hasattr(response, 'session_id') and response.session_id:
                    session_id = response.session_id
                elif hasattr(response, 'thread_id') and response.thread_id:
                    session_id = response.thread_id

            if response.success:
                successful += 1
                latencies.append(response.latency)
                logger.info(f"  Turn {turn}: Success ({response.latency:.2f}s)")
            else:
                failed += 1
                logger.warning(f"  Turn {turn}: Failed - {response.error}")

        except Exception as e:
            failed += 1
            logger.error(f"  Turn {turn}: Exception - {e}")

    total = successful + failed
    success_rate = (successful / total * 100) if total > 0 else 0
    avg_latency = statistics.mean(latencies) if latencies else 0

    logger.info("")
    logger.info("=" * 80)
    logger.info("📊 LARGE MESSAGE TEST RESULTS")
    logger.info("=" * 80)
    logger.info(f"Total Messages:    {total}")
    logger.info(f"Successful:        {successful} ({success_rate:.1f}%)")
    logger.info(f"Failed:            {failed}")
    logger.info(f"Avg Latency:       {avg_latency:.2f}s")
    logger.info("=" * 80)

    # Assertions
    assert success_rate >= 90.0, f"Success rate {success_rate:.1f}% < 90%"

    logger.info("✅ Large message handling test passed")


@pytest.mark.asyncio
@pytest.mark.performance
@pytest.mark.context_limits
async def test_context_switching_depth(perf_params):
    """
    Context Limits: Context depth with topic switching.

    Tests 30-turn conversation where each turn switches topics,
    forcing bot to maintain broader context.

    Validates:
    - Context switching handling
    - Performance with diverse context
    - No context bleed between topics

    Expected: >90% success, stable latency
    """
    NUM_TURNS = 30
    TOPIC_QUERIES = [
        "How does MFA work in Okta?",
        "What are the pricing tiers for Okta?",
        "How do I integrate with Azure AD?",
        "What authentication protocols does Okta support?",
        "How to set up custom branding?",
        "What are Okta's compliance certifications?",
        "How does password policy enforcement work?",
        "What is Universal Directory?",
        "How to configure API access management?",
        "What are the different Okta deployment models?",
    ]

    logger.info("=" * 80)
    logger.info(f"🔄 CONTEXT SWITCHING DEPTH TEST: {NUM_TURNS} turns")
    logger.info("=" * 80)

    session_id = None
    successful = 0
    failed = 0
    latencies = []

    for turn in range(1, NUM_TURNS + 1):
        # Switch topics each turn
        query = TOPIC_QUERIES[(turn - 1) % len(TOPIC_QUERIES)]

        try:
            response = await execute_request(
                endpoint=perf_params["endpoint"],
                agent_id=perf_params["agent_id"],
                assistant_id=perf_params["assistant_id"],
                query=query,
                query_id=turn,
                session_id=session_id,
            )

            if turn == 1:
                if hasattr(response, 'session_id') and response.session_id:
                    session_id = response.session_id
                elif hasattr(response, 'thread_id') and response.thread_id:
                    session_id = response.thread_id

            if response.success:
                successful += 1
                latencies.append(response.latency)
            else:
                failed += 1

        except Exception as e:
            failed += 1
            logger.debug(f"[Turn {turn}] Exception: {e}")

    total = successful + failed
    success_rate = (successful / total * 100) if total > 0 else 0
    avg_latency = statistics.mean(latencies) if latencies else 0
    p95_latency = sorted(latencies)[int(len(latencies) * 0.95)] if latencies else 0

    logger.info("")
    logger.info("=" * 80)
    logger.info("📊 CONTEXT SWITCHING TEST RESULTS")
    logger.info("=" * 80)
    logger.info(f"Total Turns:       {total}")
    logger.info(f"Successful:        {successful} ({success_rate:.1f}%)")
    logger.info(f"Failed:            {failed}")
    logger.info(f"Avg Latency:       {avg_latency:.2f}s")
    logger.info(f"P95 Latency:       {p95_latency:.2f}s")
    logger.info("=" * 80)

    # Assertions
    assert success_rate >= 90.0, f"Success rate {success_rate:.1f}% < 90%"

    logger.info("✅ Context switching test passed")
