"""Check unit isolation before collection, not only inside individual tests."""

import importlib.util
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import dotenv
import dotenv.main
import pytest


_HARNESS = Path(__file__).with_name("conftest.py")


@pytest.fixture
def isolated_suite(pytester, monkeypatch):
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    for name in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS", "PYTHON_DOTENV_DISABLED"):
        monkeypatch.delenv(name, raising=False)
    pytester.makefile(".ini", pytest="[pytest]\naddopts =\n")
    unit_dir = pytester.path / "unit"
    unit_dir.mkdir()
    (unit_dir / "conftest.py").write_text(_HARNESS.read_text())
    return unit_dir


def _run_suite(pytester, *paths):
    return pytester.runpytest_subprocess(
        "-c", str(pytester.path / "pytest.ini"),
        "--rootdir", str(pytester.path),
        "--confcutdir", str(pytester.path),
        "--import-mode=importlib",
        "-p", "no:cacheprovider",
        "-q", *paths,
        timeout=60,
    )


def test_dotenv_is_disabled_before_collection(pytester, monkeypatch, isolated_suite):
    env_file = pytester.path / ".env.locust"
    env_file.write_text(
        "TDI_ISOLATION_SENTINEL=from-file\n"
        "DB_HOST=from-file.example.invalid\n"
        "AUTH0_SECRET_NAME=from-file-secret\n"
    )
    monkeypatch.setenv("LOCUST_ENV_FILE", str(env_file))
    monkeypatch.setenv("TDI_ISOLATION_SENTINEL", "from-shell")
    monkeypatch.setenv("DB_HOST", "from-shell.example.invalid")
    monkeypatch.setenv("AUTH0_SECRET_NAME", "from-shell-secret")
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_TRACING_V2", "true")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "true")
    monkeypatch.setenv("TDI_SELF_HEAL", "1")
    (isolated_suite / "test_collection.py").write_text(
        """
import os
import dotenv
import dotenv.main
from langsmith import utils as langsmith_utils
from tdi_ai_testing.locust import config_loader

# These run while collecting the module, before any autouse fixture can help.
assert os.environ['TDI_ISOLATION_SENTINEL'] == 'from-shell'
assert os.environ['DB_HOST'] == 'from-shell.example.invalid'
assert os.environ['AUTH0_SECRET_NAME'] == 'from-shell-secret'
assert config_loader.load_dotenv is dotenv.load_dotenv
assert dotenv.main.load_dotenv is dotenv.load_dotenv
assert dotenv.load_dotenv(os.environ['LOCUST_ENV_FILE'], override=True) is False
assert os.environ['TDI_ISOLATION_SENTINEL'] == 'from-shell'
assert langsmith_utils.tracing_is_enabled() is False

def test_offline_switches():
    assert os.environ['LANGSMITH_TRACING'] == 'false'
    assert os.environ['LANGSMITH_TRACING_V2'] == 'false'
    assert os.environ['LANGCHAIN_TRACING_V2'] == 'false'
    assert os.environ['OTEL_SDK_DISABLED'] == 'true'
    assert os.environ['AWS_EC2_METADATA_DISABLED'] == 'true'
    assert os.environ['TDI_SELF_HEAL'] == '0'
"""
    )

    result = _run_suite(pytester, str(isolated_suite))

    result.assert_outcomes(passed=1)
    assert result.ret == 0


def test_cleanup_restores_existing_and_new_aliases(monkeypatch):
    # pytester can restore sys.modules while leaving stale package attributes.
    langsmith_utils = importlib.import_module("langsmith.utils")

    spec = importlib.util.spec_from_file_location("unit_isolation_harness", _HARNESS)
    harness = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(harness)

    def original_loader(*args, **kwargs):
        return True

    def original_alias(*args, **kwargs):
        return True

    monkeypatch.setattr(dotenv, "load_dotenv", original_loader)
    monkeypatch.setattr(dotenv.main, "load_dotenv", original_loader)
    # Model module bindings without importing a DB or ingestion module.
    existing = SimpleNamespace(load_dotenv=original_alias)
    existing_name = "tdi_ai_testing.aws.db_helper"
    new_name = "tdi_ai_testing.tools.load_testdata"
    monkeypatch.setitem(sys.modules, existing_name, existing)
    monkeypatch.delitem(sys.modules, new_name, raising=False)
    original_env = {
        "AWS_EC2_METADATA_DISABLED": "false",
        "LANGSMITH_TRACING": "true",
        "LANGSMITH_TRACING_V2": "true",
        "LANGCHAIN_TRACING_V2": "true",
        "OTEL_SDK_DISABLED": "false",
        "TDI_SELF_HEAL": "1",
    }
    for name, value in original_env.items():
        monkeypatch.setenv(name, value)
    cleanups = []
    config = SimpleNamespace(
        args=[str(_HARNESS.parent)],
        invocation_params=SimpleNamespace(dir=_HARNESS.parent),
        add_cleanup=cleanups.append,
    )

    try:
        # Warm the real SDK cache before activation and again before cleanup.
        assert sys.modules.get("langsmith.utils") is langsmith_utils
        langsmith_utils.get_env_var.cache_clear()
        assert langsmith_utils.tracing_is_enabled() is True
        try:
            harness.pytest_configure(config)
            assert existing.load_dotenv is harness._ignore_dotenv
            assert dotenv.load_dotenv is harness._ignore_dotenv
            assert dotenv.main.load_dotenv is harness._ignore_dotenv
            assert dotenv.load_dotenv() is False
            newly_loaded = SimpleNamespace(load_dotenv=dotenv.load_dotenv)
            monkeypatch.setitem(sys.modules, new_name, newly_loaded)
            assert os.environ["LANGSMITH_TRACING"] == "false"
            assert langsmith_utils.tracing_is_enabled() is False
        finally:
            for cleanup in reversed(cleanups):
                cleanup()

        assert existing.load_dotenv is original_alias
        assert newly_loaded.load_dotenv is original_loader
        assert dotenv.load_dotenv is original_loader
        assert dotenv.main.load_dotenv is original_loader
        assert {name: os.environ[name] for name in original_env} == original_env
        assert langsmith_utils.tracing_is_enabled() is True
    finally:
        # Restore this test's outer unit-session environment and cached values.
        monkeypatch.undo()
        langsmith_utils.get_env_var.cache_clear()


@pytest.mark.parametrize("include_unit", [False, True])
def test_other_suites_are_not_silently_isolated(
    pytester, monkeypatch, isolated_suite, include_unit,
):
    live_dir = pytester.path / "live"
    live_dir.mkdir()
    env_file = pytester.path / "synthetic.env"
    env_file.write_text("TDI_ISOLATION_SENTINEL=from-file\n")
    monkeypatch.setenv("TDI_ISOLATION_SENTINEL", "from-shell")
    (live_dir / "test_configuration.py").write_text(
        f"""
import os
from dotenv import load_dotenv

def test_explicit_fake_file_still_loads():
    assert load_dotenv({str(env_file)!r}, override=True) is True
    assert os.environ['TDI_ISOLATION_SENTINEL'] == 'from-file'
"""
    )
    (isolated_suite / "test_placeholder.py").write_text("def test_unit():\n    pass\n")
    paths = [str(isolated_suite), str(live_dir)] if include_unit else [str(live_dir)]

    result = _run_suite(pytester, *paths)

    if include_unit:
        assert result.ret == pytest.ExitCode.USAGE_ERROR
        result.stderr.fnmatch_lines(["*Run tests/unit separately from other suites*"])
    else:
        result.assert_outcomes(passed=1)
        assert result.ret == 0
