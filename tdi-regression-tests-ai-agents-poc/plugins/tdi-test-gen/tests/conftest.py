"""Load the plugin's scripts straight from their files (they are not an installed package)."""
import importlib.util
import json
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "generate-tests" / "scripts"
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"tdi_test_gen_{name}", SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def validate_mod():
    return _load("validate_intake")


@pytest.fixture(scope="session")
def render_mod():
    return _load("render_report")


@pytest.fixture
def fixtures_dir():
    return FIXTURES


@pytest.fixture
def repo(tmp_path):
    """A fake target repo: a .git marker plus one developer source file and one existing test."""
    (tmp_path / ".git").mkdir()
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "src" / "pkg" / "access.py").write_text("def check(x):\n    return None\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_access.py").write_text("def test_ok():\n    pass\n")
    return tmp_path


@pytest.fixture
def valid_intake():
    """A minimal intake that should PASS against the `repo` fixture."""
    return {
        "schema_version": "1",
        "intake_id": "dpe-1-access",
        "label": "Requirements from DPE-1; expectations confirmed by tester on 2026-11-03",
        "source": {"type": "jira", "ticket": "DPE-1", "url": "https://oktainc.atlassian.net/browse/DPE-1"},
        "feature_description": "Access check allows known callers.",
        "project": "Demo",
        "environment": "local",
        "test_types": ["unit", "api"],
        "target_location": {"mode": "qa_repo", "tests_dir": "tests/generated"},
        "paths": {
            "dev_repo": ".",
            "run_dir": ".",
            "source_files": ["src/pkg/access.py"],
            "existing_tests": ["tests/test_access.py"],
            "report_dir": "reports/test-gen/dpe-1-access",
        },
        "unit": {"targets": [{"import_module": "src.pkg.access", "symbol": "check", "source_file": "src/pkg/access.py"}]},
        "api": {"live": {"base_url_env": "DEMO_BASE_URL", "default_base_url": "https://demo.example.com", "auth": "none"}},
        "requirements": [
            {"id": "REQ-01", "type": "unit", "scenario": "known caller", "expected": "returns None"},
            {"id": "REQ-02", "type": "api", "api_mode": "live", "scenario": "GET /health", "expected": "200"},
        ],
    }


@pytest.fixture
def write_intake(repo):
    def _write(data) -> Path:
        path = repo / "tests" / "generated" / "intake.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
        return path
    return _write
