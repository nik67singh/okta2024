"""Keep internal unit tests independent of local dotenv files and live services."""

from pathlib import Path
import sys

import dotenv
import dotenv.main
import pytest


# These modules import load_dotenv directly. Handle cached modules without
# importing them here (some have collection-time side effects).
_DOTENV_MODULES = (
    "tdi_ai_testing.aws.db_helper",
    "tdi_ai_testing.aws.s3_helper",
    "tdi_ai_testing.aws.secret_manager_helper",
    "tdi_ai_testing.aws.slack_helper",
    "tdi_ai_testing.locust.config_loader",
    "tdi_ai_testing.tools.export_langsmith_results",
    "tdi_ai_testing.tools.load_testdata",
    "tdi_ai_testing.integration.core.pii_leak_detector",
    "tdi_ai_testing.integration.core.pii_leak_detector_cs",
    "tdi_ai_testing.performance.pytest_tests.load_sustained_endpoint",
    "tdi_ai_testing.performance.pytest_tests.thread_conversation",
)


def _ignore_dotenv(*args, **kwargs):
    return False


def _clear_langsmith_env_cache():
    # Do not import the optional SDK just to invalidate an existing cache.
    utils = sys.modules.get("langsmith.utils")
    if utils is not None:
        utils.get_env_var.cache_clear()


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    unit_dir = Path(__file__).resolve().parent
    for argument in config.args:
        path = Path(argument.split("::", 1)[0])
        if not path.is_absolute():
            path = config.invocation_params.dir / path
        if not path.resolve().is_relative_to(unit_dir):
            raise pytest.UsageError(
                "Run tests/unit separately from other suites; "
                "unit dotenv isolation must not change live-test configuration."
            )

    patch = pytest.MonkeyPatch()
    original_loader = dotenv.load_dotenv

    def restore():
        # Modules imported during collection bound the temporary function too.
        for name in _DOTENV_MODULES:
            module = sys.modules.get(name)
            if getattr(module, "load_dotenv", None) is _ignore_dotenv:
                module.load_dotenv = original_loader
        patch.undo()
        _clear_langsmith_env_cache()

    config.add_cleanup(restore)
    patch.setattr(dotenv, "load_dotenv", _ignore_dotenv)
    patch.setattr(dotenv.main, "load_dotenv", _ignore_dotenv)
    for name in _DOTENV_MODULES:
        module = sys.modules.get(name)
        if module is not None and hasattr(module, "load_dotenv"):
            patch.setattr(module, "load_dotenv", _ignore_dotenv)

    for name, value in {
        "AWS_EC2_METADATA_DISABLED": "true",
        "LANGSMITH_TRACING": "false",
        "LANGSMITH_TRACING_V2": "false",
        "LANGCHAIN_TRACING_V2": "false",
        "OTEL_SDK_DISABLED": "true",
        "TDI_SELF_HEAL": "0",
    }.items():
        patch.setenv(name, value)
    _clear_langsmith_env_cache()
