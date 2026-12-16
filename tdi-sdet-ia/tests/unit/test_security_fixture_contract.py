"""Exercise security fixture lifetimes without collecting live security tests."""

from importlib import import_module
from unittest.mock import Mock, call

import langsmith
import pytest


SECURITY_MODULES = (
    "test_content_moderation",
    "test_cost_optimization",
    "test_data_residency",
    "test_hallucination_detection",
    "test_pii_external_boundary",
    "test_pii_masking_comprehensive",
    "test_tool_selection_accuracy",
)


@pytest.fixture
def security_suite(pytester, monkeypatch):
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    monkeypatch.delenv("PYTEST_PLUGINS", raising=False)
    monkeypatch.delenv("SECRET_NAME_LOCATOR", raising=False)
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "false")

    client_factory = Mock(side_effect=lambda **kwargs: object())
    monkeypatch.setattr(langsmith, "Client", client_factory)
    for name in SECURITY_MODULES:
        module = import_module(f"tdi_ai_testing.integration.security.{name}")
        # The baseline fixtures use a module-level Client import. Patch cached
        # modules too so this characterization works before and after the move.
        if hasattr(module, "Client"):
            monkeypatch.setattr(module, "Client", client_factory)

    pytester.makefile(".ini", pytest="[pytest]\naddopts =\n")
    pytester.makeconftest(
        """
        import pytest
        from tdi_ai_testing.integration.security import conftest as security_config

        # Import only the fixture, never register the secrets/report hooks.
        # Before consolidation each source module supplies its own fixture.
        if hasattr(security_config, "langsmith_client"):
            langsmith_client = security_config.langsmith_client

        @pytest.fixture(scope="session")
        def seen_clients():
            return []
        """
    )
    for name in SECURITY_MODULES:
        pytester.makepyfile(
            **{
                name: f"""
                from importlib import import_module

                source = import_module("tdi_ai_testing.integration.security.{name}")
                if hasattr(source, "langsmith_client"):
                    langsmith_client = source.langsmith_client

                first_client = None

                def test_first_client(langsmith_client, seen_clients):
                    global first_client
                    assert all(langsmith_client is not client for client in seen_clients)
                    seen_clients.append(langsmith_client)
                    first_client = langsmith_client

                def test_second_client(langsmith_client):
                    assert langsmith_client is first_client

                def test_unused_client():
                    pass
                """
            }
        )

    return client_factory


def _run_fixture_suite(pytester, selection):
    return pytester.runpytest_inprocess(
        "-c", str(pytester.path / "pytest.ini"),
        "--rootdir", str(pytester.path),
        "--confcutdir", str(pytester.path),
        "--import-mode=importlib",
        "-o", "addopts=",
        "-p", "no:cacheprovider",
        "-k", selection,
        "-q", "-rs",
    )


def test_missing_api_key_skips_without_constructing_client(pytester, monkeypatch, security_suite):
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)
    monkeypatch.setenv("LANGCHAIN_API_KEY", "not-the-supported-key")

    result = _run_fixture_suite(pytester, "not unused_client")

    result.assert_outcomes(skipped=2 * len(SECURITY_MODULES), deselected=len(SECURITY_MODULES))
    assert result.ret == 0
    result.stdout.fnmatch_lines(["*LANGSMITH_API_KEY not set*"])
    security_suite.assert_not_called()


def test_client_key_and_module_scoped_sharing(pytester, monkeypatch, security_suite):
    monkeypatch.setenv("LANGSMITH_API_KEY", "offline-fixture-key")
    monkeypatch.setenv("LANGCHAIN_API_KEY", "not-the-supported-key")

    result = _run_fixture_suite(pytester, "not unused_client")

    result.assert_outcomes(passed=2 * len(SECURITY_MODULES), deselected=len(SECURITY_MODULES))
    assert result.ret == 0
    assert security_suite.call_args_list == [call(api_key="offline-fixture-key")] * len(SECURITY_MODULES)


def test_client_is_not_constructed_until_requested(pytester, monkeypatch, security_suite):
    monkeypatch.setenv("LANGSMITH_API_KEY", "offline-fixture-key")

    result = _run_fixture_suite(pytester, "unused_client")

    result.assert_outcomes(passed=len(SECURITY_MODULES), deselected=2 * len(SECURITY_MODULES))
    assert result.ret == 0
    security_suite.assert_not_called()
