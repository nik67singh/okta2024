"""
Environment Capacity Configuration - Based on Performance Test Results

This configuration defines the tested capacity limits for each environment.
Values are based on actual performance test results from stress testing.

Last Updated: 2026-04-27
Test Results: See test_reports/FINAL_TEST_SUMMARY.md
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

EnvironmentType = Literal["dev", "staging", "prod"]


@dataclass
class EnvironmentCapacity:
    """
    Environment capacity configuration based on tested limits.

    Attributes
    ----------
    name : str
        Environment name (dev, staging, prod)
    max_concurrent_users : int
        Maximum concurrent users/workers that achieve acceptable performance
    max_requests_per_second : int
        Maximum sustained requests per second
    breaking_point_rps : int
        Requests/second where system starts failing significantly
    target_success_rate : float
        Target success rate percentage (0-100)
    target_p95_latency_ms : int
        Target P95 latency in milliseconds
    safe_concurrent_users : int
        Safe concurrent users for 100% success rate
    safe_requests_per_second : int
        Safe requests/second for 100% success rate
    tested : bool
        Whether these limits have been validated through testing
    notes : str
        Additional notes about capacity
    """
    name: str
    max_concurrent_users: int
    max_requests_per_second: int
    breaking_point_rps: int
    target_success_rate: float
    target_p95_latency_ms: int
    safe_concurrent_users: int
    safe_requests_per_second: int
    tested: bool = False
    notes: str = ""


# ══════════════════════════════════════════════════════════════════════════════
# Environment Configurations (Based on Test Results)
# ══════════════════════════════════════════════════════════════════════════════

DEV_CAPACITY = EnvironmentCapacity(
    name="dev",
    # Tested limits from stress test results (2026-04-23)
    max_concurrent_users=50,           # 77% success at 50 users, 75% at 70 users
    max_requests_per_second=50,        # 77% success at 50 req/s
    breaking_point_rps=70,             # 75% success, 21.56s P95 latency
    target_success_rate=80.0,          # Lower target for dev environment
    target_p95_latency_ms=10000,       # 10 seconds acceptable for dev
    safe_concurrent_users=10,          # 100% success at 10 users
    safe_requests_per_second=10,       # 100% success at 10 req/s
    tested=True,
    notes=(
        "Tested 2026-04-23. Breaking point: 70 req/s (75% success, 21.56s P95). "
        "Safe zone: 10 users/10 req/s (100% success). "
        "Degraded zone: 30-50 req/s (53-77% success). "
        "See test_reports/FINAL_TEST_SUMMARY.md for details."
    )
)

STAGING_CAPACITY = EnvironmentCapacity(
    name="staging",
    # Estimated - needs testing to confirm
    max_concurrent_users=100,
    max_requests_per_second=100,
    breaking_point_rps=200,
    target_success_rate=95.0,
    target_p95_latency_ms=5000,        # 5 seconds
    safe_concurrent_users=50,
    safe_requests_per_second=50,
    tested=False,
    notes="Estimated capacity - needs validation through performance testing"
)

PROD_CAPACITY = EnvironmentCapacity(
    name="prod",
    # Estimated - needs testing to confirm
    max_concurrent_users=200,
    max_requests_per_second=200,
    breaking_point_rps=500,
    target_success_rate=99.0,
    target_p95_latency_ms=3000,        # 3 seconds
    safe_concurrent_users=100,
    safe_requests_per_second=100,
    tested=False,
    notes="Estimated capacity - needs validation through performance testing"
)


# ══════════════════════════════════════════════════════════════════════════════
# Environment Capacity Registry
# ══════════════════════════════════════════════════════════════════════════════

ENVIRONMENT_CAPACITY: dict[str, EnvironmentCapacity] = {
    "dev": DEV_CAPACITY,
    "staging": STAGING_CAPACITY,
    "prod": PROD_CAPACITY,
}


# ══════════════════════════════════════════════════════════════════════════════
# Helper Functions
# ══════════════════════════════════════════════════════════════════════════════

def get_capacity(environment: str) -> EnvironmentCapacity:
    """
    Get capacity configuration for an environment.

    Parameters
    ----------
    environment : str
        Environment name (dev, staging, prod)

    Returns
    -------
    EnvironmentCapacity
        Capacity configuration for the environment

    Raises
    ------
    ValueError
        If environment is not recognized
    """
    env_lower = environment.lower()
    if env_lower not in ENVIRONMENT_CAPACITY:
        raise ValueError(
            f"Unknown environment: {environment}. "
            f"Valid options: {list(ENVIRONMENT_CAPACITY.keys())}"
        )
    return ENVIRONMENT_CAPACITY[env_lower]


def get_safe_limits(environment: str) -> tuple[int, int]:
    """
    Get safe operation limits for an environment.

    Returns (concurrent_users, requests_per_second) tuple that guarantees
    high success rate (typically 95-100%).

    Parameters
    ----------
    environment : str
        Environment name

    Returns
    -------
    tuple[int, int]
        (safe_concurrent_users, safe_requests_per_second)
    """
    capacity = get_capacity(environment)
    return (capacity.safe_concurrent_users, capacity.safe_requests_per_second)


def get_max_limits(environment: str) -> tuple[int, int]:
    """
    Get maximum operational limits for an environment.

    Returns (concurrent_users, requests_per_second) tuple for stress testing.
    These limits may have degraded performance but still functional.

    Parameters
    ----------
    environment : str
        Environment name

    Returns
    -------
    tuple[int, int]
        (max_concurrent_users, max_requests_per_second)
    """
    capacity = get_capacity(environment)
    return (capacity.max_concurrent_users, capacity.max_requests_per_second)


def is_within_safe_limits(
    environment: str,
    concurrent_users: int,
    requests_per_second: float
) -> bool:
    """
    Check if test parameters are within safe limits.

    Parameters
    ----------
    environment : str
        Environment name
    concurrent_users : int
        Number of concurrent users
    requests_per_second : float
        Requests per second rate

    Returns
    -------
    bool
        True if within safe limits, False otherwise
    """
    capacity = get_capacity(environment)
    return (
        concurrent_users <= capacity.safe_concurrent_users and
        requests_per_second <= capacity.safe_requests_per_second
    )


def is_within_max_limits(
    environment: str,
    concurrent_users: int,
    requests_per_second: float
) -> bool:
    """
    Check if test parameters are within maximum limits.

    Parameters
    ----------
    environment : str
        Environment name
    concurrent_users : int
        Number of concurrent users
    requests_per_second : float
        Requests per second rate

    Returns
    -------
    bool
        True if within max limits, False otherwise
    """
    capacity = get_capacity(environment)
    return (
        concurrent_users <= capacity.max_concurrent_users and
        requests_per_second <= capacity.max_requests_per_second
    )


def validate_test_parameters(
    environment: str,
    concurrent_users: int,
    requests_per_second: float,
    allow_stress_test: bool = False
) -> tuple[bool, str]:
    """
    Validate test parameters against environment capacity.

    Parameters
    ----------
    environment : str
        Environment name
    concurrent_users : int
        Number of concurrent users
    requests_per_second : float
        Requests per second rate
    allow_stress_test : bool
        If True, allow parameters up to breaking point

    Returns
    -------
    tuple[bool, str]
        (is_valid, message)
    """
    capacity = get_capacity(environment)

    if allow_stress_test:
        max_users = capacity.max_concurrent_users * 2  # Allow up to 2x for stress testing
        max_rps = capacity.breaking_point_rps
    else:
        max_users = capacity.max_concurrent_users
        max_rps = capacity.max_requests_per_second

    if concurrent_users > max_users:
        return False, (
            f"Concurrent users ({concurrent_users}) exceeds "
            f"{'stress test' if allow_stress_test else 'max'} limit ({max_users}) "
            f"for {environment} environment"
        )

    if requests_per_second > max_rps:
        return False, (
            f"Requests per second ({requests_per_second:.2f}) exceeds "
            f"{'breaking point' if allow_stress_test else 'max'} limit ({max_rps}) "
            f"for {environment} environment"
        )

    # Warn if exceeding safe limits
    if concurrent_users > capacity.safe_concurrent_users:
        return True, (
            f"⚠️  WARNING: Concurrent users ({concurrent_users}) exceeds safe limit "
            f"({capacity.safe_concurrent_users}) - expect degraded performance"
        )

    if requests_per_second > capacity.safe_requests_per_second:
        return True, (
            f"⚠️  WARNING: Requests per second ({requests_per_second:.2f}) exceeds safe limit "
            f"({capacity.safe_requests_per_second}) - expect degraded performance"
        )

    return True, "✅ Test parameters within safe limits"


def print_capacity_summary(environment: str | None = None):
    """
    Print capacity summary for environment(s).

    Parameters
    ----------
    environment : str, optional
        Specific environment to print, or None for all environments
    """
    if environment:
        environments = [environment.lower()]
    else:
        environments = list(ENVIRONMENT_CAPACITY.keys())

    print("\n" + "=" * 100)
    print("ENVIRONMENT CAPACITY SUMMARY")
    print("=" * 100 + "\n")

    for env in environments:
        capacity = get_capacity(env)
        tested_marker = "✅ TESTED" if capacity.tested else "⚠️  NOT TESTED"

        print(f"Environment: {capacity.name.upper()} {tested_marker}")
        print("-" * 100)
        print(f"  Safe Limits (100% success):")
        print(f"    • Concurrent Users:  {capacity.safe_concurrent_users}")
        print(f"    • Requests/Second:   {capacity.safe_requests_per_second}")
        print(f"  Maximum Limits ({capacity.target_success_rate:.0f}% success):")
        print(f"    • Concurrent Users:  {capacity.max_concurrent_users}")
        print(f"    • Requests/Second:   {capacity.max_requests_per_second}")
        print(f"  Breaking Point:")
        print(f"    • Requests/Second:   {capacity.breaking_point_rps}")
        print(f"  Performance Targets:")
        print(f"    • Success Rate:      {capacity.target_success_rate:.1f}%")
        print(f"    • P95 Latency:       {capacity.target_p95_latency_ms}ms ({capacity.target_p95_latency_ms/1000:.1f}s)")
        if capacity.notes:
            print(f"  Notes:")
            print(f"    {capacity.notes}")
        print()


# ══════════════════════════════════════════════════════════════════════════════
# Quick Test
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    # Print all environment capacities
    print_capacity_summary()

    # Test validation
    print("\n" + "=" * 100)
    print("VALIDATION EXAMPLES")
    print("=" * 100 + "\n")

    test_cases = [
        ("dev", 10, 10, False),      # Safe dev
        ("dev", 50, 50, False),      # Max dev
        ("dev", 70, 70, True),       # Stress dev
        ("dev", 100, 100, False),    # Over limit
    ]

    for env, users, rps, allow_stress in test_cases:
        valid, msg = validate_test_parameters(env, users, rps, allow_stress)
        status = "✅" if valid else "❌"
        print(f"{status} {env.upper()}: {users} users, {rps} req/s, stress={allow_stress}")
        print(f"   → {msg}\n")
