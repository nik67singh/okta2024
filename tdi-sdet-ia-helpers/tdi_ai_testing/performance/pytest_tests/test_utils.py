"""
Shared utilities for performance tests.

Reduces code duplication across test files.
"""

# Standard test queries used across all performance tests
DEFAULT_TEST_QUERIES = [
    "How to request new Okta Service Account For Test Automation User?",
    "What are the security best practices for authentication?",
    "How does OAuth 2.0 work?",
    "What is MFA and how to enable it?",
    "How to configure SSO for my application?",
    "What are Okta policies and how to create them?",
    "How do I reset my Okta password?",
    "What is the process for onboarding a new application to Okta?",
    "How to troubleshoot Okta login issues?",
    "What are the different types of Okta groups?",
]


def build_test_config(perf_params: dict, **extra) -> dict:
    """
    Build a standardized config dict for HTML reports.

    Args:
        perf_params: Performance parameters from conftest
        **extra: Additional config key-value pairs

    Returns:
        Dictionary with test configuration

    Example:
        >>> config = build_test_config(perf_params, Requests="5", Concurrency="3")
        >>> config
        {'Agent': 'external_cs', 'Endpoint': '...', 'Requests': '5', 'Concurrency': '3'}
    """
    cfg = {
        "Agent": perf_params.get("agent_key", ""),
        "Endpoint": perf_params.get("endpoint", ""),
        "Assistant ID": perf_params.get("assistant_id", ""),
    }
    cfg.update(extra)
    return cfg


def get_test_queries(queries: list[str] | None) -> list[str]:
    """
    Get test queries, using defaults if none provided.

    Args:
        queries: Optional custom queries

    Returns:
        List of query strings
    """
    return queries or DEFAULT_TEST_QUERIES
