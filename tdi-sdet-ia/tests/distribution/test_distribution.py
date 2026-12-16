"""Check built artifacts, not an editable checkout.

Run with TDI_TEST_WHEEL and TDI_TEST_SDIST pointing to the artifacts to verify.
"""

import configparser
from email.parser import Parser
import os
from pathlib import Path
import tarfile
import zipfile

from packaging.version import Version
import pytest


@pytest.fixture(scope="module")
def wheel():
    path = os.environ.get("TDI_TEST_WHEEL")
    if not path:
        pytest.fail("Set TDI_TEST_WHEEL to the wheel built for this validation run")
    with zipfile.ZipFile(Path(path)) as archive:
        yield archive


@pytest.fixture(scope="module")
def metadata(wheel):
    name, = [name for name in wheel.namelist() if name.endswith(".dist-info/METADATA")]
    return Parser().parsestr(wheel.read(name).decode())


def test_package_identity_and_consumer_version(metadata):
    assert metadata["Name"] == "tdi-ai-testing"
    assert Version(metadata["Version"]) >= Version("0.9.0")
    assert metadata["Requires-Python"] == ">=3.10"


def test_supported_extras_are_preserved(metadata):
    assert set(metadata.get_all("Provides-Extra")) == {
        "locust", "openevals", "services", "regression-tests",
    }


def test_entry_points_are_preserved(wheel):
    name, = [name for name in wheel.namelist() if name.endswith(".dist-info/entry_points.txt")]
    config = configparser.ConfigParser()
    config.read_string(wheel.read(name).decode())
    assert dict(config["console_scripts"]) == {
        "tdi-locust": "tdi_ai_testing.locust.cli:main",
        "tdi-load-distributed": "tdi_ai_testing.performance.cli:main",
    }
    assert dict(config["pytest11"]) == {
        "tdi_services": "tdi_ai_testing.services.plugin",
        "tdi_fixtures": "tdi_ai_testing.pytest_fixtures",
    }


@pytest.mark.parametrize("relative_path", [
    "auth/__init__.py",
    "auth/auth0_client.py",
    "auth/idgw_auth_helper.py",
    "config/loader.py",
    "openevals/agents_config.json",
    "openevals/tests/conftest.py",
    "openevals/legacy/annotation_queue.py",
    "performance/pytest_tests/test_utils.py",
    "performance/Dockerfile",
    "performance/setup.sh",
    "integration/security/conftest.py",
    "integration/security/test_pii_external_boundary.py",
    "integration/security/test_content_moderation.py",
    "smoke/smoke_report.py",
    "locust/.env.locust.example",
    "locust/Dockerfile.locust",
    "locust/deploy-locust.sh",
    "locust/locust-deploy-hook.yml",
    "locust/load_profile.schema.yml",
    "locust/config_templates/load_profile.yml",
    "locust/config_templates/testdata/load_queries.json",
    "locust/terraform/main.tf",
    "locust/terraform/terraform.tfvars.example",
    "locust/web_ui/home_page.html",
    "locust/web_ui/base.css",
    "locust/web_ui/charts.js",
])
def test_runtime_modules_and_resources_are_shipped(wheel, relative_path):
    assert f"tdi_ai_testing/{relative_path}" in wheel.namelist()


def test_internal_tests_and_dead_modules_are_not_shipped(wheel):
    names = set(wheel.namelist())
    assert not any("/unit_tests/" in name or name.startswith("tests/") for name in names)
    assert not names.intersection({
        "tdi_ai_testing/auth.py",
        "tdi_ai_testing/config.py",
        "tdi_ai_testing/quick_start.sh",
        "tdi_ai_testing/tools/test_fix.py",
        "tdi_ai_testing/utils/test_report_publisher.py",
    })


def test_repository_pytest_configuration_is_not_installed(wheel):
    assert not any(name.endswith(".data/data/pytest.ini") for name in wheel.namelist())


def test_sdist_keeps_verification_sources_without_real_environment_files():
    path = os.environ.get("TDI_TEST_SDIST")
    if not path:
        pytest.fail("Set TDI_TEST_SDIST to the source archive built for this validation run")
    with tarfile.open(Path(path)) as archive:
        names = {name.split("/", 1)[1] for name in archive.getnames() if "/" in name}
    assert {
        "pyproject.toml", "MANIFEST.in", "config/.env.example",
        "tests/pytest.ini", "tests/unit/test_auth.py",
        "tests/distribution/test_distribution.py",
    } <= names
    assert "config/.env" not in names
    assert not any(name.startswith("config/.env.") and name != "config/.env.example" for name in names)
    assert not names.intersection({
        "scripts/generate_demo_report.py",
        "scripts/generate_test_report.py",
        "create_placeholder_screenshots.py",
        "tdi_ai_testing/quick_start.sh",
    })
