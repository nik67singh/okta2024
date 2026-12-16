"""Offline behavior contracts for the bounded runtime cleanup."""

from importlib import import_module
from pathlib import Path

import pytest

from tdi_ai_testing.performance.pytest_tests import test_utils


PERFORMANCE_PACKAGE = "tdi_ai_testing.performance.pytest_tests"
CONFIG_MODULES = ("test_utils", "load_rampup_endpoint", "load_sustained_endpoint")
DEFAULT_QUERIES = [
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


@pytest.mark.parametrize("module_name", CONFIG_MODULES)
def test_build_test_config_defaults(module_name):
    module = import_module(f"{PERFORMANCE_PACKAGE}.{module_name}")

    config = module.build_test_config({})

    assert config == {"Agent": "", "Endpoint": "", "Assistant ID": ""}
    assert module.build_test_config({}) is not config


@pytest.mark.parametrize("module_name", CONFIG_MODULES)
def test_build_test_config_parameters_and_overrides(module_name):
    module = import_module(f"{PERFORMANCE_PACKAGE}.{module_name}")
    params = {
        "agent_key": "example_agent",
        "endpoint": "https://example.invalid/api",
        "assistant_id": "assistant-1",
        "unrelated": "not included in report config",
    }
    original_params = params.copy()

    assert module.build_test_config(params) == {
        "Agent": "example_agent",
        "Endpoint": "https://example.invalid/api",
        "Assistant ID": "assistant-1",
    }
    assert module.build_test_config(params, Agent="override", Requests="5") == {
        "Agent": "override",
        "Endpoint": "https://example.invalid/api",
        "Assistant ID": "assistant-1",
        "Requests": "5",
    }
    assert params == original_params


@pytest.mark.parametrize("queries", [None, []])
def test_get_test_queries_uses_canonical_fallback(queries):
    assert test_utils.get_test_queries(queries) is test_utils.DEFAULT_TEST_QUERIES


def test_get_test_queries_preserves_custom_list():
    queries = ["A custom query"]
    assert test_utils.get_test_queries(queries) is queries


@pytest.mark.parametrize(
    "module_name", ("test_utils", "load_sustained_endpoint", "test_memory_leak_detection")
)
def test_fallback_query_contents(module_name):
    module = import_module(f"{PERFORMANCE_PACKAGE}.{module_name}")
    assert module.DEFAULT_TEST_QUERIES == DEFAULT_QUERIES


def test_rampup_keeps_its_different_fallback_queries():
    module = import_module(f"{PERFORMANCE_PACKAGE}.load_rampup_endpoint")
    assert module.DEFAULT_TEST_QUERIES == [
        *DEFAULT_QUERIES[:6],
        "How to troubleshoot login issues?",
        "What is SAML and how does it work with Okta?",
        "How to integrate Okta with AWS?",
        "What are Okta groups and how to manage them?",
    ]


def test_fallback_lists_remain_independent_between_modules():
    modules = [
        import_module(f"{PERFORMANCE_PACKAGE}.{name}")
        for name in (
            "test_utils",
            "load_sustained_endpoint",
            "test_memory_leak_detection",
            "load_rampup_endpoint",
        )
    ]
    query_lists = [module.DEFAULT_TEST_QUERIES for module in modules]
    originals = [queries.copy() for queries in query_lists]
    assert len({id(queries) for queries in query_lists}) == len(query_lists)

    for index, queries in enumerate(query_lists):
        try:
            queries.append("Only this module's fallback changes")
            for other_index, other_queries in enumerate(query_lists):
                if other_index != index:
                    assert other_queries == originals[other_index]
        finally:
            queries[:] = originals[index]


@pytest.mark.parametrize(
    ("export_name", "implementation_name"),
    [
        ("get_auth_headers", "auth0_client"),
        ("get_bearer_token", "auth0_client"),
        ("is_v4_endpoint", "auth0_client"),
        ("IdgwAuthHelper", "idgw_auth_helper"),
    ],
)
def test_auth_package_export_identity(export_name, implementation_name):
    auth = import_module("tdi_ai_testing.auth")
    implementation = import_module(f"tdi_ai_testing.auth.{implementation_name}")

    assert Path(auth.__file__).name == "__init__.py"
    assert export_name in auth.__all__
    assert getattr(auth, export_name) is getattr(implementation, export_name)
