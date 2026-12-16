"""
Multi-Turn Conversation Load Tests.

Implements M-ramp (Thread Depth Scalability) tests from the technical performance test plan.
Tests how the bot handles increasing conversation depth (turns) with constant concurrent users.

These tests validate:
- Latency degradation as conversation depth increases
- Context retention across multiple turns
- Session management under load
- State management scalability

Compatible with both v1 API (external_cs) and LangGraph SDK (ask_bt).

Usage
-----
    # M-ramp: 100 users, 3 turns each
    pytest tdi_ai_testing/performance/pytest_tests/load_multiturn_endpoint.py::test_multiturn_100_users_3_turns --bot=external_cs --env=dev -v

    # M-ramp: 100 users, 12 turns each
    pytest tdi_ai_testing/performance/pytest_tests/load_multiturn_endpoint.py::test_multiturn_100_users_12_turns --bot=ask_bt --env=dev -v

    # Full stress: 1000 users, 20 turns each (breaking point test)
    pytest tdi_ai_testing/performance/pytest_tests/load_multiturn_endpoint.py::test_full_stress_breaking_point --bot=external_cs --env=dev -v
"""

from __future__ import annotations

import asyncio
import logging
import statistics
import time
from collections import defaultdict
from dataclasses import dataclass, field

import pytest

from tdi_ai_testing.performance.core.api_helpers import execute_request
from tdi_ai_testing.performance.pytest_tests.test_utils import (
    DEFAULT_TEST_QUERIES,
    build_test_config,
)

logger = logging.getLogger(__name__)


@dataclass
class MultiTurnResult:
    """Results from a single user's multi-turn conversation."""
    user_id: int
    total_turns: int
    successful_turns: int
    failed_turns: int
    latencies: list[float] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    session_id: str | None = None
    session_errors: int = 0
    context_check_passed: bool = True


@dataclass
class MultiTurnTestResults:
    """Aggregated results from multi-turn load test."""
    total_users: int = 0
    turns_per_user: int = 0
    total_conversations: int = 0
    successful_conversations: int = 0
    failed_conversations: int = 0
    total_turns: int = 0
    successful_turns: int = 0
    failed_turns: int = 0
    total_session_errors: int = 0
    total_context_failures: int = 0
    latencies_by_turn: dict[int, list[float]] = field(default_factory=lambda: defaultdict(list))
    errors_by_turn: dict[int, int] = field(default_factory=lambda: defaultdict(int))
    test_duration: float = 0.0
    breaking_point_turn: int | None = None

    def add_user_result(self, result: MultiTurnResult):
        """Add results from one user's conversation."""
        self.total_conversations += 1
        if result.successful_turns == result.total_turns:
            self.successful_conversations += 1
        else:
            self.failed_conversations += 1

        self.total_turns += result.total_turns
        self.successful_turns += result.successful_turns
        self.failed_turns += result.failed_turns
        self.total_session_errors += result.session_errors

        if not result.context_check_passed:
            self.total_context_failures += 1

        # Aggregate latencies by turn number
        for turn_idx, latency in enumerate(result.latencies, start=1):
            self.latencies_by_turn[turn_idx].append(latency)

    def calculate_metrics(self):
        """Calculate aggregate metrics."""
        metrics = {
            "total_users": self.total_users,
            "turns_per_user": self.turns_per_user,
            "total_conversations": self.total_conversations,
            "successful_conversations": self.successful_conversations,
            "failed_conversations": self.failed_conversations,
            "conversation_success_rate": (
                self.successful_conversations / self.total_conversations * 100
                if self.total_conversations > 0 else 0
            ),
            "total_turns": self.total_turns,
            "successful_turns": self.successful_turns,
            "failed_turns": self.failed_turns,
            "turn_success_rate": (
                self.successful_turns / self.total_turns * 100
                if self.total_turns > 0 else 0
            ),
            "session_errors": self.total_session_errors,
            "context_failures": self.total_context_failures,
            "test_duration_seconds": self.test_duration,
            "throughput_turns_per_second": (
                self.total_turns / self.test_duration
                if self.test_duration > 0 else 0
            ),
            "latency_by_turn": {},
        }

        # Calculate latency metrics per turn
        for turn, latencies in self.latencies_by_turn.items():
            if latencies:
                sorted_latencies = sorted(latencies)
                n = len(sorted_latencies)

                metrics["latency_by_turn"][turn] = {
                    "count": n,
                    "min": min(latencies),
                    "max": max(latencies),
                    "avg": statistics.mean(latencies),
                    "median": statistics.median(latencies),
                    "p95": sorted_latencies[int(n * 0.95)] if n > 0 else 0,
                    "p99": sorted_latencies[int(n * 0.99)] if n > 0 else 0,
                }

        return metrics


def get_context_establishing_query(user_id: int) -> tuple[str, str]:
    """
    Get a query that establishes context for later validation.

    Returns
    -------
    tuple[str, str]
        (query, expected_context_keyword)
    """
    contexts = [
        ("My name is Alice Johnson and I work for TechCorp Inc.", "TechCorp"),
        ("I'm managing the Cloud Migration project for Q2 2026.", "Cloud Migration"),
        ("My department is Identity and Access Management.", "Identity and Access Management"),
        ("I need help with the new authentication system deployment.", "authentication system"),
        ("Our team is based in the San Francisco office.", "San Francisco"),
    ]

    context = contexts[user_id % len(contexts)]
    return context


def get_context_validation_query(expected_keyword: str) -> str:
    """Get a query that tests if the bot remembers earlier context."""
    queries = {
        "TechCorp": "What company did I mention I work for?",
        "Cloud Migration": "What project am I managing?",
        "Identity and Access Management": "What department am I in?",
        "authentication system": "What system did I say I need help with?",
        "San Francisco": "Which office is my team based in?",
    }

    return queries.get(expected_keyword, "What did I tell you earlier?")


def check_context_in_response(response: str, expected_keyword: str) -> bool:
    """Check if response contains the expected context keyword."""
    return expected_keyword.lower() in response.lower()


async def run_multiturn_conversation(
    user_id: int,
    turns_per_user: int,
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    agent_key: str,
    queries: list[str],
    context_check_turn: int | None = None,
) -> MultiTurnResult:
    """
    Run a multi-turn conversation for a single user.

    Parameters
    ----------
    user_id : int
        Unique user identifier
    turns_per_user : int
        Number of turns in this conversation
    endpoint : str
        API endpoint URL
    agent_id : str
        Agent ID
    assistant_id : str
        Assistant ID
    agent_key : str
        Bot name/key
    queries : list[str]
        List of queries to use (cycled through)
    context_check_turn : int, optional
        Turn number to validate context retention (default: None = no check)

    Returns
    -------
    MultiTurnResult
        Results from this user's conversation
    """
    result = MultiTurnResult(
        user_id=user_id,
        total_turns=turns_per_user,
        successful_turns=0,
        failed_turns=0,
    )

    session_id = None
    thread_id = None  # For LangGraph SDK

    # Establish context in turn 1 if context checking is enabled
    context_keyword = None
    if context_check_turn and context_check_turn > 1:
        context_query, context_keyword = get_context_establishing_query(user_id)
        queries = [context_query] + list(queries)  # Prepend context query

    for turn in range(1, turns_per_user + 1):
        try:
            # Select query for this turn
            if turn == 1 and context_keyword:
                query = queries[0]  # Use context establishing query
            elif turn == context_check_turn and context_keyword:
                query = get_context_validation_query(context_keyword)
            else:
                query = queries[(turn - 1) % len(queries)]

            # Execute request
            response = await execute_request(
                endpoint=endpoint,
                agent_id=agent_id,
                assistant_id=assistant_id,
                query=query,
                query_id=turn,
                session_id=session_id or thread_id,  # Pass session/thread ID for continuity
            )

            # Store session/thread ID from first turn
            if turn == 1:
                if hasattr(response, 'session_id') and response.session_id:
                    session_id = response.session_id
                    result.session_id = session_id
                elif hasattr(response, 'thread_id') and response.thread_id:
                    thread_id = response.thread_id
                    result.session_id = thread_id

            # Check for session errors
            if response.error and "session" in response.error.lower():
                result.session_errors += 1
                logger.warning(f"[User {user_id} Turn {turn}] Session error: {response.error}")

            if response.success:
                result.successful_turns += 1
                result.latencies.append(response.latency)

                # Validate context retention if this is the check turn
                if turn == context_check_turn and context_keyword:
                    if response.response:
                        context_retained = check_context_in_response(
                            response.response, context_keyword
                        )
                        result.context_check_passed = context_retained

                        if not context_retained:
                            logger.warning(
                                f"[User {user_id} Turn {turn}] Context check FAILED: "
                                f"Expected '{context_keyword}' in response"
                            )
                    else:
                        result.context_check_passed = False
            else:
                result.failed_turns += 1
                if response.error:
                    result.errors.append(f"Turn {turn}: {response.error}")

        except Exception as e:
            result.failed_turns += 1
            result.errors.append(f"Turn {turn}: {str(e)}")
            logger.error(f"[User {user_id} Turn {turn}] Exception: {e}")

    return result


async def run_multiturn_load_test(
    num_users: int,
    turns_per_user: int,
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    agent_key: str,
    queries: list[str] | None = None,
    context_check_turn: int | None = None,
) -> MultiTurnTestResults:
    """
    Run multi-turn load test with N concurrent users, M turns each.

    Parameters
    ----------
    num_users : int
        Number of concurrent users (N)
    turns_per_user : int
        Number of turns per user conversation (M)
    endpoint : str
        API endpoint URL
    agent_id : str
        Agent ID
    assistant_id : str
        Assistant ID
    agent_key : str
        Bot name/key
    queries : list[str], optional
        Custom queries (defaults to DEFAULT_TEST_QUERIES)
    context_check_turn : int, optional
        Turn number to validate context retention

    Returns
    -------
    MultiTurnTestResults
        Aggregated results from all conversations
    """
    results = MultiTurnTestResults(
        total_users=num_users,
        turns_per_user=turns_per_user,
    )

    _queries = queries or DEFAULT_TEST_QUERIES

    logger.info("=" * 80)
    logger.info("🚀 Starting Multi-Turn Load Test (M-ramp)")
    logger.info(f"   Endpoint: {endpoint[:60]}...")
    logger.info(f"   Agent Key: {agent_key}")
    logger.info(f"   Concurrent Users: {num_users}")
    logger.info(f"   Turns per User: {turns_per_user}")
    logger.info(f"   Total Turns: {num_users * turns_per_user}")
    if context_check_turn:
        logger.info(f"   Context Check: Turn {context_check_turn}")
    logger.info("=" * 80)

    start_time = time.time()

    # Create tasks for all users
    tasks = [
        run_multiturn_conversation(
            user_id=i,
            turns_per_user=turns_per_user,
            endpoint=endpoint,
            agent_id=agent_id,
            assistant_id=assistant_id,
            agent_key=agent_key,
            queries=_queries,
            context_check_turn=context_check_turn,
        )
        for i in range(num_users)
    ]

    # Execute all conversations concurrently
    user_results = await asyncio.gather(*tasks, return_exceptions=True)

    results.test_duration = time.time() - start_time

    # Aggregate results
    for user_result in user_results:
        if isinstance(user_result, Exception):
            logger.error(f"User conversation failed with exception: {user_result}")
            results.failed_conversations += 1
        else:
            results.add_user_result(user_result)

    # Detect breaking point (turn where P95 latency exceeds threshold)
    BREAKING_POINT_THRESHOLD = 15.0  # seconds
    for turn in sorted(results.latencies_by_turn.keys()):
        latencies = results.latencies_by_turn[turn]
        if latencies:
            sorted_latencies = sorted(latencies)
            p95 = sorted_latencies[int(len(sorted_latencies) * 0.95)]

            if p95 > BREAKING_POINT_THRESHOLD:
                results.breaking_point_turn = turn
                logger.warning(
                    f"⚠️  BREAKING POINT DETECTED at Turn {turn}: "
                    f"P95 latency = {p95:.2f}s (threshold: {BREAKING_POINT_THRESHOLD}s)"
                )
                break

    return results


def print_multiturn_results(results: MultiTurnTestResults):
    """Print formatted results from multi-turn load test."""
    metrics = results.calculate_metrics()

    logger.info("")
    logger.info("=" * 80)
    logger.info("📊 MULTI-TURN LOAD TEST RESULTS (M-ramp)")
    logger.info("=" * 80)
    logger.info(f"Configuration:")
    logger.info(f"  Concurrent Users:       {metrics['total_users']}")
    logger.info(f"  Turns per User:         {metrics['turns_per_user']}")
    logger.info(f"  Test Duration:          {metrics['test_duration_seconds']:.2f}s")
    logger.info("")
    logger.info(f"Conversation Metrics:")
    logger.info(f"  Total Conversations:    {metrics['total_conversations']}")
    logger.info(f"  Successful:             {metrics['successful_conversations']} ({metrics['conversation_success_rate']:.1f}%)")
    logger.info(f"  Failed:                 {metrics['failed_conversations']}")
    logger.info("")
    logger.info(f"Turn Metrics:")
    logger.info(f"  Total Turns:            {metrics['total_turns']}")
    logger.info(f"  Successful:             {metrics['successful_turns']} ({metrics['turn_success_rate']:.1f}%)")
    logger.info(f"  Failed:                 {metrics['failed_turns']}")
    logger.info(f"  Throughput:             {metrics['throughput_turns_per_second']:.2f} turns/s")
    logger.info("")
    logger.info(f"Error Metrics:")
    logger.info(f"  Session Errors:         {metrics['session_errors']}")
    logger.info(f"  Context Failures:       {metrics['context_failures']}")
    logger.info("")

    # Print latency by turn (show first/middle/last turns)
    if metrics["latency_by_turn"]:
        logger.info("Latency by Turn (seconds):")
        logger.info("  Turn | Count | Min   | Avg   | P50   | P95   | Max   |")
        logger.info("  -----|-------|-------|-------|-------|-------|-------|")

        turns_to_show = sorted(metrics["latency_by_turn"].keys())
        # Show first 3, middle, and last 3 turns
        if len(turns_to_show) > 10:
            middle_idx = len(turns_to_show) // 2
            turns_to_show = turns_to_show[:3] + [turns_to_show[middle_idx]] + turns_to_show[-3:]

        for turn in turns_to_show:
            lat = metrics["latency_by_turn"][turn]
            logger.info(
                f"  {turn:4d} | {lat['count']:5d} | {lat['min']:5.2f} | "
                f"{lat['avg']:5.2f} | {lat['median']:5.2f} | {lat['p95']:5.2f} | "
                f"{lat['max']:5.2f} |"
            )

    if results.breaking_point_turn:
        logger.info("")
        logger.info(f"⚠️  BREAKING POINT: Turn {results.breaking_point_turn}")
        logger.info(f"    Latency exceeded 15s threshold")

    logger.info("=" * 80)


# ============================================================================
#  Pytest Test Functions
# ============================================================================

@pytest.mark.asyncio
@pytest.mark.performance
async def test_multiturn_100_users_3_turns(perf_params):
    """
    M-ramp Test: 100 concurrent users, 3 turns each.

    Validates:
    - Basic multi-turn conversation handling
    - Session continuity for 100 concurrent conversations
    - Latency remains stable across turns 1-3

    Expected: <5% failure rate, <10s P95 latency
    """
    results = await run_multiturn_load_test(
        num_users=100,
        turns_per_user=3,
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        agent_key=perf_params["agent_key"],
        queries=perf_params.get("queries"),
        context_check_turn=None,  # No context check for short conversations
    )

    print_multiturn_results(results)

    metrics = results.calculate_metrics()

    # Assertions
    assert metrics["conversation_success_rate"] >= 95.0, (
        f"Conversation success rate {metrics['conversation_success_rate']:.1f}% < 95%"
    )

    assert metrics["session_errors"] == 0, (
        f"Found {metrics['session_errors']} session errors - session handling broken"
    )

    # Check latency doesn't degrade significantly
    if len(results.latencies_by_turn) >= 3:
        turn1_p95 = metrics["latency_by_turn"][1]["p95"]
        turn3_p95 = metrics["latency_by_turn"][3]["p95"]

        assert turn3_p95 < turn1_p95 * 2, (
            f"Latency degradation: Turn 3 P95 ({turn3_p95:.2f}s) > 2x Turn 1 P95 ({turn1_p95:.2f}s)"
        )


@pytest.mark.asyncio
@pytest.mark.performance
async def test_multiturn_100_users_6_turns(perf_params):
    """
    M-ramp Test: 100 concurrent users, 6 turns each.

    Validates:
    - Medium-depth conversation handling
    - Context retention across 6 turns
    - Session stability under moderate turn depth

    Expected: <5% failure rate, context retained at turn 6, <12s P95 latency
    """
    results = await run_multiturn_load_test(
        num_users=100,
        turns_per_user=6,
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        agent_key=perf_params["agent_key"],
        queries=perf_params.get("queries"),
        context_check_turn=6,  # Check context retention at turn 6
    )

    print_multiturn_results(results)

    metrics = results.calculate_metrics()

    # Assertions
    assert metrics["conversation_success_rate"] >= 95.0, (
        f"Conversation success rate {metrics['conversation_success_rate']:.1f}% < 95%"
    )

    assert metrics["session_errors"] == 0, (
        f"Found {metrics['session_errors']} session errors"
    )

    # Context retention check
    context_failure_rate = (metrics["context_failures"] / metrics["total_users"]) * 100
    assert context_failure_rate < 10.0, (
        f"Context retention failure rate {context_failure_rate:.1f}% >= 10% at turn 6"
    )


@pytest.mark.asyncio
@pytest.mark.performance
async def test_multiturn_100_users_12_turns(perf_params):
    """
    M-ramp Test: 100 concurrent users, 12 turns each.

    Validates:
    - Deep conversation handling
    - Context retention across 12 turns
    - Latency scaling with conversation depth

    Expected: <10% failure rate, context retained, latency < 20s P95
    """
    results = await run_multiturn_load_test(
        num_users=100,
        turns_per_user=12,
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        agent_key=perf_params["agent_key"],
        queries=perf_params.get("queries"),
        context_check_turn=12,  # Check context retention at end
    )

    print_multiturn_results(results)

    metrics = results.calculate_metrics()

    # More lenient assertions for deeper conversations
    assert metrics["conversation_success_rate"] >= 90.0, (
        f"Conversation success rate {metrics['conversation_success_rate']:.1f}% < 90%"
    )

    assert metrics["session_errors"] < metrics["total_users"] * 0.05, (
        f"Session errors {metrics['session_errors']} >= 5% of users"
    )

    # Context retention check (allow some failures for deep conversations)
    context_failure_rate = (metrics["context_failures"] / metrics["total_users"]) * 100
    assert context_failure_rate < 20.0, (
        f"Context retention failure rate {context_failure_rate:.1f}% >= 20% at turn 12"
    )


@pytest.mark.asyncio
@pytest.mark.performance
@pytest.mark.slow
async def test_multiturn_100_users_20_turns(perf_params):
    """
    M-ramp Test: 100 concurrent users, 20 turns each.

    Validates:
    - Very deep conversation handling
    - Context retention at maximum depth
    - Identifies scaling limits

    Expected: May show degradation - this is exploratory test
    """
    results = await run_multiturn_load_test(
        num_users=100,
        turns_per_user=20,
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        agent_key=perf_params["agent_key"],
        queries=perf_params.get("queries"),
        context_check_turn=20,  # Check context retention at maximum depth
    )

    print_multiturn_results(results)

    metrics = results.calculate_metrics()

    # Very lenient assertions - this is exploratory
    assert metrics["conversation_success_rate"] >= 80.0, (
        f"Conversation success rate {metrics['conversation_success_rate']:.1f}% < 80%"
    )

    logger.info(f"Session error rate: {(metrics['session_errors'] / (metrics['total_users'] * 20)) * 100:.1f}%")
    logger.info(f"Context retention rate: {100 - (metrics['context_failures'] / metrics['total_users']) * 100:.1f}%")


@pytest.mark.asyncio
@pytest.mark.performance
@pytest.mark.slow
@pytest.mark.stress
async def test_full_stress_breaking_point(perf_params):
    """
    Full Stress Test (N,M): 1000 concurrent users, 20 turns each.

    This is the breaking point test from your performance plan (Run 11).
    Designed to find system limits under maximum concurrent load and deep conversations.

    Expected:
    - Latency spike at turn 15+ (possible)
    - Errors may increase (acceptable)
    - May FAIL or reach breaking point (this is intentional discovery)

    Total turns: 20,000
    """
    results = await run_multiturn_load_test(
        num_users=1000,
        turns_per_user=20,
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        agent_key=perf_params["agent_key"],
        queries=perf_params.get("queries"),
        context_check_turn=None,  # Skip context check for stress test
    )

    print_multiturn_results(results)

    metrics = results.calculate_metrics()

    # Very lenient - this is breaking point discovery
    logger.info("")
    logger.info("=" * 80)
    logger.info("STRESS TEST SUMMARY")
    logger.info("=" * 80)
    logger.info(f"Completed: {metrics['total_turns']} total turns")
    logger.info(f"Success rate: {metrics['turn_success_rate']:.1f}%")
    logger.info(f"Session errors: {metrics['session_errors']}")
    logger.info(f"Breaking point: Turn {results.breaking_point_turn if results.breaking_point_turn else 'Not reached'}")
    logger.info("=" * 80)

    # Don't assert - just log results for analysis
    if results.breaking_point_turn:
        logger.warning(f"⚠️  System reached breaking point at turn {results.breaking_point_turn}")
    else:
        logger.info("✅ System handled full stress load without breaking point")
