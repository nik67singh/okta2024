"""
Dev Environment Test Configuration

Automatically adjusts test parameters based on environment capacity limits.
All performance tests should import and use these parameters.

Usage:
    from dev_test_config import get_test_params

    params = get_test_params()
    n_users = params['max_users']  # 10 for dev, 50 for staging
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Compute repo root dynamically (go up 3 levels from this file)
# dev_test_config.py -> pytest_tests -> performance -> tdi_ai_testing -> repo root
repo_root = Path(__file__).resolve().parents[3]
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from tdi_ai_testing.performance.config.environment_capacity import (
    get_capacity,
    get_safe_limits,
    get_max_limits,
)


def get_current_environment() -> str:
    """
    Get current test environment from pytest options or env vars.

    Returns
    -------
    str
        Environment name (dev, staging, prod)
    """
    # Check environment variables
    env = (
        os.getenv("TEST_ENV") or
        os.getenv("DEPLOY_ENV") or
        os.getenv("ENVIRONMENT") or
        "dev"
    )
    return env.lower()


def get_test_params(environment: str | None = None, use_safe_limits: bool = True) -> dict:
    """
    Get test parameters adjusted for environment capacity.

    Parameters
    ----------
    environment : str, optional
        Environment name. If None, auto-detects from env vars.
    use_safe_limits : bool
        If True, use safe limits (100% success). If False, use max limits.

    Returns
    -------
    dict
        Test parameters with capacity-aware defaults
    """
    if environment is None:
        environment = get_current_environment()

    capacity = get_capacity(environment)

    if use_safe_limits:
        max_users, max_rps = get_safe_limits(environment)
    else:
        max_users, max_rps = get_max_limits(environment)

    return {
        # User/concurrency parameters
        "max_users": max_users,
        "max_concurrent_users": max_users,
        "n_users_concurrent": max_users,

        # Request rate parameters
        "max_rps": max_rps,
        "max_requests_per_second": max_rps,
        "requests_per_second": max_rps,

        # Thread/turn parameters (adjusted proportionally)
        "max_turns_per_user": min(30, max_users * 3),
        "m_thread_turns": min(30, max_users * 3),

        # Performance expectations
        "target_success_rate": capacity.target_success_rate,
        "target_p95_latency_ms": capacity.target_p95_latency_ms,

        # Environment info
        "environment": environment,
        "tested": capacity.tested,
        "breaking_point_rps": capacity.breaking_point_rps,
    }


# Environment-specific presets
DEV_PARAMS_SAFE = {
    "n_users_concurrent": 10,
    "m_thread_turns_per_user": 10,
    "max_requests_per_second": 10,
    "target_success_rate": 100.0,
    "notes": "Safe limits for dev - 100% success expected"
}

DEV_PARAMS_MAX = {
    "n_users_concurrent": 50,
    "m_thread_turns_per_user": 6,
    "max_requests_per_second": 50,
    "target_success_rate": 80.0,
    "notes": "Max capacity for dev - degraded performance expected"
}

STAGING_PARAMS_SAFE = {
    "n_users_concurrent": 50,
    "m_thread_turns_per_user": 20,
    "max_requests_per_second": 50,
    "target_success_rate": 100.0,
    "notes": "Safe limits for staging - needs validation"
}

STAGING_PARAMS_MAX = {
    "n_users_concurrent": 100,
    "m_thread_turns_per_user": 30,
    "max_requests_per_second": 100,
    "target_success_rate": 95.0,
    "notes": "Max capacity for staging - needs validation"
}


# Parameter overrides for specific test types
TEST_TYPE_OVERRIDES = {
    # Baseline tests - always use minimal load
    "baseline": {
        "n_users_concurrent": 1,
        "m_thread_turns_per_user": 10,
    },

    # Sequential tests - single user, multiple turns
    "sequential": {
        "n_users_concurrent": 1,
        "m_thread_turns_per_user": lambda env_params: env_params["max_turns_per_user"],
    },

    # Concurrent tests - multiple users, single turn
    "concurrent": {
        "n_users_concurrent": lambda env_params: env_params["max_users"],
        "m_thread_turns_per_user": 1,
    },

    # Sustained tests - moderate load over time
    "sustained": {
        "n_users_concurrent": lambda env_params: env_params["max_users"],
        "m_thread_turns_per_user": lambda env_params: min(30, env_params["max_turns_per_user"]),
    },

    # Ramp-up tests - incremental increase
    "rampup": {
        "start_users": 1,
        "end_users": lambda env_params: env_params["max_users"],
        "step_users": lambda env_params: max(1, env_params["max_users"] // 5),
    },

    # Spike tests - sudden surge
    "spike": {
        "baseline_users": lambda env_params: max(1, env_params["max_users"] // 10),
        "spike_users": lambda env_params: env_params["max_users"],
    },

    # Stress tests - push to limits
    "stress": {
        "max_users": lambda env_params: env_params["max_users"] * 2,  # Allow 2x for stress
        "max_rps": lambda env_params: env_params["breaking_point_rps"],
    },
}


def get_test_params_for_type(test_type: str, environment: str | None = None) -> dict:
    """
    Get test parameters for specific test type with overrides.

    Parameters
    ----------
    test_type : str
        Test type (baseline, sequential, concurrent, sustained, rampup, spike, stress)
    environment : str, optional
        Environment name

    Returns
    -------
    dict
        Test parameters with type-specific overrides
    """
    base_params = get_test_params(environment, use_safe_limits=True)

    if test_type not in TEST_TYPE_OVERRIDES:
        return base_params

    overrides = TEST_TYPE_OVERRIDES[test_type]
    params = base_params.copy()

    for key, value in overrides.items():
        if callable(value):
            params[key] = value(base_params)
        else:
            params[key] = value

    return params


# Quick reference
def print_params_summary(environment: str | None = None):
    """Print test parameters summary for environment."""
    if environment is None:
        environment = get_current_environment()

    print(f"\n{'='*80}")
    print(f"TEST PARAMETERS FOR {environment.upper()} ENVIRONMENT")
    print(f"{'='*80}\n")

    safe_params = get_test_params(environment, use_safe_limits=True)
    max_params = get_test_params(environment, use_safe_limits=False)

    print("SAFE LIMITS (100% success expected):")
    print(f"  • Max Concurrent Users:  {safe_params['max_users']}")
    print(f"  • Max Requests/Second:   {safe_params['max_rps']}")
    print(f"  • Max Turns per User:    {safe_params['max_turns_per_user']}")

    print("\nMAXIMUM CAPACITY:")
    print(f"  • Max Concurrent Users:  {max_params['max_users']}")
    print(f"  • Max Requests/Second:   {max_params['max_rps']}")
    print(f"  • Max Turns per User:    {max_params['max_turns_per_user']}")
    print(f"  • Target Success Rate:   {max_params['target_success_rate']:.0f}%")

    print("\nTEST TYPE PRESETS:")
    for test_type in TEST_TYPE_OVERRIDES.keys():
        params = get_test_params_for_type(test_type, environment)
        print(f"  • {test_type.capitalize():12} - "
              f"Users: {params.get('n_users_concurrent', params.get('start_users', '?'))}, "
              f"Turns: {params.get('m_thread_turns_per_user', '?')}")

    print(f"\n{'='*80}\n")


if __name__ == "__main__":
    # Show parameters for current environment
    print_params_summary()

    # Show all environments
    for env in ["dev", "staging", "prod"]:
        print_params_summary(env)
