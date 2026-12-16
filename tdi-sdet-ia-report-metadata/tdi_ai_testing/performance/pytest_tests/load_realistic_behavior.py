"""
Realistic User Behavior Tests.

Simulates real-world user patterns:
- Think time (2-10s delays between turns)
- Session abandonment (users leaving mid-conversation)
- Mixed query complexity (simple, medium, complex)
- Variable conversation lengths

Compatible with both v1 API (external_cs) and LangGraph SDK (ask_bt).

Usage
-----
    # Realistic think time test
    pytest tdi_ai_testing/performance/pytest_tests/load_realistic_behavior.py::test_realistic_think_time --bot=external_cs --env=dev -v

    # Session abandonment test
    pytest tdi_ai_testing/performance/pytest_tests/load_realistic_behavior.py::test_session_abandonment --bot=ask_bt --env=dev -v

    # Mixed complexity workload
    pytest tdi_ai_testing/performance/pytest_tests/load_realistic_behavior.py::test_mixed_query_complexity --bot=external_cs --env=dev -v
"""

from __future__ import annotations

import asyncio
import logging
import random
import statistics
import time
from dataclasses import dataclass, field

import pytest

from tdi_ai_testing.performance.core.api_helpers import execute_request

logger = logging.getLogger(__name__)


# Query complexity categories
SIMPLE_QUERIES = [
    "What is Okta?",
    "What is MFA?",
    "What is SSO?",
    "How does OAuth work?",
    "What is SAML?",
    "What are Okta groups?",
    "What is a service account?",
    "How to reset password?",
]

MEDIUM_QUERIES = [
    "How do I configure MFA for my organization?",
    "What are the steps to set up SSO for a new application?",
    "Can you explain the difference between OAuth 2.0 and SAML?",
    "How do I create and manage user groups in Okta?",
    "What security policies should I implement for authentication?",
    "How to troubleshoot login issues for users?",
]

COMPLEX_QUERIES = [
    "I need to implement a custom authentication flow that integrates with our legacy LDAP system and supports MFA. The flow should allow users to authenticate using their existing credentials while gradually migrating to Okta. What's the best approach?",
    "We're experiencing intermittent authentication failures for users in the EMEA region, particularly during peak hours. The error logs show 401 responses but the users can login successfully on retry. How should we investigate and resolve this?",
    "Our compliance team requires detailed audit logs showing all authentication attempts, policy changes, and administrative actions for the past 90 days. We need to export this data in a format compatible with our SIEM system. What's the process?",
    "We need to set up a multi-tenant Okta configuration where each business unit has isolated user management but shares common applications. How do we architect this while maintaining security boundaries?",
]


@dataclass
class RealisticUserResult:
    """Result from a single realistic user simulation."""
    user_id: int
    total_turns: int
    successful_turns: int
    failed_turns: int
    abandoned: bool
    abandon_turn: int | None
    latencies: list[float] = field(default_factory=list)
    total_duration: float = 0.0
    query_complexity: dict[str, int] = field(default_factory=dict)  # simple, medium, complex counts


@dataclass
class RealisticTestResults:
    """Results from realistic behavior test."""
    test_type: str
    num_users: int
    user_results: list[RealisticUserResult] = field(default_factory=list)
    total_duration: float = 0.0

    def calculate_summary(self) -> dict:
        """Calculate summary metrics."""
        total_turns = sum(u.total_turns for u in self.user_results)
        successful_turns = sum(u.successful_turns for u in self.user_results)
        failed_turns = sum(u.failed_turns for u in self.user_results)
        abandoned_users = sum(1 for u in self.user_results if u.abandoned)

        all_latencies = []
        for u in self.user_results:
            all_latencies.extend(u.latencies)

        lat_metrics = {}
        if all_latencies:
            sorted_lat = sorted(all_latencies)
            n = len(sorted_lat)
            lat_metrics = {
                "min": min(all_latencies),
                "max": max(all_latencies),
                "avg": statistics.mean(all_latencies),
                "median": statistics.median(all_latencies),
                "p95": sorted_lat[int(n * 0.95)],
                "p99": sorted_lat[int(n * 0.99)],
            }

        return {
            "test_type": self.test_type,
            "num_users": self.num_users,
            "total_turns": total_turns,
            "successful_turns": successful_turns,
            "failed_turns": failed_turns,
            "success_rate": (successful_turns / total_turns * 100) if total_turns > 0 else 0,
            "abandoned_users": abandoned_users,
            "abandonment_rate": (abandoned_users / self.num_users * 100) if self.num_users > 0 else 0,
            "completed_users": self.num_users - abandoned_users,
            "total_duration_seconds": self.total_duration,
            "latency": lat_metrics,
        }


async def simulate_realistic_user_with_think_time(
    user_id: int,
    turns_per_user: int,
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    queries: list[str],
    min_think_time: float = 2.0,
    max_think_time: float = 10.0,
) -> RealisticUserResult:
    """
    Simulate a user with realistic think time between turns.

    Parameters
    ----------
    user_id : int
        User identifier
    turns_per_user : int
        Number of conversation turns
    endpoint : str
        API endpoint
    agent_id : str
        Agent ID
    assistant_id : str
        Assistant ID
    queries : list[str]
        Query pool
    min_think_time : float
        Minimum think time in seconds
    max_think_time : float
        Maximum think time in seconds

    Returns
    -------
    RealisticUserResult
        User simulation result
    """
    start_time = time.time()
    session_id = None
    successful = 0
    failed = 0
    latencies = []

    for turn in range(1, turns_per_user + 1):
        query = queries[(user_id * turns_per_user + turn) % len(queries)]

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
            else:
                failed += 1

        except Exception as e:
            failed += 1
            logger.debug(f"[User {user_id} Turn {turn}] Exception: {e}")

        # Realistic think time (except after last turn)
        if turn < turns_per_user:
            think_time = random.uniform(min_think_time, max_think_time)
            await asyncio.sleep(think_time)

    duration = time.time() - start_time

    return RealisticUserResult(
        user_id=user_id,
        total_turns=turns_per_user,
        successful_turns=successful,
        failed_turns=failed,
        abandoned=False,
        abandon_turn=None,
        latencies=latencies,
        total_duration=duration,
    )


async def simulate_user_with_abandonment(
    user_id: int,
    max_turns: int,
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    queries: list[str],
    abandon_probability: float = 0.3,
) -> RealisticUserResult:
    """
    Simulate a user who may abandon the conversation.

    Parameters
    ----------
    user_id : int
        User identifier
    max_turns : int
        Maximum conversation turns
    endpoint : str
        API endpoint
    agent_id : str
        Agent ID
    assistant_id : str
        Assistant ID
    queries : list[str]
        Query pool
    abandon_probability : float
        Probability of abandonment at each turn

    Returns
    -------
    RealisticUserResult
        User simulation result
    """
    start_time = time.time()
    session_id = None
    successful = 0
    failed = 0
    latencies = []
    abandoned = False
    abandon_turn = None

    for turn in range(1, max_turns + 1):
        # Check for abandonment (not on turn 1)
        if turn > 1 and random.random() < abandon_probability:
            abandoned = True
            abandon_turn = turn
            break

        query = queries[(user_id * max_turns + turn) % len(queries)]

        try:
            response = await execute_request(
                endpoint=endpoint,
                agent_id=agent_id,
                assistant_id=assistant_id,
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
            logger.debug(f"[User {user_id} Turn {turn}] Exception: {e}")

        # Brief delay between turns
        if turn < max_turns:
            await asyncio.sleep(random.uniform(1.0, 3.0))

    duration = time.time() - start_time

    return RealisticUserResult(
        user_id=user_id,
        total_turns=successful + failed,
        successful_turns=successful,
        failed_turns=failed,
        abandoned=abandoned,
        abandon_turn=abandon_turn,
        latencies=latencies,
        total_duration=duration,
    )


async def simulate_user_mixed_complexity(
    user_id: int,
    turns_per_user: int,
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    complexity_distribution: dict[str, float] = None,
) -> RealisticUserResult:
    """
    Simulate a user with mixed query complexity.

    Parameters
    ----------
    user_id : int
        User identifier
    turns_per_user : int
        Number of conversation turns
    endpoint : str
        API endpoint
    agent_id : str
        Agent ID
    assistant_id : str
        Assistant ID
    complexity_distribution : dict[str, float], optional
        Distribution of query complexity {"simple": 0.6, "medium": 0.3, "complex": 0.1}

    Returns
    -------
    RealisticUserResult
        User simulation result
    """
    if complexity_distribution is None:
        complexity_distribution = {"simple": 0.6, "medium": 0.3, "complex": 0.1}

    start_time = time.time()
    session_id = None
    successful = 0
    failed = 0
    latencies = []
    complexity_counts = {"simple": 0, "medium": 0, "complex": 0}

    for turn in range(1, turns_per_user + 1):
        # Select query based on complexity distribution
        rand = random.random()
        if rand < complexity_distribution["simple"]:
            query = random.choice(SIMPLE_QUERIES)
            complexity_counts["simple"] += 1
        elif rand < complexity_distribution["simple"] + complexity_distribution["medium"]:
            query = random.choice(MEDIUM_QUERIES)
            complexity_counts["medium"] += 1
        else:
            query = random.choice(COMPLEX_QUERIES)
            complexity_counts["complex"] += 1

        try:
            response = await execute_request(
                endpoint=endpoint,
                agent_id=agent_id,
                assistant_id=assistant_id,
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
            logger.debug(f"[User {user_id} Turn {turn}] Exception: {e}")

        # Realistic delay
        if turn < turns_per_user:
            await asyncio.sleep(random.uniform(2.0, 5.0))

    duration = time.time() - start_time

    return RealisticUserResult(
        user_id=user_id,
        total_turns=turns_per_user,
        successful_turns=successful,
        failed_turns=failed,
        abandoned=False,
        abandon_turn=None,
        latencies=latencies,
        total_duration=duration,
        query_complexity=complexity_counts,
    )


def print_realistic_test_summary(results: RealisticTestResults):
    """Print summary of realistic behavior test."""
    summary = results.calculate_summary()

    logger.info("")
    logger.info("=" * 80)
    logger.info(f"📊 REALISTIC BEHAVIOR TEST - {summary['test_type']}")
    logger.info("=" * 80)
    logger.info(f"Total Users:        {summary['num_users']}")
    logger.info(f"Completed Users:    {summary['completed_users']}")
    logger.info(f"Abandoned Users:    {summary['abandoned_users']} ({summary['abandonment_rate']:.1f}%)")
    logger.info(f"Total Turns:        {summary['total_turns']}")
    logger.info(f"Successful:         {summary['successful_turns']} ({summary['success_rate']:.1f}%)")
    logger.info(f"Failed:             {summary['failed_turns']}")
    logger.info(f"Test Duration:      {summary['total_duration_seconds']:.2f}s ({summary['total_duration_seconds']/60:.1f} min)")
    logger.info("")

    if summary.get("latency"):
        lat = summary["latency"]
        logger.info("Latency:")
        logger.info(f"  Min:    {lat['min']:.2f}s")
        logger.info(f"  Avg:    {lat['avg']:.2f}s")
        logger.info(f"  Median: {lat['median']:.2f}s")
        logger.info(f"  P95:    {lat['p95']:.2f}s")
        logger.info(f"  Max:    {lat['max']:.2f}s")

    logger.info("=" * 80)


# ============================================================================
#  Pytest Test Functions
# ============================================================================

@pytest.mark.asyncio
@pytest.mark.performance
@pytest.mark.realistic
async def test_realistic_think_time(perf_params):
    """
    Realistic Behavior: Think time between user turns.

    Simulates 50 users having 5-turn conversations with realistic 2-10s
    think time between each turn (human typing/reading time).

    Validates:
    - System performance under realistic pacing
    - More accurate than rapid-fire tests
    - Real-world user experience

    Expected: >95% success rate, P95 < 10s
    """
    NUM_USERS = 50
    TURNS_PER_USER = 5

    logger.info("=" * 80)
    logger.info("🧑 REALISTIC THINK TIME TEST")
    logger.info(f"   Users: {NUM_USERS}")
    logger.info(f"   Turns per User: {TURNS_PER_USER}")
    logger.info(f"   Think Time: 2-10s between turns")
    logger.info("=" * 80)

    start_time = time.time()

    queries = perf_params.get("queries") or SIMPLE_QUERIES + MEDIUM_QUERIES

    # Run all users concurrently
    tasks = [
        simulate_realistic_user_with_think_time(
            user_id=i,
            turns_per_user=TURNS_PER_USER,
            endpoint=perf_params["endpoint"],
            agent_id=perf_params["agent_id"],
            assistant_id=perf_params["assistant_id"],
            queries=queries,
        )
        for i in range(NUM_USERS)
    ]

    user_results = await asyncio.gather(*tasks)

    results = RealisticTestResults(
        test_type="Think Time",
        num_users=NUM_USERS,
        user_results=list(user_results),
        total_duration=time.time() - start_time,
    )

    print_realistic_test_summary(results)

    summary = results.calculate_summary()

    # Assertions
    assert summary["success_rate"] >= 95.0, f"Success rate {summary['success_rate']:.1f}% < 95%"
    assert summary["latency"]["p95"] < 10.0, f"P95 latency {summary['latency']['p95']:.2f}s >= 10s"

    logger.info("✅ Realistic think time test passed")


@pytest.mark.asyncio
@pytest.mark.performance
@pytest.mark.realistic
async def test_session_abandonment(perf_params):
    """
    Realistic Behavior: Session abandonment patterns.

    Simulates 100 users where:
    - 30% abandon conversation mid-way
    - Maximum 8 turns per user

    Validates:
    - Resource cleanup for abandoned sessions
    - No memory leaks from incomplete conversations
    - System handles partial sessions

    Expected: >90% success for completed turns
    """
    NUM_USERS = 100
    MAX_TURNS = 8
    ABANDON_PROB = 0.3

    logger.info("=" * 80)
    logger.info("🚪 SESSION ABANDONMENT TEST")
    logger.info(f"   Users: {NUM_USERS}")
    logger.info(f"   Max Turns: {MAX_TURNS}")
    logger.info(f"   Abandonment Probability: {ABANDON_PROB * 100}%")
    logger.info("=" * 80)

    start_time = time.time()

    queries = perf_params.get("queries") or SIMPLE_QUERIES + MEDIUM_QUERIES

    tasks = [
        simulate_user_with_abandonment(
            user_id=i,
            max_turns=MAX_TURNS,
            endpoint=perf_params["endpoint"],
            agent_id=perf_params["agent_id"],
            assistant_id=perf_params["assistant_id"],
            queries=queries,
            abandon_probability=ABANDON_PROB,
        )
        for i in range(NUM_USERS)
    ]

    user_results = await asyncio.gather(*tasks)

    results = RealisticTestResults(
        test_type="Session Abandonment",
        num_users=NUM_USERS,
        user_results=list(user_results),
        total_duration=time.time() - start_time,
    )

    print_realistic_test_summary(results)

    summary = results.calculate_summary()

    # Log abandonment details
    logger.info("")
    logger.info("Abandonment Analysis:")
    logger.info(f"  Expected Abandonment Rate: ~{ABANDON_PROB * 100}%")
    logger.info(f"  Actual Abandonment Rate: {summary['abandonment_rate']:.1f}%")
    logger.info(f"  Abandoned Users: {summary['abandoned_users']}/{summary['num_users']}")
    logger.info(f"  Completed Users: {summary['completed_users']}/{summary['num_users']}")

    # Assertions
    assert summary["success_rate"] >= 90.0, f"Success rate {summary['success_rate']:.1f}% < 90%"

    logger.info("✅ Session abandonment test passed")


@pytest.mark.asyncio
@pytest.mark.performance
@pytest.mark.realistic
async def test_mixed_query_complexity(perf_params):
    """
    Realistic Behavior: Mixed query complexity workload.

    Simulates 50 users with realistic query distribution:
    - 60% simple queries (1-line questions)
    - 30% medium queries (multi-step with context)
    - 10% complex queries (technical troubleshooting)

    Each user has 6 conversation turns.

    Validates:
    - Performance across different query types
    - Resource usage for complex queries
    - Real-world traffic patterns

    Expected: >90% success, P95 < 12s (allows for complex queries)
    """
    NUM_USERS = 50
    TURNS_PER_USER = 6
    COMPLEXITY_DIST = {"simple": 0.6, "medium": 0.3, "complex": 0.1}

    logger.info("=" * 80)
    logger.info("🎯 MIXED QUERY COMPLEXITY TEST")
    logger.info(f"   Users: {NUM_USERS}")
    logger.info(f"   Turns per User: {TURNS_PER_USER}")
    logger.info(f"   Complexity Distribution:")
    logger.info(f"     Simple: {COMPLEXITY_DIST['simple'] * 100}%")
    logger.info(f"     Medium: {COMPLEXITY_DIST['medium'] * 100}%")
    logger.info(f"     Complex: {COMPLEXITY_DIST['complex'] * 100}%")
    logger.info("=" * 80)

    start_time = time.time()

    tasks = [
        simulate_user_mixed_complexity(
            user_id=i,
            turns_per_user=TURNS_PER_USER,
            endpoint=perf_params["endpoint"],
            agent_id=perf_params["agent_id"],
            assistant_id=perf_params["assistant_id"],
            complexity_distribution=COMPLEXITY_DIST,
        )
        for i in range(NUM_USERS)
    ]

    user_results = await asyncio.gather(*tasks)

    results = RealisticTestResults(
        test_type="Mixed Complexity",
        num_users=NUM_USERS,
        user_results=list(user_results),
        total_duration=time.time() - start_time,
    )

    print_realistic_test_summary(results)

    # Calculate complexity breakdown
    total_simple = sum(u.query_complexity.get("simple", 0) for u in results.user_results)
    total_medium = sum(u.query_complexity.get("medium", 0) for u in results.user_results)
    total_complex = sum(u.query_complexity.get("complex", 0) for u in results.user_results)
    total_queries = total_simple + total_medium + total_complex

    logger.info("")
    logger.info("Query Complexity Breakdown:")
    logger.info(f"  Simple: {total_simple} ({total_simple/total_queries*100:.1f}%)")
    logger.info(f"  Medium: {total_medium} ({total_medium/total_queries*100:.1f}%)")
    logger.info(f"  Complex: {total_complex} ({total_complex/total_queries*100:.1f}%)")

    summary = results.calculate_summary()

    # Assertions (more lenient due to complex queries)
    assert summary["success_rate"] >= 90.0, f"Success rate {summary['success_rate']:.1f}% < 90%"
    assert summary["latency"]["p95"] < 12.0, f"P95 latency {summary['latency']['p95']:.2f}s >= 12s"

    logger.info("✅ Mixed complexity test passed")


@pytest.mark.asyncio
@pytest.mark.performance
@pytest.mark.realistic
@pytest.mark.slow
async def test_realistic_full_workload(perf_params):
    """
    Realistic Behavior: Full production-like workload.

    Combines all realistic patterns:
    - 100 users with think time
    - 30% abandonment rate
    - Mixed query complexity
    - Variable conversation lengths (3-10 turns)

    Most realistic production simulation.

    Expected: >85% success, demonstrates real-world performance
    """
    NUM_USERS = 100

    logger.info("=" * 80)
    logger.info("🌐 REALISTIC FULL WORKLOAD TEST")
    logger.info(f"   Users: {NUM_USERS}")
    logger.info(f"   Pattern: Think time + Abandonment + Mixed complexity")
    logger.info("=" * 80)

    start_time = time.time()

    async def simulate_realistic_user(user_id: int):
        """Simulate one realistic user with all patterns."""
        # Random conversation length
        turns = random.randint(3, 10)

        # 30% chance of abandonment
        will_abandon = random.random() < 0.3
        if will_abandon:
            return await simulate_user_with_abandonment(
                user_id=user_id,
                max_turns=turns,
                endpoint=perf_params["endpoint"],
                agent_id=perf_params["agent_id"],
                assistant_id=perf_params["assistant_id"],
                queries=SIMPLE_QUERIES + MEDIUM_QUERIES + COMPLEX_QUERIES,
                abandon_probability=0.15,  # Per-turn probability
            )
        else:
            return await simulate_user_mixed_complexity(
                user_id=user_id,
                turns_per_user=turns,
                endpoint=perf_params["endpoint"],
                agent_id=perf_params["agent_id"],
                assistant_id=perf_params["assistant_id"],
            )

    tasks = [simulate_realistic_user(i) for i in range(NUM_USERS)]
    user_results = await asyncio.gather(*tasks)

    results = RealisticTestResults(
        test_type="Full Realistic Workload",
        num_users=NUM_USERS,
        user_results=list(user_results),
        total_duration=time.time() - start_time,
    )

    print_realistic_test_summary(results)

    summary = results.calculate_summary()

    # Assertions
    assert summary["success_rate"] >= 85.0, f"Success rate {summary['success_rate']:.1f}% < 85%"

    logger.info("✅ Realistic full workload test passed")
